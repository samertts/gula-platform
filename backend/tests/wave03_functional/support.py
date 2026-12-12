"""Thin test-local infrastructure fakes shared by the Wave 03 slices.

Everything here is process-local and synthetic. The fakes replace database,
broker and audit-storage boundaries only; domain decisions always come from
canonical application modules under ``app``. No network, database, secret or
real patient data is used.

Persistence fakes implement deterministic in-memory ordering, explicit lock
tracking, and commit/rollback snapshots. These are not database transaction or
row-lock semantics.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.health_core.authorization.engine import AuthorizationEngine
from app.health_core.authorization.models import Decision, ResourceContext
from app.identity.models.assignment import Assignment
from app.identity.models.policy import IdentityPolicy
from app.identity.services.authorization_service import AuthorizationService
from app.kernel.event_bus.bus import EventBus
from app.kernel.event_bus.events import Event
from sqlalchemy.sql.elements import (
    AsBoolean,
    BinaryExpression,
    BindParameter,
    Case,
    Grouping,
    UnaryExpression,
)

Predicate = Callable[[Any], bool] | Any

_TENANT = "SYN-WAVE03-0001"
_FOREIGN_TENANT = "SYN-WAVE03-9999"
_PATIENT = "SYN-PAT-000000000001"
_PRINCIPAL = "SYN-PRC-000000000001"
_FOREIGN_PRINCIPAL = "SYN-PRC-000000009999"
_ORG = "SYN-ORG-000000000001"
_FACILITY = "SYN-FAC-000000000001"

_AUTH_ORGANIZATION_ID = "41"
_AUTH_FACILITY_ID = 31
_FOREIGN_AUTH_ORGANIZATION_ID = "42"
_FOREIGN_AUTH_FACILITY_ID = 32
_AUTH_ROLE = "SYN-W03-AUTH-ROLE"
_DEFAULT_EVENT_NAME = "wave03.slice.completed"
_CITIZEN_EVENT_NAMES = ("national.citizen.created", "national.health_number.assigned")
_INTEROP_AUDIT_EVENT_NAME = "interop.audit.emitted"
WAVE03_EVENT_NAMES = (
    _DEFAULT_EVENT_NAME,
    *_CITIZEN_EVENT_NAMES,
    _INTEROP_AUDIT_EVENT_NAME,
)


# C4: explicit test-local registry fixture. These keys are synthetic Wave 03
# capability names, not a second authorization authority. Production decisions
# always come from the canonical NIAM registry via AuthorizationDecisionService.
_WAVE03_PHI_PERMISSION_FIXTURE = {
    ("patient_record", "create"): "patient_record.create",
    ("patient_record", "read"): "patient_record.read",
    ("patient_record", "update"): "patient_record.update",
    ("prescription", "create"): "prescription.create",
    ("prescription", "update"): "prescription.update",
    ("medication", "update"): "medication.update",
}


def _phi(resource_type: str, action: str) -> str:
    permission = _WAVE03_PHI_PERMISSION_FIXTURE.get((resource_type, action))
    if permission is None:
        raise ValueError(f"unmapped PHI permission: {resource_type}.{action}")
    return permission


PATIENT_CREATE = _phi("patient_record", "create")
PATIENT_READ = _phi("patient_record", "read")
PATIENT_UPDATE = _phi("patient_record", "update")
PRESCRIPTION_CREATE = _phi("prescription", "create")
PRESCRIPTION_UPDATE = _phi("prescription", "update")
MEDICATION_UPDATE = _phi("medication", "update")

PHARMACY_OPERATIONS = (
    "pharmacy.rx.create",
    "pharmacy.rx.renew",
    "pharmacy.rx.cancel",
    "pharmacy.dispense.prepare",
    "pharmacy.dispense.verify",
    "pharmacy.dispense.complete",
    "pharmacy.dispense.partial",
    "pharmacy.dispense.cancel",
    "pharmacy.dispense.record",
    "pharmacy.recall.initiate",
)
PH_SURVEILLANCE_ANALYZE = "public_health.surveillance.analyze"
PH_ALERT_RAISE = "public_health.alert.raise"
PH_ALERT_UPDATE = "public_health.alert.update"
PH_REPORT_PUBLISH = "public_health.report.publish"
PH_OUTBREAK_DECLARE = "public_health.outbreak.declare"
PUBLIC_HEALTH_OPERATIONS = (
    PH_SURVEILLANCE_ANALYZE,
    PH_ALERT_RAISE,
    PH_ALERT_UPDATE,
    PH_REPORT_PUBLISH,
    PH_OUTBREAK_DECLARE,
)
INTEROP_FHIR_READ = "synthetic.fhir.read"
INTEROP_OBSERVATION_RECEIVE = "synthetic.observation.receive"
INTEROP_OPERATIONS = (INTEROP_FHIR_READ, INTEROP_OBSERVATION_RECEIVE)
CITIZEN_CONSENT_MANAGE = "citizen.consent.manage"
CITIZEN_OFFLINE_SYNC = "citizen.offline.sync"

WAVE03_PERMISSIONS = tuple(
    sorted(
        {
            PATIENT_CREATE,
            PATIENT_READ,
            PATIENT_UPDATE,
            PRESCRIPTION_CREATE,
            PRESCRIPTION_UPDATE,
            MEDICATION_UPDATE,
            *PHARMACY_OPERATIONS,
            *PUBLIC_HEALTH_OPERATIONS,
            *INTEROP_OPERATIONS,
            CITIZEN_CONSENT_MANAGE,
            CITIZEN_OFFLINE_SYNC,
        }
    )
)


def _literal(node: Any) -> Any:
    """Resolve a SQLAlchemy literal or bind parameter to a plain Python value."""
    if isinstance(node, BindParameter):
        return node.value
    text = str(node)
    if text == "true":
        return True
    if text == "false":
        return False
    if text == "NULL":
        return None
    return getattr(node, "value", node)


def _column_key(node: Any) -> str:
    """Return the model attribute name carried by a SQLAlchemy column expression."""
    key = getattr(node, "key", None)
    if isinstance(key, str) and key:
        return key
    name = getattr(node, "name", None)
    if isinstance(name, str) and name:
        return name
    raise TypeError(f"unsupported column expression: {node!r}")


def _predicate_matches(row: Any, predicate: Predicate) -> bool:
    """Evaluate the small SQLAlchemy expression subset used by these slices."""
    if callable(predicate) and not isinstance(predicate, type):
        return bool(predicate(row))

    if isinstance(predicate, Grouping):
        return _predicate_matches(row, predicate.element)

    if isinstance(predicate, AsBoolean):
        value = getattr(row, _column_key(predicate.element))
        operator_name = getattr(predicate.operator, "__name__", "")
        if operator_name == "is_false":
            return value is False
        if operator_name == "is_true":
            return value is True
        if operator_name == "not_":
            return not bool(value)
        raise TypeError(f"unsupported unary operator: {operator_name}")

    if isinstance(predicate, BinaryExpression):
        actual = getattr(row, _column_key(predicate.left))
        expected = _literal(predicate.right)
        operator_name = getattr(predicate.operator, "__name__", "")
        if operator_name == "eq":
            return bool(actual == expected)
        if operator_name == "ne":
            return bool(actual != expected)
        if operator_name == "is_":
            return bool(actual is expected)
        if operator_name == "is_not":
            return bool(actual is not expected)
        if operator_name == "ge":
            return bool(actual >= expected)
        if operator_name == "gt":
            return bool(actual > expected)
        if operator_name == "le":
            return bool(actual <= expected)
        if operator_name == "lt":
            return bool(actual < expected)
        if operator_name == "in_op":
            return bool(actual in expected)
        if operator_name == "not_in_op":
            return bool(actual not in expected)
        raise TypeError(f"unsupported binary operator: {operator_name}")

    raise TypeError(f"unsupported predicate: {predicate!r}")


def _case_value(row: Any, expression: Case) -> Any:
    for when, then in expression.whens:
        if _predicate_matches(row, when):
            return _literal(then)
    return _literal(expression.else_)


def _sort_spec(
    expression: Any,
) -> tuple[Callable[[Any], Any], bool]:
    if isinstance(expression, Case):
        return lambda row: _case_value(row, expression), False
    if isinstance(expression, UnaryExpression):
        key = _column_key(expression.element)
        modifier = getattr(expression.modifier, "__name__", "")
        return lambda row: getattr(row, key), modifier == "desc_op"
    key = _column_key(expression)
    return lambda row: getattr(row, key), False


class FakeQuery:
    """Deterministic in-memory replacement for the query subset used by services."""

    def __init__(self, rows: Iterable[Any], session: InMemorySession | None = None) -> None:
        self._rows = list(rows)
        self._session = session
        self._offset = 0
        self._limit: int | None = None

    def _clone(self, rows: Iterable[Any]) -> FakeQuery:
        query = FakeQuery(rows, session=self._session)
        query._offset = self._offset
        query._limit = self._limit
        return query

    def filter(self, *predicates: Predicate) -> FakeQuery:
        rows = self._rows
        for predicate in predicates:
            rows = [row for row in rows if _predicate_matches(row, predicate)]
        return self._clone(rows)

    def filter_by(self, **kwargs: Any) -> FakeQuery:
        return self._clone(
            row
            for row in self._rows
            if all(getattr(row, key) == value for key, value in kwargs.items())
        )

    def with_for_update(self, *_: Any, **__: Any) -> FakeQuery:
        """Record explicit lock requests; no cross-session locking is simulated."""
        if self._session is not None:
            for row in self._rows:
                self._session.lock(row)
        return self

    def order_by(self, *expressions: Any) -> FakeQuery:
        rows = list(self._rows)
        for expression in reversed(expressions):
            key, descending = _sort_spec(expression)
            rows.sort(
                key=lambda row, key=key: (key(row) is None, key(row)),
                reverse=descending,
            )
        return self._clone(rows)

    def offset(self, amount: int) -> FakeQuery:
        query = self._clone(self._rows)
        query._offset = amount
        return query

    def limit(self, amount: int) -> FakeQuery:
        query = self._clone(self._rows)
        query._limit = amount
        return query

    def _windowed(self) -> list[Any]:
        end = None if self._limit is None else self._offset + self._limit
        return self._rows[self._offset : end]

    def all(self) -> list[Any]:
        return list(self._windowed())

    def first(self) -> Any | None:
        rows = self._windowed()
        return rows[0] if rows else None

    def count(self) -> int:
        return len(self._rows)

    def update(self, values: dict[str, Any]) -> int:
        changed = 0
        for row in self._rows:
            for key, value in values.items():
                setattr(row, key, value)
            changed += 1
        return changed


class _EmptyResult:
    """No-op result for SQL statements that only model transaction boundaries."""

    def scalar_one_or_none(self) -> None:
        return None

    def scalars(self) -> _EmptyResult:
        return self

    def all(self) -> list[Any]:
        return []


class InMemorySession:
    """Append-only object store with explicit in-memory transaction bookkeeping."""

    def __init__(self) -> None:
        self.objects: list[Any] = []
        self.flush_count = 0
        self.commit_count = 0
        self.rollback_count = 0
        self._locked_ids: set[int] = set()
        self._committed_objects: tuple[Any, ...] = ()

    def add(self, instance: Any) -> None:
        if not any(existing is instance for existing in self.objects):
            self.objects.append(instance)

    def flush(self) -> None:
        self.flush_count += 1

    def commit(self) -> None:
        self.commit_count += 1
        self._committed_objects = tuple(self.objects)
        self._locked_ids.clear()

    def rollback(self) -> None:
        self.rollback_count += 1
        self.objects[:] = list(self._committed_objects)
        self._locked_ids.clear()

    def refresh(self, instance: Any) -> None:
        return None

    def expire(self, instance: Any, attributes: list[str] | None = None) -> None:
        return None

    def get_bind(self) -> None:
        return None

    def execute(self, *_: Any, **__: Any) -> _EmptyResult:
        return _EmptyResult()

    def query(self, model: type) -> FakeQuery:
        return FakeQuery(
            (instance for instance in self.objects if isinstance(instance, model)), session=self
        )

    def lock(self, instance: Any) -> None:
        self._locked_ids.add(id(instance))

    @property
    def locked_ids(self) -> frozenset[int]:
        return frozenset(self._locked_ids)


@dataclass
class CapturedAuditCall:
    action: str
    resource_type: str
    resource_id: str | None
    details: str | None


@dataclass
class RecordingAuditSink:
    """Test-local stand-in for the database-backed audit writer."""

    calls: list[CapturedAuditCall] = field(default_factory=list)

    def record(
        self,
        *,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        details: str | None = None,
    ) -> None:
        self.calls.append(CapturedAuditCall(action, resource_type, resource_id, details))

    def actions(self) -> tuple[str, ...]:
        return tuple(call.action for call in self.calls)


@dataclass
class FailingSyncService:
    """In-memory platform sync seam with one deterministic injected failure."""

    pushed: list[Any] = field(default_factory=list)
    fail_on_entity: str = "SYN-ACTION-FAIL"

    def push_changes(self, changes: list[Any]) -> int:
        for change in changes:
            if change.entity_id == self.fail_on_entity:
                raise RuntimeError("synthetic sync rejection")
            self.pushed.append(change)
        return len(changes)

    def pull_changes(self, since: str | None = None) -> list[Any]:
        return list(self.pushed)

    def resolve_conflicts(self, local: Any, remote: Any) -> Any:
        return local if local.version >= remote.version else remote

    def get_sync_status(self) -> dict[str, Any]:
        return {"pending_changes": len(self.pushed), "last_sync_at": None}


def new_event_bus(
    tenant_id: str = _TENANT,
    event_names: Iterable[str] = WAVE03_EVENT_NAMES,
) -> tuple[EventBus, list[Event]]:
    """Create a canonical EventBus with deterministic in-memory subscribers."""
    del tenant_id  # kept in the signature for call-site readability
    bus = EventBus(None)  # type: ignore[arg-type]
    received: list[Event] = []
    for event_name in event_names:
        bus.subscribe(event_name, received.append)
    return bus, received


def publish_domain_event(
    bus: EventBus,
    *,
    source_event: Any,
    event_name: str,
    tenant_id: str,
    resource_id: str,
) -> Event:
    """Bridge an actual domain event record into the canonical kernel bus."""
    timestamp_text = str(source_event.occurred_at)
    occurred_at = datetime.fromisoformat(timestamp_text).timestamp()
    event = Event(
        name=event_name,
        data={
            "tenant_id": tenant_id,
            "resource_id": resource_id,
            "domain_event_id": source_event.event_id,
            "domain_event_type": source_event.event_type,
        },
        version=1,
        id=f"SYN-KERNEL-{source_event.event_id}",
        timestamp=occurred_at,
        source="tests.wave03_functional.domain_bridge",
        correlation_id=source_event.event_id,
        tenant_id=tenant_id,
    )
    bus.publish(event)
    return event


def publish_interop_audit_event(
    bus: EventBus,
    *,
    source_event: Any,
    tenant_id: str,
) -> Event:
    """Bridge one canonical interop audit record into the kernel bus.

    The envelope is generated by the test bridge, but every payload value comes
    from the ``InteropAuditEvent`` emitted by the adapter workflow. No clinical
    body is included; only opaque hashes and scope metadata are carried.
    """
    event = Event(
        name=_INTEROP_AUDIT_EVENT_NAME,
        data={
            "tenant_id": tenant_id,
            "subject": source_event.subject,
            "domain_id": source_event.domain_id,
            "operation": source_event.operation,
            "disposition": str(
                getattr(source_event.disposition, "value", source_event.disposition)
            ),
            "request_id": source_event.request_id,
            "inputs_hash": source_event.inputs_hash,
            "outputs_hash": source_event.outputs_hash,
            "error_class": source_event.error_class,
        },
        version=1,
        id=f"SYN-INTEROP-{source_event.request_id}-{int(source_event.occurred_at * 1_000_000)}",
        timestamp=float(source_event.occurred_at),
        source="tests.wave03_functional.interop_audit_bridge",
        correlation_id=source_event.request_id,
        tenant_id=tenant_id,
    )
    bus.publish(event)
    return event


class SharedEventBridge:
    """Bridge canonical shared-bus emissions into the captured kernel bus."""

    def __init__(self, bus: EventBus, *, tenant_id: str, id_prefix: str) -> None:
        self._bus = bus
        self._tenant_id = tenant_id
        self._id_prefix = id_prefix
        self._counter = 0

    def emit(self, event_name: str, payload: dict[str, Any] | None = None) -> int:
        self._counter += 1
        data = dict(payload or {})
        data.setdefault("tenant_id", self._tenant_id)
        tenant_id = str(data["tenant_id"])
        event = Event(
            name=event_name,
            data=data,
            version=1,
            id=f"{self._id_prefix}-{self._counter:04d}",
            timestamp=1_767_000_010.0 + self._counter,
            source="tests.wave03_functional.shared_event_bridge",
            correlation_id=str(data.get("citizen_id", "")),
            tenant_id=tenant_id,
        )
        self._bus.publish(event)
        return 1


def assert_tenant_scoped_events(events: Iterable[Event], tenant_id: str) -> None:
    """Assert that every delivered synthetic event belongs to one tenant."""
    materialized = list(events)
    assert materialized
    assert {event.tenant_id for event in materialized} == {tenant_id}
    assert {event.data["tenant_id"] for event in materialized} == {tenant_id}


def assert_no_events(bus: EventBus, received: Iterable[Event]) -> None:
    """Assert that a canonical workflow emitted no kernel-bus events."""
    assert list(received) == []
    assert bus.store.count() == 0


def assert_authorization_audited(engine: AuthorizationEngine, *, allow: bool, deny: bool) -> None:
    """Assert that the append-only Health Core authorization audit chain is valid."""
    records = engine.audit.records()
    assert engine.audit.verify().is_valid is True
    decisions = {record.decision for record in records}
    if allow:
        assert Decision.ALLOW.value in decisions
    if deny:
        assert Decision.DENY.value in decisions


def assert_allowed(decision: Any) -> None:
    """Assert an explicit ALLOW decision from the Health Core engine."""
    assert decision.allowed is True


def assert_denied(decision: Any) -> None:
    """Assert an explicit DENY decision from the Health Core engine."""
    assert decision.allowed is False


def resource(
    *,
    tenant_id: str,
    resource_id: str,
    action: Any,
    patient_ref: str | None = None,
) -> ResourceContext:
    """Build a tenant-scoped synthetic ResourceContext for Health Core slices."""
    return ResourceContext(
        tenant_id=tenant_id,
        resource_id=resource_id,
        action=action,
        patient_ref=patient_ref,
    )


class FakeAssignmentRepository:
    """Test-local repository adapter for canonical clinical assignments."""

    def __init__(self, assignments: Iterable[Any]) -> None:
        self._assignments = list(assignments)

    async def find_by_person_id(self, person_id: str) -> list[Any]:
        return [item for item in self._assignments if item.person_id == person_id]


class FakePolicyRepository:
    """Test-local repository adapter for enabled canonical policies."""

    def __init__(self, policies: Iterable[Any]) -> None:
        self._policies = list(policies)

    async def find_enabled_for_action(self, action: str) -> list[Any]:
        return [policy for policy in self._policies if action in (policy.actions or [])]


@dataclass(frozen=True)
class CanonicalAuthAuditEntry:
    sequence: int
    person_id: str
    permission: str
    tenant_id: str
    resource_id: str
    allowed: bool
    previous_hash: str
    entry_hash: str


class RecordingCanonicalAuthAudit:
    """Hash-chained test-local sink for canonical authorization decisions."""

    def __init__(self) -> None:
        self.entries: list[CanonicalAuthAuditEntry] = []
        self._previous_hash = "0" * 64

    @staticmethod
    def _digest(previous_hash: str, values: dict[str, Any]) -> str:
        material = f"{previous_hash}:{json.dumps(values, sort_keys=True, default=str)}"
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    def record(
        self,
        *,
        person_id: str,
        permission: str,
        tenant_id: str,
        resource_id: str,
        allowed: bool,
    ) -> None:
        values = {
            "sequence": len(self.entries) + 1,
            "person_id": person_id,
            "permission": permission,
            "tenant_id": tenant_id,
            "resource_id": resource_id,
            "allowed": allowed,
        }
        entry_hash = self._digest(self._previous_hash, values)
        self.entries.append(
            CanonicalAuthAuditEntry(
                previous_hash=self._previous_hash, entry_hash=entry_hash, **values
            )
        )
        self._previous_hash = entry_hash

    def verify(self) -> bool:
        previous_hash = "0" * 64
        for expected_sequence, entry in enumerate(self.entries, start=1):
            values = {
                "sequence": entry.sequence,
                "person_id": entry.person_id,
                "permission": entry.permission,
                "tenant_id": entry.tenant_id,
                "resource_id": entry.resource_id,
                "allowed": entry.allowed,
            }
            if entry.sequence != expected_sequence or entry.previous_hash != previous_hash:
                return False
            if entry.entry_hash != self._digest(previous_hash, values):
                return False
            previous_hash = entry.entry_hash
        return True

    def outcomes(self) -> frozenset[bool]:
        return frozenset(entry.allowed for entry in self.entries)


class CanonicalAuthorizationDenied(PermissionError):
    """Raised by the test-local boundary before a protected operation runs."""


class CanonicalAuthorizationGuard:
    """Enforce canonical AuthorizationService decisions at the slice boundary."""

    def __init__(
        self,
        *,
        service: AuthorizationService,
        audit: RecordingCanonicalAuthAudit,
        person_id: str,
        tenant_id: str,
        organization_id: str,
        facility_resource_id: int,
    ) -> None:
        self.service = service
        self.audit = audit
        self.person_id = person_id
        self.tenant_id = tenant_id
        self.organization_id = organization_id
        self.facility_resource_id = facility_resource_id

    async def authorize(
        self,
        *,
        permission: str,
        resource_id: str,
        person_id: str | None = None,
        tenant_id: str | None = None,
    ) -> None:
        actor = self.person_id if person_id is None else person_id
        scope = self.tenant_id if tenant_id is None else tenant_id
        allowed = scope == self.tenant_id and await self.service.has_permission(
            actor,
            permission,
            self.organization_id,
            self.facility_resource_id,
        )
        self.audit.record(
            person_id=actor,
            permission=permission,
            tenant_id=scope,
            resource_id=resource_id,
            allowed=allowed,
        )
        if not allowed:
            raise CanonicalAuthorizationDenied(f"denied {permission} on {resource_id}")


def build_canonical_authorization_guard() -> CanonicalAuthorizationGuard:
    """Build the canonical service with synthetic repository adapters."""
    resources = sorted({permission.rsplit(".", 1)[0] for permission in WAVE03_PERMISSIONS})
    assignment = Assignment(
        id="SYN-ASN-W03-0001",
        uuid="SYN-ASN-UUID-W03-0001",
        person_id=principal_id(),
        role_id=_AUTH_ROLE,
        status="active",
        is_active=True,
        clinical_organization_resource_id=int(_AUTH_ORGANIZATION_ID),
        clinical_facility_resource_id=_AUTH_FACILITY_ID,
    )
    foreign_assignment = Assignment(
        id="SYN-ASN-W03-9999",
        uuid="SYN-ASN-UUID-W03-9999",
        person_id=foreign_principal_id(),
        role_id=_AUTH_ROLE,
        status="active",
        is_active=True,
        clinical_organization_resource_id=int(_FOREIGN_AUTH_ORGANIZATION_ID),
        clinical_facility_resource_id=_FOREIGN_AUTH_FACILITY_ID,
    )
    policy = IdentityPolicy(
        id="SYN-POL-W03-0001",
        uuid="SYN-POL-UUID-W03-0001",
        policy_id="SYN-POLICY-W03-0001",
        name="Synthetic Wave 03 canonical authorization policy",
        effect="allow",
        actions=list(WAVE03_PERMISSIONS),
        resources=resources,
        subjects={"role_ids": [_AUTH_ROLE]},
        conditions={
            "clinical_organization_resource_ids": [_AUTH_ORGANIZATION_ID],
            "clinical_facility_resource_ids": [_AUTH_FACILITY_ID],
        },
        created_by="SYN-WAVE03-AUTHOR",
        is_enabled=True,
        is_active=True,
    )
    service = AuthorizationService(None)  # type: ignore[arg-type]
    service.assignment_repo = FakeAssignmentRepository([assignment, foreign_assignment])  # type: ignore[assignment]
    service.policy_repo = FakePolicyRepository([policy])  # type: ignore[assignment]
    audit = RecordingCanonicalAuthAudit()
    return CanonicalAuthorizationGuard(
        service=service,
        audit=audit,
        person_id=principal_id(),
        tenant_id=_TENANT,
        organization_id=_AUTH_ORGANIZATION_ID,
        facility_resource_id=_AUTH_FACILITY_ID,
    )


def assert_canonical_auth_audited(
    audit: RecordingCanonicalAuthAudit,
    *,
    allow: bool,
    deny: bool,
) -> None:
    """Assert a valid canonical-authorization decision chain."""
    assert audit.verify() is True
    outcomes = audit.outcomes()
    if allow:
        assert True in outcomes
    if deny:
        assert False in outcomes


def timestamp(value: str = "2026-11-29T12:00:00+00:00") -> datetime:
    """Return a fixed timezone-aware test timestamp."""
    return datetime.fromisoformat(value)


def tenant() -> str:
    return _TENANT


def foreign_tenant() -> str:
    return _FOREIGN_TENANT


def patient_ref() -> str:
    return _PATIENT


def principal_id() -> str:
    return _PRINCIPAL


def foreign_principal_id() -> str:
    return _FOREIGN_PRINCIPAL


def organization_id() -> str:
    return _ORG


def facility_id() -> str:
    return _FACILITY
