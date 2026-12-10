"""Wave 04 Workstream B — thin pharmacy lifecycle orchestration.

This module is a synthetic, owner-gated application slice.  It deliberately
contains **no** clinical rule, no legal schedule, no dose table, no prescriber
privilege grant, no official drug identifier and no regulator decision.  Those
decisions must be injected through :class:`SyntheticPolicy` and are otherwise
reported as ``BLOCKED / NOT APPROVED``.

Canonical primitives reused here:

* :class:`app.pharmacy.services.PharmacyService` for pharmacy persistence;
* :class:`app.clinical.command_guard.ClinicalCommandGuard` for idempotency-key
  and expected-version validation;
* :class:`app.identity.services.authorization_decision.AuthorizationDecision`
  for the canonical authorization result shape;
* :class:`app.national.events.base.NationalDomainEvent` for event envelopes;
* :func:`app.services.outbox_service.emit_to_outbox` for transactional events;
* :class:`app.models.integration_inbox.IntegrationInboxEvent` for the inbox field
  contract used by offline replay;
* :func:`app.services.audit_service.log_action` as the production audit adapter.

Nothing in this module connects to KIMADIA, a broker, a government service or a
production system.  No gate, clinical approval or legal approval is claimed.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field, fields, replace
from enum import StrEnum
from typing import Any, ClassVar, Protocol

from fastapi import HTTPException

from app.clinical.command_guard import ClinicalCommandGuard
from app.health_core.common.ids import is_synthetic_id
from app.identity.professional_registry.authorization import scope_matches
from app.identity.professional_registry.models import AuthorizationScopeType
from app.identity.services.authorization_decision import (
    AuthorizationDecision,
    AuthorizationDecisionValue,
)
from app.models.integration_inbox import IntegrationInboxEvent
from app.national.events.base import NationalDomainEvent
from app.pharmacy.enums import PrescriptionStatus
from app.pharmacy.models import Prescription
from app.pharmacy.services import PharmacyService
from app.services.audit_service import log_action
from app.services.outbox_service import emit_to_outbox

__all__ = [
    "BLOCKED_NOT_APPROVED",
    "AuditPort",
    "AuthorizationPort",
    "CanonicalAuditAdapter",
    "DuplicateReplay",
    "IdempotencyConflict",
    "InboxEntry",
    "InvalidLifecycleCommand",
    "InvalidTransition",
    "LifecycleRecord",
    "LifecycleRepository",
    "LifecycleState",
    "PolicyBlocked",
    "ReplayConflict",
    "RuleDecision",
    "RuleOutcome",
    "RulePort",
    "SyntheticIdentityAssertion",
    "SyntheticPersistenceFailure",
    "SyntheticPolicy",
    "TransitionCommand",
    "TransitionReceipt",
    "UnauthorizedTransition",
    "VerificationBlocked",
    "Wave04Actor",
    "Wave04LifecycleService",
    "Wave04Operation",
]

BLOCKED_NOT_APPROVED = "BLOCKED / NOT APPROVED"

_OUTBOX_INBOX_FIELDS = frozenset(column.name for column in IntegrationInboxEvent.__table__.columns)
_EXPECTED_INBOX_FIELDS = frozenset(
    {
        "event_id",
        "event_type",
        "schema_version",
        "source_service",
        "tenant_id",
        "entity_id",
        "correlation_id",
        "idempotency_key",
        "actor_id",
        "payload",
        "status",
        "rejection_reason",
    }
)
if not _EXPECTED_INBOX_FIELDS.issubset(_OUTBOX_INBOX_FIELDS):  # pragma: no cover - defensive
    raise RuntimeError("canonical inbox contract drifted from the wave04 replay adapter")


class Wave04Error(Exception):
    """Base class for fail-closed lifecycle errors."""


class InvalidLifecycleCommand(Wave04Error):
    """The command shape, identifier, property or version is invalid."""


class InvalidTransition(Wave04Error):
    """The prior state does not permit the requested operation."""


class UnauthorizedTransition(Wave04Error):
    """The canonical decision service did not allow this operation."""


class PolicyBlocked(Wave04Error):
    """A required synthetic policy boundary is absent or did not approve."""


class VerificationBlocked(Wave04Error):
    """Synthetic identity, professional or pharmacy verification failed."""


class IdempotencyConflict(Wave04Error):
    """An idempotency key was reused for a different command."""


class DuplicateReplay(Wave04Error):
    """A replayed inbox event was already applied; no side effect is repeated."""


class ReplayConflict(Wave04Error):
    """A replay payload conflicts deterministically with the stored inbox entry."""


class SyntheticPersistenceFailure(Wave04Error):
    """Injected failure used to prove atomic rollback of a partly written transition."""


class Wave04Operation(StrEnum):
    """The 18 mandated, explicitly named lifecycle behaviors."""

    CREATE_PRESCRIPTION = "create_prescription"
    VERIFY_PRESCRIBER = "verify_prescriber"
    VALIDATE_CLINICAL = "validate_clinical"
    LINK_PATIENT = "link_patient"
    VERIFY_PHARMACY = "verify_pharmacy"
    VERIFY_PRESCRIPTION = "verify_prescription"
    DISPENSE_FULL = "dispense_full"
    DISPENSE_PARTIAL = "dispense_partial"
    CANCEL_PRESCRIPTION = "cancel_prescription"
    PREVENT_DUPLICATE = "prevent_duplicate"
    RENEW_PRESCRIPTION = "renew_prescription"
    TRACK_BATCH = "track_batch"
    RECONCILE_STOCK = "reconcile_stock"
    TRACE_RECALL = "trace_recall"
    CONTROLLED_CUSTODY = "controlled_custody"
    ATTEST_PHARMACIST = "attest_pharmacist"
    REPLAY_OFFLINE = "replay_offline"
    EMIT_DOMAIN_EVENT = "emit_domain_event"


class LifecycleState(StrEnum):
    """Explicit aggregate states; unknown strings are rejected."""

    NEW = "new"
    PRESCRIPTION_CREATED = "prescription_created"
    PRESCRIBER_VERIFIED = "prescriber_verified"
    CLINICALLY_VALIDATED = "clinically_validated"
    PATIENT_LINKED = "patient_linked"
    PHARMACY_VERIFIED = "pharmacy_verified"
    PRESCRIPTION_VERIFIED = "prescription_verified"
    PARTIALLY_DISPENSED = "partially_dispensed"
    DISPENSED = "dispensed"
    CANCELLED = "cancelled"
    RENEWED = "renewed"
    BATCH_TRACKED = "batch_tracked"
    STOCK_MOVEMENT_RECORDED = "stock_movement_recorded"
    RECALL_TRACED = "recall_traced"
    CUSTODY_METADATA_RECORDED = "custody_metadata_recorded"
    AUDIT_ATTESTED = "audit_attested"
    REPLAY_APPLIED = "replay_applied"


class RuleOutcome(StrEnum):
    """Only the synthetic boundary language; never a clinical decision."""

    APPROVED = "APPROVED"
    BLOCKED = "BLOCKED"
    NOT_APPROVED = "NOT_APPROVED"


@dataclass(frozen=True, slots=True)
class RuleDecision:
    """A rule-boundary result returned by an injected, synthetic policy object."""

    outcome: RuleOutcome
    rule_id: str
    version: str
    reason: str = "synthetic boundary only"

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> RuleDecision:
        allowed = {item.name for item in fields(cls)}
        unknown = set(value) - allowed
        if unknown:
            raise InvalidLifecycleCommand(f"unknown rule decision properties: {sorted(unknown)}")
        try:
            outcome = RuleOutcome(value["outcome"])
        except KeyError as exc:
            raise InvalidLifecycleCommand("rule decision outcome is required") from exc
        except ValueError as exc:
            raise InvalidLifecycleCommand("unknown rule decision outcome") from exc
        return cls(
            outcome=outcome,
            rule_id=str(value.get("rule_id", "")),
            version=str(value.get("version", "")),
            reason=str(value.get("reason", "synthetic boundary only")),
        )


class RulePort(Protocol):
    """Owner-injected synthetic rule boundary (clinical/legal/regulatory)."""

    def evaluate(
        self, *, domain: str, operation: Wave04Operation, reference: str
    ) -> RuleDecision: ...


@dataclass(frozen=True, slots=True)
class SyntheticIdentityAssertion:
    """Synthetic identity/license assertion; no government identifier is accepted."""

    reference: str
    verified: bool
    verification_source: str
    kind: str
    scope_type: str = AuthorizationScopeType.national.value
    scope_id: str | None = None
    license_verified: bool = False

    def __post_init__(self) -> None:
        if not is_synthetic_id(self.reference):
            raise InvalidLifecycleCommand("identity reference must be SYN- prefixed")
        if not is_synthetic_id(self.verification_source):
            raise InvalidLifecycleCommand("verification source must be SYN- prefixed")
        try:
            AuthorizationScopeType(self.scope_type)
        except ValueError as exc:
            raise InvalidLifecycleCommand("unknown authorization scope type") from exc
        if self.scope_id is not None and not is_synthetic_id(self.scope_id):
            raise InvalidLifecycleCommand("scope id must be SYN- prefixed")


@dataclass(frozen=True, slots=True)
class SyntheticPolicy:
    """All non-workflow rules are injected here; default is fully blocked."""

    approved: bool = False
    policy_id: str = "SYN-POLICY-WAVE04-NOT-APPROVED"
    version: str = "synthetic-0"
    source: str = "SYN-SOURCE-WAVE04-NOT-APPROVED"
    permissions: Mapping[str, str] = field(default_factory=dict)
    rules: Mapping[str, RulePort] = field(default_factory=dict)
    prescribers: Mapping[str, SyntheticIdentityAssertion] = field(default_factory=dict)
    pharmacies: Mapping[str, SyntheticIdentityAssertion] = field(default_factory=dict)
    patient_links: Mapping[str, str] = field(default_factory=dict)
    required_approvals: tuple[str, ...] = ()

    @classmethod
    def blank(cls) -> SyntheticPolicy:
        """Return a fail-closed policy: every rule-dependent operation is blocked."""
        return cls()

    def permission_for(self, operation: Wave04Operation) -> str:
        return self.permissions.get(operation.value, f"synthetic.pharmacy.{operation.value}:deny")


@dataclass(frozen=True, slots=True)
class Wave04Actor:
    """Trusted server-side actor context; never populated from request JSON."""

    subject_id: str
    tenant_id: str
    organization_id: str
    facility_resource_id: int
    role: str
    profession: str = "pharmacist"
    scope_type: str = AuthorizationScopeType.facility.value
    scope_id: str | None = None

    def __post_init__(self) -> None:
        if not is_synthetic_id(self.subject_id) or not is_synthetic_id(self.tenant_id):
            raise InvalidLifecycleCommand("actor identifiers must be SYN- prefixed")
        if not is_synthetic_id(self.organization_id):
            raise InvalidLifecycleCommand("organization identifier must be SYN- prefixed")
        if self.scope_id is not None and not is_synthetic_id(self.scope_id):
            raise InvalidLifecycleCommand("actor scope id must be SYN- prefixed")
        try:
            AuthorizationScopeType(self.scope_type)
        except ValueError as exc:
            raise InvalidLifecycleCommand("unknown actor scope type") from exc
        if self.facility_resource_id <= 0:
            raise InvalidLifecycleCommand("facility resource id must be positive")


@dataclass(frozen=True, slots=True)
class LifecycleRecord:
    """Application-level lifecycle metadata owned by this thin orchestrator."""

    aggregate_id: str
    tenant_id: str
    state: LifecycleState
    version: int
    patient_ref: str | None = None
    prescription_id: str | None = None
    prescription_number: str | None = None
    related_aggregate_id: str | None = None
    batch_ids: tuple[str, ...] = ()
    affected_patients: tuple[str, ...] = ()
    dispensed_quantity: int = 0
    integrity_hash: str = ""

    @classmethod
    def initial(cls, aggregate_id: str, tenant_id: str) -> LifecycleRecord:
        return cls(
            aggregate_id=aggregate_id,
            tenant_id=tenant_id,
            state=LifecycleState.NEW,
            version=0,
            integrity_hash=hashlib.sha256(f"{tenant_id}:{aggregate_id}".encode()).hexdigest(),
        )


@dataclass(frozen=True, slots=True)
class InboxEntry:
    """Dataclass mirror of the canonical integration-inbox uniqueness contract."""

    event_id: str
    event_type: str
    schema_version: int
    source_service: str
    tenant_id: str
    entity_id: str
    correlation_id: str
    idempotency_key: str
    actor_id: str
    payload: str
    status: str
    rejection_reason: str | None = None
    fingerprint: str = ""

    def __post_init__(self) -> None:
        actual = set(asdict(self))
        if not _EXPECTED_INBOX_FIELDS.issubset(actual):
            raise InvalidLifecycleCommand("inbox entry does not match canonical inbox contract")


@dataclass(frozen=True, slots=True)
class TransitionCommand:
    """Explicit command schema; unknown properties are rejected before any write."""

    operation: Wave04Operation
    tenant_id: str
    aggregate_id: str
    actor: Wave04Actor
    idempotency_key: str
    expected_version: int
    patient_ref: str | None = None
    prescription_number: str | None = None
    quantity: int = 0
    batch_id: str | None = None
    drug_catalog_id: str | None = None
    event_id: str | None = None
    correlation_id: str | None = None
    witness_ref: str | None = None
    verifier_ref: str | None = None
    source_prescription_id: str | None = None
    payload: Mapping[str, Any] = field(default_factory=dict)
    failure_point: str | None = None

    _PAYLOAD_ALLOWLIST: ClassVar[Mapping[Wave04Operation, frozenset[str]]] = {
        Wave04Operation.CREATE_PRESCRIPTION: frozenset({"medication_name", "diagnosis"}),
        Wave04Operation.VERIFY_PRESCRIBER: frozenset({"prescriber_ref"}),
        Wave04Operation.VALIDATE_CLINICAL: frozenset({"policy_context"}),
        Wave04Operation.LINK_PATIENT: frozenset({"linkage_ref"}),
        Wave04Operation.VERIFY_PHARMACY: frozenset({"pharmacy_ref"}),
        Wave04Operation.VERIFY_PRESCRIPTION: frozenset({"prescription_id"}),
        Wave04Operation.DISPENSE_FULL: frozenset({"drug_catalog_id", "batch_id", "verifier_ref"}),
        Wave04Operation.DISPENSE_PARTIAL: frozenset(
            {"drug_catalog_id", "batch_id", "verifier_ref"}
        ),
        Wave04Operation.CANCEL_PRESCRIPTION: frozenset({"reason"}),
        Wave04Operation.PREVENT_DUPLICATE: frozenset({"candidate_number"}),
        Wave04Operation.RENEW_PRESCRIPTION: frozenset({"source_prescription_id"}),
        Wave04Operation.TRACK_BATCH: frozenset({"batch_number", "expiry_date", "quantity_initial"}),
        Wave04Operation.RECONCILE_STOCK: frozenset({"movement_type", "quantity"}),
        Wave04Operation.TRACE_RECALL: frozenset({"recall_ref", "affected_patients"}),
        Wave04Operation.CONTROLLED_CUSTODY: frozenset({"witness_ref", "custody_ref"}),
        Wave04Operation.ATTEST_PHARMACIST: frozenset({"attestation"}),
        Wave04Operation.REPLAY_OFFLINE: frozenset({"original_event_id", "idempotency_key"}),
        Wave04Operation.EMIT_DOMAIN_EVENT: frozenset({"event_label"}),
    }

    def __post_init__(self) -> None:
        if not is_synthetic_id(self.tenant_id) or not is_synthetic_id(self.aggregate_id):
            raise InvalidLifecycleCommand("tenant and aggregate ids must be SYN- prefixed")
        try:
            normalized_key = ClinicalCommandGuard.require_idempotency_key(self.idempotency_key)
        except HTTPException as exc:
            raise InvalidLifecycleCommand("idempotency key rejected by canonical guard") from exc
        object.__setattr__(self, "idempotency_key", normalized_key)
        if self.expected_version < 0:
            raise InvalidLifecycleCommand("expected_version cannot be negative")
        if self.quantity < 0:
            raise InvalidLifecycleCommand("quantity cannot be negative")
        allowed_payload = self._PAYLOAD_ALLOWLIST[self.operation]
        unknown = set(self.payload) - allowed_payload
        if unknown:
            raise InvalidLifecycleCommand(f"unknown payload properties: {sorted(unknown)}")
        if self.failure_point not in (None, "after_write"):
            raise InvalidLifecycleCommand("unknown failure point")
        for reference in (self.batch_id, self.drug_catalog_id, self.event_id, self.correlation_id):
            if reference is not None and not is_synthetic_id(reference):
                raise InvalidLifecycleCommand("optional references must be SYN- prefixed")

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> TransitionCommand:
        """Build a command from untrusted input using an explicit allowlist."""
        allowed = {item.name for item in fields(cls)} - {"_PAYLOAD_ALLOWLIST"}
        unknown = set(value) - allowed
        if unknown:
            raise InvalidLifecycleCommand(f"unknown command properties: {sorted(unknown)}")
        payload = value.get("payload", {})
        if not isinstance(payload, Mapping):
            raise InvalidLifecycleCommand("payload must be a mapping")
        data = dict(value)
        data["payload"] = dict(payload)
        try:
            data["operation"] = Wave04Operation(value["operation"])
        except KeyError as exc:
            raise InvalidLifecycleCommand("operation is required") from exc
        except ValueError as exc:
            raise InvalidLifecycleCommand("unknown lifecycle operation") from exc
        actor = data.get("actor")
        if isinstance(actor, Mapping):
            actor_fields = {item.name for item in fields(Wave04Actor)}
            unknown_actor = set(actor) - actor_fields
            if unknown_actor:
                raise InvalidLifecycleCommand(f"unknown actor properties: {sorted(unknown_actor)}")
            data["actor"] = Wave04Actor(**dict(actor))
        try:
            return cls(**data)
        except TypeError as exc:
            raise InvalidLifecycleCommand(f"command construction failed: {exc}") from exc


@dataclass(frozen=True, slots=True)
class TransitionReceipt:
    """Auditable result of one successful transition."""

    operation: Wave04Operation
    tenant_id: str
    aggregate_id: str
    state_before: LifecycleState
    state_after: LifecycleState
    version_before: int
    version_after: int
    event_type: str
    authorization_reason: str
    policy_status: str
    audit_reference: str
    outbox_id: int | None
    canonical_entity_id: str | None = None


class AuthorizationPort(Protocol):
    """Bridge to the canonical authorization decision service."""

    async def authorize(
        self,
        *,
        actor: Wave04Actor,
        permission: str,
        resource_id: str,
    ) -> AuthorizationDecision: ...


class AuditPort(Protocol):
    """Bridge to the canonical tamper-evident audit writer."""

    def record(
        self,
        *,
        action: str,
        actor: Wave04Actor,
        tenant_id: str,
        resource_type: str,
        resource_id: str,
        details: Mapping[str, Any],
    ) -> str: ...


class LifecycleRepository(Protocol):
    """Injected persistence boundary with explicit snapshot/rollback semantics."""

    def get(self, *, tenant_id: str, aggregate_id: str) -> LifecycleRecord: ...

    def put(self, record: LifecycleRecord) -> None: ...

    def claim_idempotency(
        self, *, tenant_id: str, key: str, fingerprint: str, resource_id: str
    ) -> None: ...

    def inbox_get(self, *, tenant_id: str, event_id: str) -> InboxEntry | None: ...

    def inbox_put(self, entry: InboxEntry) -> None: ...

    def snapshot(self) -> Any: ...

    def restore(self, snapshot: Any) -> None: ...

    def commit(self) -> None: ...


class CanonicalAuditAdapter:
    """Production adapter: delegates to the canonical audit writer."""

    def __init__(self, db: Any) -> None:
        self._db = db

    def record(
        self,
        *,
        action: str,
        actor: Wave04Actor,
        tenant_id: str,
        resource_type: str,
        resource_id: str,
        details: Mapping[str, Any],
    ) -> str:
        try:
            int(resource_id)
        except ValueError:
            audit_resource_id = None
        else:
            audit_resource_id = int(resource_id)
        log_action(
            self._db,
            action=action,
            resource_type=resource_type,
            resource_id=audit_resource_id,
            user_id=int(actor.subject_id) if actor.subject_id.isdigit() else None,
            user_role=actor.role,
            details={
                **details,
                "tenant_id": tenant_id,
                "resource_id": resource_id,
            },
        )
        return f"AUDIT:{action}:{resource_id}"


# Explicit synthetic workflow rules.  These are state/policy rules only; they do
# not encode any clinical, legal, dose or controlled-medicine content.
_TRANSITIONS: Mapping[Wave04Operation, tuple[frozenset[LifecycleState], LifecycleState | None]] = {
    Wave04Operation.CREATE_PRESCRIPTION: (
        frozenset({LifecycleState.NEW}),
        LifecycleState.PRESCRIPTION_CREATED,
    ),
    Wave04Operation.VERIFY_PRESCRIBER: (
        frozenset({LifecycleState.PRESCRIPTION_CREATED}),
        LifecycleState.PRESCRIBER_VERIFIED,
    ),
    Wave04Operation.VALIDATE_CLINICAL: (
        frozenset({LifecycleState.PRESCRIBER_VERIFIED}),
        LifecycleState.CLINICALLY_VALIDATED,
    ),
    Wave04Operation.LINK_PATIENT: (
        frozenset({LifecycleState.CLINICALLY_VALIDATED}),
        LifecycleState.PATIENT_LINKED,
    ),
    Wave04Operation.VERIFY_PHARMACY: (
        frozenset({LifecycleState.PATIENT_LINKED}),
        LifecycleState.PHARMACY_VERIFIED,
    ),
    Wave04Operation.VERIFY_PRESCRIPTION: (
        frozenset({LifecycleState.PHARMACY_VERIFIED}),
        LifecycleState.PRESCRIPTION_VERIFIED,
    ),
    Wave04Operation.DISPENSE_FULL: (
        frozenset({LifecycleState.PRESCRIPTION_VERIFIED, LifecycleState.PARTIALLY_DISPENSED}),
        LifecycleState.DISPENSED,
    ),
    Wave04Operation.DISPENSE_PARTIAL: (
        frozenset({LifecycleState.PRESCRIPTION_VERIFIED, LifecycleState.PARTIALLY_DISPENSED}),
        LifecycleState.PARTIALLY_DISPENSED,
    ),
    Wave04Operation.CANCEL_PRESCRIPTION: (
        frozenset(
            {
                LifecycleState.PRESCRIPTION_CREATED,
                LifecycleState.PRESCRIBER_VERIFIED,
                LifecycleState.CLINICALLY_VALIDATED,
                LifecycleState.PATIENT_LINKED,
                LifecycleState.PHARMACY_VERIFIED,
                LifecycleState.PRESCRIPTION_VERIFIED,
                LifecycleState.PARTIALLY_DISPENSED,
            }
        ),
        LifecycleState.CANCELLED,
    ),
    Wave04Operation.PREVENT_DUPLICATE: (
        frozenset(LifecycleState),
        None,
    ),
    Wave04Operation.RENEW_PRESCRIPTION: (
        frozenset({LifecycleState.DISPENSED, LifecycleState.CANCELLED}),
        LifecycleState.RENEWED,
    ),
    Wave04Operation.TRACK_BATCH: (
        frozenset({LifecycleState.PRESCRIPTION_VERIFIED, LifecycleState.PARTIALLY_DISPENSED}),
        LifecycleState.BATCH_TRACKED,
    ),
    Wave04Operation.RECONCILE_STOCK: (
        frozenset(
            {
                LifecycleState.PRESCRIPTION_VERIFIED,
                LifecycleState.PARTIALLY_DISPENSED,
                LifecycleState.BATCH_TRACKED,
            }
        ),
        LifecycleState.STOCK_MOVEMENT_RECORDED,
    ),
    Wave04Operation.TRACE_RECALL: (
        frozenset({LifecycleState.DISPENSED, LifecycleState.PARTIALLY_DISPENSED}),
        LifecycleState.RECALL_TRACED,
    ),
    Wave04Operation.CONTROLLED_CUSTODY: (
        frozenset({LifecycleState.PRESCRIPTION_VERIFIED, LifecycleState.BATCH_TRACKED}),
        LifecycleState.CUSTODY_METADATA_RECORDED,
    ),
    Wave04Operation.ATTEST_PHARMACIST: (
        frozenset(LifecycleState),
        LifecycleState.AUDIT_ATTESTED,
    ),
    Wave04Operation.REPLAY_OFFLINE: (
        frozenset(
            {
                LifecycleState.PRESCRIPTION_VERIFIED,
                LifecycleState.PARTIALLY_DISPENSED,
                LifecycleState.REPLAY_APPLIED,
            }
        ),
        LifecycleState.REPLAY_APPLIED,
    ),
    Wave04Operation.EMIT_DOMAIN_EVENT: (
        frozenset(LifecycleState),
        None,
    ),
}

_RULE_DOMAINS: Mapping[Wave04Operation, tuple[str, ...]] = {
    Wave04Operation.CREATE_PRESCRIPTION: ("clinical", "official_id"),
    Wave04Operation.VERIFY_PRESCRIBER: ("privilege", "official_id"),
    Wave04Operation.VALIDATE_CLINICAL: ("clinical", "dose"),
    Wave04Operation.LINK_PATIENT: ("official_id",),
    Wave04Operation.VERIFY_PHARMACY: ("official_id", "regulator"),
    Wave04Operation.VERIFY_PRESCRIPTION: ("legal_schedule",),
    Wave04Operation.DISPENSE_FULL: ("legal_schedule", "dose", "controlled"),
    Wave04Operation.DISPENSE_PARTIAL: ("legal_schedule", "dose", "controlled"),
    Wave04Operation.CANCEL_PRESCRIPTION: ("legal_schedule",),
    Wave04Operation.PREVENT_DUPLICATE: ("legal_schedule",),
    Wave04Operation.RENEW_PRESCRIPTION: ("privilege", "dose", "legal_schedule"),
    Wave04Operation.TRACK_BATCH: ("official_id",),
    Wave04Operation.RECONCILE_STOCK: ("regulator",),
    Wave04Operation.TRACE_RECALL: ("regulator", "official_id"),
    Wave04Operation.CONTROLLED_CUSTODY: ("controlled", "regulator"),
    Wave04Operation.ATTEST_PHARMACIST: ("regulator",),
    Wave04Operation.REPLAY_OFFLINE: ("legal_schedule", "dose"),
    Wave04Operation.EMIT_DOMAIN_EVENT: ("regulator",),
}

_EVENT_TYPE: Mapping[Wave04Operation, str] = {
    operation: f"pharmacy.wave04.{operation.value}" for operation in Wave04Operation
}

_CLASSIFIED_OPERATIONS = frozenset(Wave04Operation)


class Wave04LifecycleService:
    """Orchestrate one auditable lifecycle transition inside a caller transaction.

    The service owns the state machine, idempotency, authorization checks, policy
    boundary checks, event emission and rollback.  Pharmacy rows are written only
    through the injected canonical :class:`PharmacyService`.
    """

    def __init__(
        self,
        *,
        db: Any,
        pharmacy: PharmacyService,
        repository: LifecycleRepository,
        authorization: AuthorizationPort,
        audit: AuditPort,
        policy: SyntheticPolicy | None = None,
    ) -> None:
        self.db = db
        self.pharmacy = pharmacy
        self.repository = repository
        self.authorization = authorization
        self.audit = audit
        self.policy = policy or SyntheticPolicy.blank()

    async def transition(self, command: TransitionCommand) -> TransitionReceipt:
        """Apply one transition or fail closed without partial side effects."""
        if command.operation not in _CLASSIFIED_OPERATIONS:  # pragma: no cover - enum guard
            raise InvalidLifecycleCommand("unknown lifecycle operation")
        snapshot = self.repository.snapshot()
        state = self.repository.get(tenant_id=command.tenant_id, aggregate_id=command.aggregate_id)
        if state.tenant_id != command.tenant_id:
            raise InvalidTransition("tenant mismatch")

        canonical_entity_id: str | None = None
        try:
            try:
                expected_version = ClinicalCommandGuard.require_expected_version(
                    str(command.expected_version),
                    current_version=state.version,
                    resource_name="wave04 pharmacy lifecycle",
                )
            except HTTPException as exc:
                raise InvalidTransition("expected version rejected by canonical guard") from exc
            if expected_version != state.version:
                raise InvalidTransition("version conflict")
            allowed_prior, target_state = _TRANSITIONS[command.operation]
            if state.state not in allowed_prior:
                raise InvalidTransition(
                    f"illegal transition from "
                    f"{getattr(state.state, 'value', str(state.state))} via {command.operation.value}"
                )
            fingerprint = self._fingerprint(command, state)

            self._check_policy(command)
            decision = await self.authorization.authorize(
                actor=command.actor,
                permission=self.policy.permission_for(command.operation),
                resource_id=command.aggregate_id,
            )
            if decision.decision is not AuthorizationDecisionValue.allow or not decision.allowed:
                raise UnauthorizedTransition(f"authorization denied: {decision.reason_code.value}")

            if command.operation is Wave04Operation.REPLAY_OFFLINE:
                self._check_replay(command)
            self.repository.claim_idempotency(
                tenant_id=command.tenant_id,
                key=command.idempotency_key,
                fingerprint=fingerprint,
                resource_id=command.aggregate_id,
            )
            canonical_entity_id = self._apply_canonical_persistence(command, state)
            new_state = target_state or state.state

            if command.failure_point == "after_write":
                raise SyntheticPersistenceFailure("synthetic failure injected after persistence")

            event_type = _EVENT_TYPE[command.operation]
            envelope = self._envelope(command, new_state, canonical_entity_id)
            outbox_event = emit_to_outbox(
                self.db,
                event_type=event_type,
                payload=asdict(envelope),
                aggregate_type="pharmacy.wave04.lifecycle",
            )
            self.db.flush()

            audit_details: dict[str, Any] = {
                "operation": command.operation.value,
                "state_before": state.state.value,
                "state_after": new_state.value,
                "version_before": state.version,
                "version_after": state.version + 1,
                "idempotency_key": command.idempotency_key,
                "authorization_reason": decision.reason_code.value,
                "policy_status": BLOCKED_NOT_APPROVED if not self.policy.approved else "APPROVED",
                "aggregate_id": command.aggregate_id,
                "canonical_entity_id": canonical_entity_id,
            }
            if command.operation is Wave04Operation.CONTROLLED_CUSTODY:
                audit_details.update(
                    record_kind="audit_event_metadata_only",
                    witness_ref=command.witness_ref or command.payload.get("witness_ref"),
                    custody_ref=command.payload.get("custody_ref"),
                )
            if command.operation is Wave04Operation.RECONCILE_STOCK:
                audit_details.update(record_kind="stock_movement_only", balance_reconciled=False)
            if command.operation is Wave04Operation.EMIT_DOMAIN_EVENT:
                audit_details["record_kind"] = "domain_event_only"
            audit_reference = self.audit.record(
                action=f"wave04.pharmacy.{command.operation.value}",
                actor=command.actor,
                tenant_id=command.tenant_id,
                resource_type="pharmacy_lifecycle",
                resource_id=command.aggregate_id,
                details=audit_details,
            )
            next_record = self._next_record(
                command, state, new_state, canonical_entity_id, fingerprint
            )
            self.repository.put(next_record)
            if hasattr(self.db, "commit"):
                self.db.commit()
            self.repository.commit()
            return TransitionReceipt(
                operation=command.operation,
                tenant_id=command.tenant_id,
                aggregate_id=command.aggregate_id,
                state_before=state.state,
                state_after=new_state,
                version_before=state.version,
                version_after=next_record.version,
                event_type=event_type,
                authorization_reason=decision.reason_code.value,
                policy_status=BLOCKED_NOT_APPROVED if not self.policy.approved else "APPROVED",
                audit_reference=audit_reference,
                outbox_id=getattr(outbox_event, "id", None),
                canonical_entity_id=canonical_entity_id,
            )
        except Exception:
            self.repository.restore(snapshot)
            if hasattr(self.db, "rollback"):
                self.db.rollback()
            raise

    @staticmethod
    def _fingerprint(command: TransitionCommand, state: LifecycleRecord) -> str:
        material = {
            "operation": command.operation.value,
            "tenant_id": command.tenant_id,
            "aggregate_id": command.aggregate_id,
            "expected_version": command.expected_version,
            "patient_ref": command.patient_ref,
            "quantity": command.quantity,
            "batch_id": command.batch_id,
            "drug_catalog_id": command.drug_catalog_id,
            "payload": dict(sorted(command.payload.items(), key=lambda pair: str(pair[0]))),
            "state": state.state.value,
        }
        return hashlib.sha256(
            json.dumps(material, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
        ).hexdigest()

    def _check_policy(self, command: TransitionCommand) -> None:
        if not self.policy.approved:
            raise PolicyBlocked(BLOCKED_NOT_APPROVED)
        for domain in _RULE_DOMAINS[command.operation]:
            boundary = self.policy.rules.get(domain)
            if boundary is None:
                raise PolicyBlocked(f"{domain}: {BLOCKED_NOT_APPROVED}")
            decision = boundary.evaluate(
                domain=domain,
                operation=command.operation,
                reference=command.aggregate_id,
            )
            if decision.outcome is not RuleOutcome.APPROVED:
                raise PolicyBlocked(f"{domain}: {decision.outcome.value} / {BLOCKED_NOT_APPROVED}")

    def _verify_assertion(
        self,
        assertion: SyntheticIdentityAssertion | None,
        *,
        kind: str,
        command: TransitionCommand,
        require_license: bool = False,
    ) -> None:
        if assertion is None or assertion.kind != kind or not assertion.verified:
            raise VerificationBlocked(f"{kind}: {BLOCKED_NOT_APPROVED}")
        if require_license and not assertion.license_verified:
            raise VerificationBlocked(f"license: {BLOCKED_NOT_APPROVED}")
        if not scope_matches(
            assertion.scope_type,
            assertion.scope_id,
            command.actor.scope_type,
            command.actor.scope_id,
        ):
            raise VerificationBlocked(f"scope: {BLOCKED_NOT_APPROVED}")

    def _apply_canonical_persistence(
        self,
        command: TransitionCommand,
        state: LifecycleRecord,
    ) -> str | None:
        """Delegate all pharmacy-row writes to the canonical PharmacyService."""
        operation = command.operation
        if operation is Wave04Operation.CREATE_PRESCRIPTION:
            if not command.prescription_number or not is_synthetic_id(command.prescription_number):
                raise InvalidLifecycleCommand("synthetic prescription_number is required")
            rx = self.pharmacy.create_prescription(
                {
                    "patient_id": command.patient_ref,
                    "prescription_number": command.prescription_number,
                    "status": PrescriptionStatus.ACTIVE,
                    "medication_name": command.payload.get("medication_name", "SYN med"),
                    "diagnosis": command.payload.get("diagnosis", "SYN diagnosis"),
                }
            )
            return rx.id
        if operation is Wave04Operation.VERIFY_PRESCRIBER:
            prescriber_ref = command.payload.get("prescriber_ref")
            if not isinstance(prescriber_ref, str):
                raise VerificationBlocked("prescriber_ref: " + BLOCKED_NOT_APPROVED)
            self._verify_assertion(
                self.policy.prescribers.get(prescriber_ref),
                kind="prescriber",
                command=command,
            )
            return None
        if operation is Wave04Operation.LINK_PATIENT:
            linkage_ref = command.payload.get("linkage_ref")
            if (
                not command.patient_ref
                or self.policy.patient_links.get(str(linkage_ref)) != command.patient_ref
            ):
                raise VerificationBlocked("patient linkage: " + BLOCKED_NOT_APPROVED)
            return None
        if operation is Wave04Operation.VERIFY_PHARMACY:
            pharmacy_ref = command.payload.get("pharmacy_ref")
            if not isinstance(pharmacy_ref, str):
                raise VerificationBlocked("pharmacy_ref: " + BLOCKED_NOT_APPROVED)
            self._verify_assertion(
                self.policy.pharmacies.get(pharmacy_ref),
                kind="pharmacy",
                command=command,
                require_license=True,
            )
            return None
        if operation is Wave04Operation.PREVENT_DUPLICATE:
            candidate = command.payload.get("candidate_number")
            if not isinstance(candidate, str) or not is_synthetic_id(candidate):
                raise InvalidLifecycleCommand("synthetic candidate_number is required")
            existing = (
                self.db.query(Prescription)
                .filter(Prescription.prescription_number == candidate)
                .all()
            )
            if existing or candidate == state.prescription_number:
                raise InvalidLifecycleCommand("duplicate prescription number blocked")
            return None
        if operation is Wave04Operation.VERIFY_PRESCRIPTION:
            prescription_id = command.payload.get("prescription_id") or state.prescription_id
            rx = self.pharmacy.get_prescription(str(prescription_id))
            if rx is None:
                raise VerificationBlocked("prescription not found in current tenant")
            self.pharmacy.update_prescription_status(rx.id, PrescriptionStatus.ACTIVE)
            return rx.id
        if operation in (Wave04Operation.DISPENSE_FULL, Wave04Operation.DISPENSE_PARTIAL):
            return self._write_dispense(command, state)
        if operation is Wave04Operation.CANCEL_PRESCRIPTION:
            if not state.prescription_id:
                raise InvalidLifecycleCommand(
                    "prescription linkage is required before cancellation"
                )
            rx = self.pharmacy.cancel_prescription(state.prescription_id)
            if rx is None:
                raise VerificationBlocked("prescription not found in current tenant")
            return rx.id
        if operation is Wave04Operation.RENEW_PRESCRIPTION:
            source = command.payload.get("source_prescription_id") or command.source_prescription_id
            if not source:
                raise InvalidLifecycleCommand("source_prescription_id is required")
            renewal = self.pharmacy.renew_prescription(str(source))
            if renewal is None:
                raise VerificationBlocked("source prescription not found in current tenant")
            return renewal.id
        if operation is Wave04Operation.TRACK_BATCH:
            if not command.drug_catalog_id:
                raise InvalidLifecycleCommand("drug_catalog_id is required")
            batch = self.pharmacy.create_batch(
                command.drug_catalog_id,
                {
                    "batch_number": command.payload.get("batch_number", "SYN-BATCH"),
                    "expiry_date": command.payload.get("expiry_date", "2099-12-31"),
                    "quantity_initial": command.payload.get("quantity_initial", 10),
                },
            )
            if batch is None:
                raise VerificationBlocked("drug catalog not found in current tenant")
            return batch.id
        if operation is Wave04Operation.RECONCILE_STOCK:
            if not command.drug_catalog_id:
                raise InvalidLifecycleCommand("drug_catalog_id is required")
            # Movement-only: balance reconciliation requires an owner-approved
            # expected-vs-observed rule and is not implemented here.
            movement = self.pharmacy.create_movement(
                {
                    "drug_catalog_id": command.drug_catalog_id,
                    "batch_id": command.batch_id,
                    "movement_type": command.payload.get("movement_type", "adjusted"),
                    "quantity": command.quantity,
                    "reference_type": "wave04.movement",
                    "reference_id": command.aggregate_id,
                }
            )
            return movement.id
        if operation is Wave04Operation.TRACE_RECALL:
            if not command.drug_catalog_id or not command.batch_id:
                raise InvalidLifecycleCommand(
                    "drug_catalog_id and batch_id are required for recall trace"
                )
            recall = self.pharmacy.create_recall(
                {
                    "recall_number": command.payload.get("recall_ref", command.aggregate_id),
                    "drug_catalog_id": command.drug_catalog_id,
                    "batch_id": command.batch_id,
                    "status": "active",
                    "reason": "synthetic trace only",
                }
            )
            return recall.id
        if operation is Wave04Operation.REPLAY_OFFLINE:
            return self._write_dispense(command, state)
        if operation is Wave04Operation.CONTROLLED_CUSTODY:
            witness = command.witness_ref or command.payload.get("witness_ref")
            if not isinstance(witness, str) or not is_synthetic_id(witness):
                raise VerificationBlocked("witness: " + BLOCKED_NOT_APPROVED)
            if not command.payload.get("custody_ref"):
                raise InvalidLifecycleCommand("custody_ref is required")
            # No custody port or row exists. Only audit/event metadata is written.
            return None
        if operation is Wave04Operation.EMIT_DOMAIN_EVENT:
            # The outbox event is written by transition(); state is unchanged.
            return None
        return None

    def _write_dispense(self, command: TransitionCommand, state: LifecycleRecord) -> str:
        if not state.prescription_id:
            raise InvalidLifecycleCommand("prescription linkage is required before dispensing")
        if not command.drug_catalog_id or not command.batch_id:
            raise InvalidLifecycleCommand("drug_catalog_id and batch_id are required")
        verifier = command.verifier_ref or command.payload.get("verifier_ref")
        if not isinstance(verifier, str) or not is_synthetic_id(verifier):
            raise VerificationBlocked("distinct verifier: " + BLOCKED_NOT_APPROVED)
        if verifier == command.actor.subject_id:
            raise VerificationBlocked(
                "distinct verifier required: dispenser cannot verify own dispense"
            )
        if command.quantity <= 0:
            raise InvalidLifecycleCommand("dispensed quantity must be positive")
        record = self.pharmacy.create_dispense_record(
            {
                "prescription_id": state.prescription_id,
                "patient_id": command.patient_ref,
                "dispensed_by": command.actor.subject_id,
                "verified_by": verifier,
                "quantity_dispensed": command.quantity,
                "drug_catalog_id": command.drug_catalog_id,
                "batch_id": command.batch_id,
                "metadata_": {"wave04_kind": command.operation.value},
            }
        )
        if command.operation is Wave04Operation.DISPENSE_FULL:
            self.pharmacy.update_prescription_status(
                state.prescription_id, PrescriptionStatus.COMPLETED
            )
        return record.id

    def _check_replay(self, command: TransitionCommand) -> None:
        if not command.event_id:
            raise InvalidLifecycleCommand("offline replay requires event_id")
        existing = self.repository.inbox_get(tenant_id=command.tenant_id, event_id=command.event_id)
        if existing is None:
            self.repository.inbox_put(
                InboxEntry(
                    event_id=command.event_id,
                    event_type=_EVENT_TYPE[Wave04Operation.REPLAY_OFFLINE],
                    schema_version=1,
                    source_service="wave04.synthetic.offline",
                    tenant_id=command.tenant_id,
                    entity_id=command.aggregate_id,
                    correlation_id=command.correlation_id or command.event_id,
                    idempotency_key=command.idempotency_key,
                    actor_id=command.actor.subject_id,
                    payload=json.dumps(dict(command.payload), sort_keys=True),
                    status="processed",
                    fingerprint=self._fingerprint(
                        command, LifecycleRecord.initial(command.aggregate_id, command.tenant_id)
                    ),
                )
            )
            return
        if existing.tenant_id != command.tenant_id:
            raise ReplayConflict("replay tenant mismatch")
        if existing.status == "processed":
            raise DuplicateReplay("offline event already applied; no second dispense")
        if existing.idempotency_key != command.idempotency_key or existing.fingerprint:
            raise ReplayConflict("offline event payload conflicts with stored inbox entry")

    def _envelope(
        self,
        command: TransitionCommand,
        new_state: LifecycleState,
        canonical_entity_id: str | None,
    ) -> NationalDomainEvent:
        return NationalDomainEvent(
            event_type=_EVENT_TYPE[command.operation],
            aggregate_id=command.aggregate_id,
            aggregate_type="pharmacy.prescription",
            payload={
                "operation": command.operation.value,
                "tenant_id": command.tenant_id,
                "state_after": new_state.value,
                "canonical_entity_id": canonical_entity_id,
                "quantity": command.quantity,
                "batch_id": command.batch_id,
                "idempotency_key": command.idempotency_key,
                "policy_status": "APPROVED" if self.policy.approved else BLOCKED_NOT_APPROVED,
            },
            request_id=command.correlation_id or "",
            user_id=command.actor.subject_id,
            org_id=command.actor.organization_id,
            correlation_id=command.correlation_id or command.aggregate_id,
            causation_id=command.event_id or "",
            version=1,
        )

    @staticmethod
    def _next_record(
        command: TransitionCommand,
        state: LifecycleRecord,
        new_state: LifecycleState,
        canonical_entity_id: str | None,
        fingerprint: str,
    ) -> LifecycleRecord:
        patient_ref = state.patient_ref or command.patient_ref
        prescription_id = state.prescription_id or canonical_entity_id
        if command.operation is Wave04Operation.RENEW_PRESCRIPTION:
            prescription_id = canonical_entity_id or state.prescription_id
        batch_ids = state.batch_ids
        if command.batch_id and command.batch_id not in batch_ids:
            batch_ids = (*batch_ids, command.batch_id)
        affected = state.affected_patients
        payload_patients = command.payload.get("affected_patients")
        if isinstance(payload_patients, (list, tuple)):
            candidates = tuple(str(item) for item in payload_patients)
            if candidates and candidates != affected:
                affected = tuple(candidates)
        elif patient_ref and patient_ref not in affected:
            affected = (*affected, patient_ref)
        return replace(
            state,
            state=new_state,
            version=state.version + 1,
            patient_ref=patient_ref,
            prescription_id=prescription_id,
            prescription_number=command.prescription_number or state.prescription_number,
            related_aggregate_id=canonical_entity_id
            if command.operation is Wave04Operation.RENEW_PRESCRIPTION
            else state.related_aggregate_id,
            batch_ids=batch_ids,
            affected_patients=affected,
            dispensed_quantity=state.dispensed_quantity
            + (
                command.quantity
                if command.operation
                in (
                    Wave04Operation.DISPENSE_FULL,
                    Wave04Operation.DISPENSE_PARTIAL,
                    Wave04Operation.REPLAY_OFFLINE,
                )
                else 0
            ),
            integrity_hash=hashlib.sha256(
                f"{fingerprint}:{state.integrity_hash}:{new_state.value}:{state.version + 1}".encode()
            ).hexdigest(),
        )
