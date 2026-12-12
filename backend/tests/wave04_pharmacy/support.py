"""Synthetic, process-local support for Wave 04 Workstream B tests.

The fakes replace only persistence, audit capture and external decision
adapters.  Authorization decisions come from the canonical
``AuthorizationService``; pharmacy writes go through canonical
``PharmacyService``; events go through canonical ``emit_to_outbox``.  No network,
no real identifier, no production database and no clinical rule is involved.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from app.identity.models.assignment import Assignment
from app.identity.models.policy import IdentityPolicy
from app.identity.services.authorization_decision import (
    AuthorizationDecision,
    AuthorizationDecisionValue,
    AuthorizationReason,
)
from app.identity.services.authorization_service import AuthorizationService
from app.pharmacy.enums import StockMovementType, StorageCondition
from app.pharmacy.models import DrugBatch, DrugCatalog, StockLevel
from app.pharmacy.services import PharmacyService
from app.pharmacy.wave04_lifecycle import (
    BLOCKED_NOT_APPROVED,
    AuditPort,
    AuthorizationPort,
    InboxEntry,
    LifecycleRecord,
    LifecycleRepository,
    LifecycleState,
    RuleDecision,
    RuleOutcome,
    RulePort,
    SyntheticIdentityAssertion,
    SyntheticPolicy,
    TransitionCommand,
    Wave04Actor,
    Wave04LifecycleService,
    Wave04Operation,
)
from sqlalchemy.sql.elements import (
    AsBoolean,
    BinaryExpression,
    BindParameter,
    BooleanClauseList,
    Grouping,
    UnaryExpression,
)

TENANT = "SYN-W04-TENANT-0001"
FOREIGN_TENANT = "SYN-W04-TENANT-9999"
PATIENT = "SYN-W04-PATIENT-0001"
SECOND_PATIENT = "SYN-W04-PATIENT-0002"
PRESCRIBER = "SYN-W04-PRSCR-0001"
PHARMACIST = "SYN-W04-PHARM-0001"
VERIFIER = "SYN-W04-PHARM-0002"
WITNESS = "SYN-W04-PHARM-0003"
PHARMACY_REF = "SYN-W04-FACILITY-0001"
ORG_ID = "SYN-W04-ORG-0001"
FACILITY_ID = 41
DRUG_ID = "SYN-W04-DRUG-0001"
BATCH_ID = "SYN-W04-BATCH-0001"
RX_NUMBER = "SYN-W04-PRES-0001"
POLICY_ID = "SYN-W04-POLICY-0001"

_AUTHORIZATION_ROLE = "SYN-W04-ROLE-AUTH"
_FOREIGN_ROLE = "SYN-W04-ROLE-FOREIGN"
_ROLE = "SYN-W04-ROLE-PHARMACY"


def run(coroutine: Any) -> Any:
    """Run one synthetic async lifecycle call from synchronous pytest tests."""
    return asyncio.run(coroutine)


def actor(
    *,
    subject_id: str = PHARMACIST,
    tenant_id: str = TENANT,
    profession: str = "pharmacist",
    scope_id: str | None = PHARMACY_REF,
) -> Wave04Actor:
    return Wave04Actor(
        subject_id=subject_id,
        tenant_id=tenant_id,
        organization_id=ORG_ID,
        facility_resource_id=FACILITY_ID,
        role="pharmacist" if profession == "pharmacist" else "prescriber",
        profession=profession,
        scope_id=scope_id,
    )


def command(
    operation: Wave04Operation,
    *,
    aggregate_id: str = "SYN-W04-RX-0001",
    idempotency_key: str,
    expected_version: int = 0,
    tenant_id: str = TENANT,
    actor_context: Wave04Actor | None = None,
    patient_ref: str | None = None,
    prescription_number: str | None = None,
    quantity: int = 0,
    batch_id: str | None = None,
    drug_catalog_id: str | None = None,
    event_id: str | None = None,
    correlation_id: str | None = None,
    witness_ref: str | None = None,
    verifier_ref: str | None = None,
    source_prescription_id: str | None = None,
    payload: Mapping[str, Any] | None = None,
    failure_point: str | None = None,
) -> TransitionCommand:
    return TransitionCommand(
        operation=operation,
        tenant_id=tenant_id,
        aggregate_id=aggregate_id,
        actor=actor_context or actor(),
        idempotency_key=idempotency_key,
        expected_version=expected_version,
        patient_ref=patient_ref,
        prescription_number=prescription_number,
        quantity=quantity,
        batch_id=batch_id,
        drug_catalog_id=drug_catalog_id,
        event_id=event_id,
        correlation_id=correlation_id,
        witness_ref=witness_ref,
        verifier_ref=verifier_ref,
        source_prescription_id=source_prescription_id,
        payload=dict(payload or {}),
        failure_point=failure_point,
    )


# ── canonical authorization decision adapter ────────────────────────────────


class _AssignmentRepo:
    def __init__(self, assignments: Iterable[Assignment]) -> None:
        self._items = tuple(assignments)

    async def find_by_person_id(self, person_id: str) -> list[Assignment]:
        return [item for item in self._items if item.person_id == person_id]

    async def find_by_organization_id(self, org_id: str) -> list[Assignment]:
        return [
            item for item in self._items if str(item.clinical_organization_resource_id) == org_id
        ]


class _PolicyRepo:
    def __init__(self, policies: Iterable[IdentityPolicy]) -> None:
        self._items = tuple(policies)

    async def find_enabled_for_action(self, action: str) -> list[IdentityPolicy]:
        return [item for item in self._items if item.is_enabled and action in (item.actions or [])]


class CanonicalAuthorizationPort:
    """Call the canonical decision service and record its outcome."""

    def __init__(self, *, permissions: Iterable[str], tenant_id: str = TENANT) -> None:
        self.tenant_id = tenant_id
        self.permissions = tuple(sorted(set(permissions)))
        self.decisions: list[tuple[str, bool, str]] = []
        resources = sorted({permission.rsplit(".", 1)[0] for permission in self.permissions})
        assignments = [
            Assignment(
                id="SYN-W04-ASN-0001",
                uuid="SYN-W04-ASN-UUID-0001",
                person_id=PHARMACIST,
                role_id=_AUTHORIZATION_ROLE,
                status="active",
                is_active=True,
                clinical_organization_resource_id=ORG_ID,
                clinical_facility_resource_id=FACILITY_ID,
            ),
            Assignment(
                id="SYN-W04-ASN-9999",
                uuid="SYN-W04-ASN-UUID-9999",
                person_id="SYN-W04-FOREIGN-0001",
                role_id=_FOREIGN_ROLE,
                status="active",
                is_active=True,
                clinical_organization_resource_id=FOREIGN_TENANT,
                clinical_facility_resource_id=FACILITY_ID + 1,
            ),
        ]
        policies = [
            IdentityPolicy(
                id="SYN-W04-POLICY-AUTH-0001",
                uuid="SYN-W04-POLICY-UUID-0001",
                policy_id=POLICY_ID,
                name="Synthetic Wave 04 pharmacy policy",
                policy_type="access",
                effect="allow",
                actions=list(self.permissions),
                resources=resources,
                subjects={"role_ids": [_AUTHORIZATION_ROLE]},
                conditions={
                    "clinical_organization_resource_ids": [ORG_ID],
                    "clinical_facility_resource_ids": [FACILITY_ID],
                },
                created_by="SYN-W04-AUTHOR",
                is_enabled=True,
                is_active=True,
            )
        ]
        service = AuthorizationService(None)  # type: ignore[arg-type]
        service.assignment_repo = _AssignmentRepo(assignments)  # type: ignore[assignment]
        service.policy_repo = _PolicyRepo(policies)  # type: ignore[assignment]
        self.service = service

    async def authorize(
        self,
        *,
        actor: Wave04Actor,
        permission: str,
        resource_id: str,
    ) -> AuthorizationDecision:
        if actor.tenant_id != self.tenant_id:
            decision = AuthorizationDecision.deny(AuthorizationReason.cross_tenant_denied)
        else:
            allowed = await self.service.has_permission(
                actor.subject_id,
                permission,
                actor.organization_id,
                actor.facility_resource_id,
            )
            decision = (
                AuthorizationDecision.allow(policy_id=POLICY_ID, policy_version="synthetic-1")
                if allowed
                else AuthorizationDecision.deny(AuthorizationReason.permission_missing)
            )
        self.decisions.append((permission, decision.allowed, decision.reason_code.value))
        return decision

    def allowed(self) -> tuple[bool, ...]:
        return tuple(allowed for _, allowed, _ in self.decisions)


# ── synthetic policy and rule boundaries ────────────────────────────────────


@dataclass(frozen=True, slots=True)
class SyntheticRuleBoundary:
    """Owner-injected, synthetic-only rule decision; contains no rule content."""

    domain: str
    outcome: RuleOutcome = RuleOutcome.APPROVED
    rule_id: str = "SYN-W04-RULE-0001"
    version: str = "synthetic-1"

    def evaluate(self, *, domain: str, operation: Wave04Operation, reference: str) -> RuleDecision:
        del operation, reference
        if domain != self.domain:
            return RuleDecision(
                RuleOutcome.NOT_APPROVED, self.rule_id, self.version, "domain mismatch"
            )
        return RuleDecision(self.outcome, self.rule_id, self.version)


DOMAINS = (
    "clinical",
    "dose",
    "privilege",
    "official_id",
    "regulator",
    "legal_schedule",
    "controlled",
)
PERMISSIONS = tuple(f"synthetic.pharmacy.{operation.value}" for operation in Wave04Operation)


def build_policy(
    *,
    approved: bool = True,
    blocked_domains: Iterable[str] = (),
    permissions: Iterable[str] = PERMISSIONS,
) -> SyntheticPolicy:
    blocked = set(blocked_domains)
    return SyntheticPolicy(
        approved=approved,
        policy_id=POLICY_ID,
        version="synthetic-1",
        source="SYN-W04-SOURCE-0001",
        permissions={
            operation.value: permission
            for operation, permission in zip(Wave04Operation, permissions, strict=False)
        },
        rules={
            domain: SyntheticRuleBoundary(
                domain=domain,
                outcome=RuleOutcome.BLOCKED if domain in blocked else RuleOutcome.APPROVED,
            )
            for domain in DOMAINS
        },
        prescribers={
            PRESCRIBER: SyntheticIdentityAssertion(
                reference=PRESCRIBER,
                verified=True,
                verification_source="SYN-W04-REGISTRY-0001",
                kind="prescriber",
                scope_type="facility",
                scope_id=PHARMACY_REF,
                license_verified=True,
            )
        },
        pharmacies={
            PHARMACY_REF: SyntheticIdentityAssertion(
                reference=PHARMACY_REF,
                verified=True,
                verification_source="SYN-W04-REGISTRY-0002",
                kind="pharmacy",
                scope_type="facility",
                scope_id=PHARMACY_REF,
                license_verified=True,
            )
        },
        patient_links={"SYN-W04-LINK-0001": PATIENT, "SYN-W04-LINK-0002": SECOND_PATIENT},
        required_approvals=("D-021", "F-083", "ADR-J"),
    )


def authorization_port(*, permissions: Iterable[str] = PERMISSIONS) -> CanonicalAuthorizationPort:
    return CanonicalAuthorizationPort(permissions=permissions)


# ── audit sink ───────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class AuditEntry:
    sequence: int
    action: str
    actor_id: str
    tenant_id: str
    resource_id: str
    details: Mapping[str, Any]
    previous_hash: str
    chain_hash: str


@dataclass(slots=True)
class RecordingAuditPort:
    """Test-local hash-chained audit capture; no file or database is written."""

    entries: list[AuditEntry] = field(default_factory=list)
    _previous_hash: str = field(default="0" * 64)

    @staticmethod
    def _digest(previous: str, values: Mapping[str, Any]) -> str:
        material = (
            f"{previous}:{json.dumps(values, sort_keys=True, ensure_ascii=False, default=str)}"
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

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
        del resource_type
        values = {
            "sequence": len(self.entries) + 1,
            "action": action,
            "actor_id": actor.subject_id,
            "tenant_id": tenant_id,
            "resource_id": resource_id,
            "details": dict(details),
        }
        chain_hash = self._digest(self._previous_hash, values)
        self.entries.append(
            AuditEntry(
                previous_hash=self._previous_hash,
                chain_hash=chain_hash,
                **values,
            )
        )
        self._previous_hash = chain_hash
        return f"AUDIT-{chain_hash[:16]}"

    def snapshot(self) -> tuple[tuple[AuditEntry, ...], str]:
        return tuple(self.entries), self._previous_hash

    def restore(self, snapshot: tuple[tuple[AuditEntry, ...], str]) -> None:
        entries, previous = snapshot
        self.entries[:] = list(entries)
        self._previous_hash = previous

    def verify_chain(self) -> bool:
        previous = "0" * 64
        for index, entry in enumerate(self.entries, start=1):
            values = {
                "sequence": index,
                "action": entry.action,
                "actor_id": entry.actor_id,
                "tenant_id": entry.tenant_id,
                "resource_id": entry.resource_id,
                "details": dict(entry.details),
            }
            if entry.previous_hash != previous or entry.chain_hash != self._digest(
                previous, values
            ):
                return False
            previous = entry.chain_hash
        return True

    def actions(self) -> tuple[str, ...]:
        return tuple(entry.action for entry in self.entries)


@dataclass(slots=True)
class CanonicalAuditSink:
    """Captures canonical ``PharmacyService.log_action`` calls."""

    actions: list[str] = field(default_factory=list)

    def record(
        self,
        db: Any,
        *,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        user_id: int | None = None,
        details: str | None = None,
    ) -> None:
        del db, resource_type, resource_id, user_id, details
        self.actions.append(action)


# ── deterministic in-memory session and repository ─────────────────────────


def _literal(node: Any) -> Any:
    if isinstance(node, BindParameter):
        return node.value
    return getattr(node, "value", node)


def _column_key(node: Any) -> str:
    key = getattr(node, "key", None)
    if isinstance(key, str) and key:
        return key
    name = getattr(node, "name", None)
    if isinstance(name, str) and name:
        return name
    raise TypeError(f"unsupported column expression: {node!r}")


def _matches(row: Any, predicate: Any) -> bool:
    if callable(predicate) and not isinstance(predicate, type):
        return bool(predicate(row))
    if isinstance(predicate, Grouping):
        return _matches(row, predicate.element)
    if isinstance(predicate, AsBoolean):
        value = getattr(row, _column_key(predicate.element))
        operator = getattr(predicate.operator, "__name__", "")
        if operator == "is_false":
            return not bool(value)
        if operator == "is_true":
            return bool(value)
        if operator == "not_":
            return not bool(value)
        raise TypeError(f"unsupported boolean operator: {operator}")
    if isinstance(predicate, UnaryExpression):
        value = getattr(row, _column_key(predicate.element))
        operator = getattr(predicate.operator, "__name__", "")
        if operator == "not_":
            return not bool(value)
        raise TypeError(f"unsupported unary operator: {operator}")
    if isinstance(predicate, BinaryExpression):
        actual = getattr(row, _column_key(predicate.left))
        expected = _literal(predicate.right)
        operator = getattr(predicate.operator, "__name__", "")
        if operator == "eq":
            return bool(actual == expected)
        if operator == "ne":
            return bool(actual != expected)
        if operator == "is_":
            return bool(actual is expected)
        if operator == "is_not":
            return bool(actual is not expected)
        if operator == "in_":
            return bool(actual in expected)
        if operator == "ge":
            return bool(actual >= expected)
        if operator == "gt":
            return bool(actual > expected)
        if operator == "le":
            return bool(actual <= expected)
        if operator == "lt":
            return bool(actual < expected)
        raise TypeError(f"unsupported binary operator: {operator}")
    if isinstance(predicate, BooleanClauseList):
        return all(_matches(row, clause) for clause in predicate.clauses)
    raise TypeError(f"unsupported predicate: {predicate!r}")


class _FakeQuery:
    def __init__(self, rows: Iterable[Any], session: InMemorySession) -> None:
        self._rows = list(rows)
        self._session = session

    def filter(self, *predicates: Any) -> _FakeQuery:
        rows = [
            row for row in self._rows if all(_matches(row, predicate) for predicate in predicates)
        ]
        return _FakeQuery(rows, self._session)

    def with_for_update(self, **_: Any) -> _FakeQuery:
        return self

    def order_by(self, *_: Any) -> _FakeQuery:
        return self

    def offset(self, value: int) -> _FakeQuery:
        return _FakeQuery(self._rows[value:], self._session)

    def limit(self, value: int) -> _FakeQuery:
        return _FakeQuery(self._rows[:value], self._session)

    def count(self) -> int:
        return len(self._rows)

    def all(self) -> list[Any]:
        return list(self._rows)

    def first(self) -> Any | None:
        return self._rows[0] if self._rows else None


class InMemorySession:
    """Object store with explicit commit/rollback snapshots (not a real DB)."""

    def __init__(self) -> None:
        self.objects: list[Any] = []
        self.flush_count = 0
        self.commit_count = 0
        self.rollback_count = 0
        self._entity_sequence = 0
        self._snapshot: tuple[tuple[Any, dict[str, Any]], ...] = ()

    def add(self, instance: Any) -> None:
        if not any(existing is instance for existing in self.objects):
            self.objects.append(instance)

    def flush(self) -> None:
        self.flush_count += 1
        for instance in self.objects:
            if getattr(instance, "id", "sentinel") is None:
                self._entity_sequence += 1
                if instance.__class__.__name__ == "OutboxEvent":
                    instance.id = self._entity_sequence
                else:
                    instance.id = f"SYN-W04-ENT-{self._entity_sequence:04d}"

    def commit(self) -> None:
        self.commit_count += 1
        self._snapshot = self._capture()

    def rollback(self) -> None:
        self.rollback_count += 1
        if not self._snapshot:
            return
        saved = self._snapshot
        instances = {instance for instance, _ in saved}
        self.objects[:] = [instance for instance in self.objects if instance in instances]
        for instance, values in saved:
            instance.__dict__.clear()
            instance.__dict__.update(values)

    def query(self, model: type) -> _FakeQuery:
        return _FakeQuery(
            (instance for instance in self.objects if isinstance(instance, model)),
            self,
        )

    def get_bind(self) -> None:
        return None

    def execute(self, *_: Any, **__: Any) -> None:
        return None

    def _capture(self) -> tuple[tuple[Any, dict[str, Any]], ...]:
        return tuple((instance, dict(instance.__dict__)) for instance in self.objects)

    def of_type(self, model: type) -> list[Any]:
        return [instance for instance in self.objects if isinstance(instance, model)]


class InMemoryLifecycleRepository:
    """Snapshotting in-memory lifecycle store with canonical inbox uniqueness."""

    def __init__(self) -> None:
        self.records: dict[tuple[str, str], LifecycleRecord] = {}
        self.idempotency: dict[tuple[str, str], tuple[str, str]] = {}
        self.inbox: dict[tuple[str, str], InboxEntry] = {}
        self.commits = 0
        self._snapshot: tuple[dict[Any, Any], dict[Any, Any], dict[Any, Any], int] | None = None

    def get(self, *, tenant_id: str, aggregate_id: str) -> LifecycleRecord:
        key = (tenant_id, aggregate_id)
        return self.records.get(key, LifecycleRecord.initial(aggregate_id, tenant_id))

    def put(self, record: LifecycleRecord) -> None:
        self.records[(record.tenant_id, record.aggregate_id)] = record

    def claim_idempotency(
        self,
        *,
        tenant_id: str,
        key: str,
        fingerprint: str,
        resource_id: str,
    ) -> None:
        identity = (tenant_id, key)
        previous = self.idempotency.get(identity)
        if previous is not None:
            from app.pharmacy.wave04_lifecycle import IdempotencyConflict

            error = "idempotency_key_reused" if previous[0] != fingerprint else "duplicate_command"
            raise IdempotencyConflict(error)
        self.idempotency[identity] = (fingerprint, resource_id)

    def inbox_get(self, *, tenant_id: str, event_id: str) -> InboxEntry | None:
        return self.inbox.get((tenant_id, event_id))

    def inbox_put(self, entry: InboxEntry) -> None:
        identity = (entry.tenant_id, entry.event_id)
        if identity in self.inbox:
            raise ValueError("inbox event_id already exists")
        idem_key = (entry.tenant_id, entry.idempotency_key)
        if any(key == idem_key for key in self.inbox):
            raise ValueError("inbox tenant/idempotency_key already exists")
        self.inbox[identity] = entry

    def snapshot(self) -> Any:
        return (
            dict(self.records),
            dict(self.idempotency),
            dict(self.inbox),
            self.commits,
        )

    def restore(self, snapshot: Any) -> None:
        records, idem, inbox, commits = snapshot
        self.records = dict(records)
        self.idempotency = dict(idem)
        self.inbox = dict(inbox)
        self.commits = commits

    def commit(self) -> None:
        self.commits += 1


@dataclass(slots=True)
class Wave04Harness:
    session: InMemorySession
    repository: InMemoryLifecycleRepository
    authorization: CanonicalAuthorizationPort
    audit: RecordingAuditPort
    canonical_audit: CanonicalAuditSink
    policy: SyntheticPolicy
    lifecycle: Wave04LifecycleService
    pharmacy: PharmacyService

    def state(
        self, aggregate_id: str = "SYN-W04-RX-0001", tenant_id: str = TENANT
    ) -> LifecycleState:
        return self.repository.get(tenant_id=tenant_id, aggregate_id=aggregate_id).state

    def record(self, aggregate_id: str = "SYN-W04-RX-0001") -> LifecycleRecord:
        return self.repository.get(tenant_id=TENANT, aggregate_id=aggregate_id)

    def events(self) -> list[Any]:
        from app.models.outbox import OutboxEvent

        return self.session.of_type(OutboxEvent)

    def event_types(self) -> tuple[str, ...]:
        return tuple(event.event_type for event in self.events())


def build_harness(
    monkeypatch: Any,
    *,
    policy: SyntheticPolicy | None = None,
    permissions: Iterable[str] = PERMISSIONS,
    tenant_id: str = TENANT,
) -> Wave04Harness:
    """Create a fully synthetic harness with canonical pharmacy decisions."""
    import app.pharmacy.services as pharmacy_services

    session = InMemorySession()
    repository = InMemoryLifecycleRepository()
    authorization = CanonicalAuthorizationPort(permissions=permissions, tenant_id=tenant_id)
    audit = RecordingAuditPort()
    canonical_audit = CanonicalAuditSink()
    monkeypatch.setattr(pharmacy_services, "log_action", canonical_audit.record)
    active_policy = policy if policy is not None else build_policy()
    pharmacy = PharmacyService(session, user_id=None, lab_id=FACILITY_ID)
    lifecycle = Wave04LifecycleService(
        db=session,
        pharmacy=pharmacy,
        repository=repository,
        authorization=authorization,
        audit=audit,
        policy=active_policy,
    )
    harness = Wave04Harness(
        session=session,
        repository=repository,
        authorization=authorization,
        audit=audit,
        canonical_audit=canonical_audit,
        policy=active_policy,
        lifecycle=lifecycle,
        pharmacy=pharmacy,
    )
    seed_catalog_stock(harness)
    return harness


def seed_catalog_stock(harness: Wave04Harness) -> None:
    """Seed synthetic catalog, batch and stock rows through canonical service."""
    harness.pharmacy.create_drug(
        {
            "id": DRUG_ID,
            "code": "SYN-DRUG-0001",
            "name": "Synthetic Wave 04 medicine",
            "is_active": True,
        }
    )
    batch = harness.pharmacy.create_batch(
        DRUG_ID,
        {
            "id": BATCH_ID,
            "batch_number": "SYN-LOT-0001",
            "expiry_date": date(2099, 12, 31),
            "quantity_initial": 100,
            "quantity_remaining": 100,
            "storage_condition": StorageCondition.ROOM_TEMPERATURE,
        },
    )
    assert batch is not None
    batch.version = 1
    batch.is_deleted = False
    batch.is_quarantined = False
    stocks = [
        item
        for item in harness.session.of_type(StockLevel)
        if item.batch_id == BATCH_ID and item.drug_catalog_id == DRUG_ID
    ]
    assert len(stocks) == 1
    stocks[0].version = 1
    stocks[0].is_deleted = False
    harness.session.flush()
    harness.session.commit()
    harness.canonical_audit.actions.clear()


def seed_prescription(harness: Wave04Harness, aggregate_id: str = "SYN-W04-RX-0001") -> str:
    """Create a canonical prescription row linked to a synthetic lifecycle."""
    number = f"SYN-W04-PRES-{aggregate_id[-4:]}"
    rx = harness.pharmacy.create_prescription(
        {
            "id": f"SYN-W04-ENTITY-{aggregate_id[-4:]}",
            "patient_id": PATIENT,
            "prescription_number": number,
            "status": "active",
        }
    )
    harness.repository.put(
        replace(
            harness.repository.get(tenant_id=TENANT, aggregate_id=aggregate_id),
            state=LifecycleState.PRESCRIPTION_VERIFIED,
            version=6,
            patient_ref=PATIENT,
            prescription_id=rx.id,
            prescription_number=number,
        )
    )
    harness.session.commit()
    harness.repository.commit()
    return rx.id


def seed_dispensed_state(
    harness: Wave04Harness,
    aggregate_id: str = "SYN-W04-RX-0001",
    tenant_id: str = TENANT,
) -> None:
    """Advance lifecycle metadata to dispensed without fabricating a domain event.

    Used only by authorization and schema tests that need a legal prior state.
    """
    current = harness.repository.get(tenant_id=tenant_id, aggregate_id=aggregate_id)
    harness.repository.put(
        replace(
            current,
            state=LifecycleState.DISPENSED,
            version=current.version + 1,
            patient_ref=current.patient_ref or PATIENT,
            prescription_id=current.prescription_id or "SYN-W04-ENTITY-0001",
        )
    )
    harness.session.commit()
    harness.repository.commit()


def assert_no_outbox(harness: Wave04Harness) -> None:
    assert harness.events() == []


def assert_synthetic_reference(value: str, prefix: str = "SYN-") -> None:
    assert isinstance(value, str)
    assert value.startswith(prefix)


def movement_types(harness: Wave04Harness) -> tuple[str, ...]:
    from app.pharmacy.models import StockMovement

    return tuple(
        getattr(item.movement_type, "value", item.movement_type)
        for item in harness.session.of_type(StockMovement)
    )


def assert_stock_movement_recorded(harness: Wave04Harness) -> None:
    assert StockMovementType.ADJUSTED.value in movement_types(harness)
