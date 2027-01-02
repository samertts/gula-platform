"""Shared synthetic fixtures for Workstream F.

All identifiers are opaque ``SYN-W04F-*`` tokens. No national identifier,
government credential, patient record, network endpoint or production setting is
present. Canonical behaviour is exercised by calling canonical modules; the
fixtures only provide in-memory inputs and labelled boundaries.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any

from app._compat import UTC
from app.health_core.common import new_event, new_synthetic_id
from app.identity.models.account import Account, AccountStatus
from app.identity.models.authorization import (
    CatalogStatus,
    DataClassification,
    Permission,
    PermissionAlias,
    PermissionSensitivity,
)
from app.identity.models.membership import Membership, MembershipStatus
from app.identity.models.policy import IdentityPolicy
from app.identity.models.session import UserSession
from app.identity.services.authorization_decision import (
    AuthorizationActor,
    AuthorizationRequest,
)

from .adapters.audit_trace_probe import AuditTraceProbe
from .adapters.canonical_db_adapter import (
    LAB_FOREIGN,
    LAB_PRIMARY,
    TENANT_FOREIGN,
    TENANT_PRIMARY,
    SyntheticSession,
    SyntheticStore,
    new_tenant_store,
)
from .adapters.domain_event_capture import (
    CITIZEN_CREATED,
    CITIZEN_UPDATED,
    HEALTH_NUMBER_ASSIGNED,
    KernelBusProbe,
    SharedEventCapture,
)

SYNTHETIC_PREFIX = "SYN-W04F"
ACCOUNT_ID = f"{SYNTHETIC_PREFIX}-ACCOUNT-0001"
SESSION_ID = f"{SYNTHETIC_PREFIX}-SESSION-0001"
MEMBERSHIP_ID = f"{SYNTHETIC_PREFIX}-MEMBERSHIP-0001"
ORG_ID = f"{SYNTHETIC_PREFIX}-ORG-0001"
FOREIGN_ORG_ID = f"{SYNTHETIC_PREFIX}-ORG-9999"
FACILITY_ID = f"{SYNTHETIC_PREFIX}-FACILITY-0001"
PRACTITIONER_ID = f"{SYNTHETIC_PREFIX}-PRACTITIONER-0001"
CORRELATION_ID = f"{SYNTHETIC_PREFIX}-CORR-0001"


def synthetic_nid_hash(seed: str) -> str:
    """Deterministic HMAC-shaped opaque hash; never a national identifier."""
    import hashlib

    return "SYN-NID-" + hashlib.sha256(f"wave04-f:{seed}".encode()).hexdigest()[:32]


class Result:
    def __init__(self, values: list[Any] | None = None, scalar: Any = None) -> None:
        self._values = values or []
        self._scalar = scalar

    def scalars(self) -> Result:
        return self

    def all(self) -> list[Any]:
        return list(self._values)

    def scalar_one_or_none(self) -> Any:
        return self._scalar


def _criteria(statement: Any) -> dict[str, Any]:
    """Extract ``Column == literal`` pairs from a compiled Select for the stub."""
    pairs: dict[str, Any] = {}
    for criterion in getattr(statement, "_where_criteria", ()):
        left = getattr(criterion, "left", None)
        right = getattr(criterion, "right", None)
        if (
            left is not None
            and right is not None
            and hasattr(left, "name")
            and hasattr(right, "value")
        ):
            pairs[left.name] = right.value
    return pairs


def _permission_row(key: str, *, classification: str = DataClassification.phi.value) -> Permission:
    resource, _, action = key.rpartition(".")
    return Permission(
        id=f"SYN-W04F-PERM-{key}",
        permission_key=key,
        resource=resource,
        action=action,
        status=CatalogStatus.active.value,
        data_classification=classification,
        sensitivity=PermissionSensitivity.high.value,
        version=1,
    )


class AuthorizationSessionStub:
    """Async store stub for the canonical decision service (no real DB).

    ``catalog`` models real ``niam_permissions`` rows (resource, action,
    status, classification, version). It is never a constant truthy existence
    answer: the decision service binds to the row it finds here.
    """

    semantics = "IN_MEMORY_SIMULATION"

    def __init__(
        self,
        *,
        membership: Membership | None = None,
        permissions: list[str] | None = None,
        policies: list[IdentityPolicy] | None = None,
        permission_exists: bool = True,
        catalog: list[Permission] | None = None,
        aliases: list[PermissionAlias] | None = None,
        fail: bool = False,
    ) -> None:
        self.membership = membership
        self.permissions = list(permissions or [])
        self.policies = list(policies or [])
        self.permission_exists = permission_exists
        self.fail = fail
        if catalog is not None:
            self.catalog = list(catalog)
        else:
            self.catalog = [_permission_row(key) for key in self.permissions]
        self.aliases = list(aliases or [])
        self.audit_entries: list[Any] = []
        self.flush_count = 0
        self.commit_count = 0
        self.execute_count = 0

    async def execute(self, statement: Any) -> Result:
        self.execute_count += 1
        if self.fail:
            raise RuntimeError("SYN-W04F simulated authorization store failure")
        sql = str(statement)
        criteria = _criteria(statement)
        if (
            "niam_role_assignments" in sql
            and "niam_memberships" in sql
            and "niam_permissions" in sql
        ):
            return Result([(key, None, None) for key in self.permissions])
        if "niam_memberships" in sql:
            return Result([self.membership] if self.membership else [])
        if "niam_role_assignments" in sql:
            return Result(list(self.permissions))
        if "niam_policies" in sql:
            return Result(list(self.policies))
        if "niam_permissions" in sql:
            rows = list(self.catalog)
            for name, value in criteria.items():
                if name == "id":
                    rows = [row for row in rows if row.id == value]
                elif name == "permission_key":
                    rows = [row for row in rows if row.permission_key == value]
                elif name == "resource":
                    rows = [row for row in rows if row.resource == value]
                elif name == "action":
                    rows = [row for row in rows if row.action == value]
                elif name == "status":
                    rows = [row for row in rows if row.status == value]
            return Result(rows)
        if "niam_permission_aliases" in sql:
            rows = list(self.aliases)
            for name, value in criteria.items():
                if name == "namespace":
                    rows = [row for row in rows if row.namespace == value]
                elif name == "incoming_resource_type":
                    rows = [row for row in rows if row.incoming_resource_type == value]
                elif name == "incoming_action":
                    rows = [row for row in rows if row.incoming_action == value]
                elif name == "status":
                    rows = [row for row in rows if row.status == value]
            return Result(rows)
        if "niam_audit_entries" in sql:
            if "entry_hash" in sql and "ORDER BY" in sql.upper():
                latest = self.audit_entries[-1] if self.audit_entries else None
                return Result(
                    values=[latest] if latest is not None else [],
                    scalar=getattr(latest, "entry_hash", None),
                )
            return Result(list(self.audit_entries))
        return Result()

    async def scalar(self, statement: Any) -> Any:
        if self.fail:
            raise RuntimeError("SYN-W04F simulated catalog failure")
        return "SYN-W04F-PERMISSION" if self.permission_exists else None

    def add(self, entry: Any) -> None:
        self.audit_entries.append(entry)

    async def flush(self) -> None:
        self.flush_count += 1

    async def commit(self) -> None:
        self.commit_count += 1


def actor(*, active: bool = True, mfa: bool = False) -> AuthorizationActor:
    return AuthorizationActor(
        account=Account(
            id=ACCOUNT_ID,
            identity_id=f"{SYNTHETIC_PREFIX}-IDENTITY-0001",
            status=AccountStatus.active.value if active else AccountStatus.suspended.value,
            is_active=active,
            is_locked=False,
        ),
        session=UserSession(
            id=SESSION_ID,
            account_id=ACCOUNT_ID,
            is_active=active,
            mfa_used=mfa,
            started_at=datetime.now(UTC) - timedelta(minutes=5),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        ),
    )


def membership(organization_id: str = ORG_ID) -> Membership:
    return Membership(
        id=MEMBERSHIP_ID,
        account_id=ACCOUNT_ID,
        organization_id=organization_id,
        facility_id=FACILITY_ID,
        department_id=None,
        unit_id=None,
        workspace_id=None,
        status=MembershipStatus.active.value,
        is_active=True,
        expires_at=None,
    )


def authorization_request(
    *,
    action: str = "read",
    resource_type: str = "lab_result",
    resource_id: str = f"{SYNTHETIC_PREFIX}-RESULT-0001",
    organization_id: str = ORG_ID,
    facility_id: str | None = FACILITY_ID,
    permission_key: str = "lab_result.read",
    **overrides: Any,
) -> AuthorizationRequest:
    values: dict[str, Any] = {
        "subject_account_id": ACCOUNT_ID,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "permission_key": permission_key,
        "organization_id": organization_id,
        "facility_id": facility_id,
        "resource_context": {
            "exists": True,
            "organization_id": organization_id,
            "facility_id": facility_id,
        },
    }
    values.update(overrides)
    return AuthorizationRequest(**values)


@dataclass
class EventHarness:
    capture: SharedEventCapture
    kernel: KernelBusProbe

    def close(self) -> None:
        self.capture.close()


@dataclass
class Wave04Fixtures:
    store: SyntheticStore
    session: SyntheticSession
    audit: AuditTraceProbe
    events: EventHarness | None = None
    records: dict[str, Any] = field(default_factory=dict)

    def add(self, name: str, value: Any) -> Any:
        self.records[name] = value
        self.session.add(value)
        return value

    def fake_module(self, module_name: str, **replacements: Any) -> Any:
        """Import a canonical module and replace only its audit seam locally."""
        module = importlib.import_module(module_name)
        for name, replacement in replacements.items():
            if not hasattr(module, name):
                raise AttributeError(f"{module_name} has no seam {name}")
            setattr(module, name, replacement)
        return module


def new_fixtures(*, tenant_id: str = TENANT_PRIMARY, lab_id: int = LAB_PRIMARY) -> Wave04Fixtures:
    store = new_tenant_store()
    return Wave04Fixtures(
        store=store,
        session=SyntheticSession(store, tenant_id=tenant_id, lab_ids=(lab_id,)),
        audit=AuditTraceProbe(),
    )


def new_event_harness() -> EventHarness:
    return EventHarness(capture=SharedEventCapture(), kernel=KernelBusProbe())


def health_event(
    name: str,
    tenant_id: str = TENANT_PRIMARY,
    *,
    aggregate_id: str = f"{SYNTHETIC_PREFIX}-AGG-0001",
    version: int = 1,
    **data: Any,
) -> Any:
    return replace(
        new_event(
            event_type=name,
            aggregate_type="SyntheticJourney",
            aggregate_id=aggregate_id,
            tenant_id=tenant_id,
            payload={"correlation_id": CORRELATION_ID, **data},
        ),
        version=version,
    )


def simple_row(**values: Any) -> SimpleNamespace:
    return SimpleNamespace(**values)


__all__ = [
    "ACCOUNT_ID",
    "CORRELATION_ID",
    "FACILITY_ID",
    "FOREIGN_ORG_ID",
    "LAB_FOREIGN",
    "LAB_PRIMARY",
    "MEMBERSHIP_ID",
    "ORG_ID",
    "PRACTITIONER_ID",
    "SESSION_ID",
    "SYNTHETIC_PREFIX",
    "TENANT_FOREIGN",
    "TENANT_PRIMARY",
    "AuthorizationSessionStub",
    "EventHarness",
    "Result",
    "Wave04Fixtures",
    "actor",
    "authorization_request",
    "health_event",
    "membership",
    "new_event_harness",
    "new_fixtures",
    "new_synthetic_id",
    "simple_row",
    "synthetic_nid_hash",
]
