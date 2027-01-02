"""P0-D15 regression matrix: canonical PHI authorization binding.

Every case asserts both the authorization decision and whether the protected
operation actually executed. The store stub models real ``niam_permissions``
records (resource, action, status, classification, version) and the governed
alias table; it is not a constant truthy existence stub.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta

import pytest
from app._compat import UTC
from app.identity.models.account import Account, AccountStatus
from app.identity.models.authorization import (
    CatalogStatus,
    DataClassification,
    Permission,
    PermissionAlias,
    PermissionSensitivity,
)
from app.identity.models.membership import Membership, MembershipStatus
from app.identity.models.session import UserSession
from app.identity.services.authorization_decision import (
    AuthorizationActor,
    AuthorizationDecision,
    AuthorizationDecisionService,
    AuthorizationReason,
    AuthorizationRequest,
)

ACCOUNT_ID = "matrix-account-0000000001"
ORG_ID = "matrix-org-0000000000001"
FOREIGN_ORG_ID = "matrix-org-0000000000999"
MEMBERSHIP_ID = "matrix-membership-000001"


class _Result:
    def __init__(self, values: Iterable[object] | None = None) -> None:
        self.values = list(values or [])

    def scalars(self) -> _Result:
        return self

    def all(self) -> list[object]:
        return list(self.values)

    def first(self) -> object | None:
        return self.values[0] if self.values else None


def _criteria(statement: object) -> dict[str, object]:
    pairs: dict[str, object] = {}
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


def permission(
    key: str,
    *,
    classification: str = DataClassification.phi.value,
    status: str = CatalogStatus.active.value,
    version: int = 1,
) -> Permission:
    resource, _, action = key.rpartition(".")
    return Permission(
        id=f"perm-{key}-{version}",
        permission_key=key,
        resource=resource,
        action=action,
        status=status,
        data_classification=classification,
        sensitivity=PermissionSensitivity.high.value,
        version=version,
    )


def alias(
    incoming_resource_type: str,
    incoming_action: str,
    canonical_key: str,
    *,
    namespace: str = "clinical_gateway",
    status: str = CatalogStatus.active.value,
    version: int = 1,
) -> PermissionAlias:
    return PermissionAlias(
        id=f"alias-{incoming_resource_type}-{incoming_action}-{version}",
        namespace=namespace,
        incoming_resource_type=incoming_resource_type,
        incoming_action=incoming_action,
        canonical_permission_id=f"perm-{canonical_key}-1",
        canonical_permission_key=canonical_key,
        version=version,
        status=status,
    )


class Store:
    def __init__(
        self,
        *,
        membership: Membership | None = None,
        grants: list[str] | None = None,
        catalog: list[Permission] | None = None,
        aliases: list[PermissionAlias] | None = None,
        fail: bool = False,
    ) -> None:
        self.membership = membership
        self.grants = list(grants or [])
        self.catalog = list(catalog or [])
        self.aliases = list(aliases or [])
        self.fail = fail
        self.audit_entries: list[object] = []

    async def execute(self, statement: object) -> _Result:
        if self.fail:
            raise RuntimeError("authorization store unavailable")
        sql = str(statement)
        criteria = _criteria(statement)
        # The effective-permissions query joins both role assignments and
        # memberships. Match its projection before the broader membership
        # query so the stub returns the same three-column row shape as SQL.
        if "niam_role_assignments" in sql:
            return _Result([(grant, None, None) for grant in self.grants])
        if "niam_memberships" in sql:
            if self.membership is None:
                return _Result()
            requested_org = criteria.get("organization_id")
            if requested_org is not None and self.membership.organization_id != requested_org:
                return _Result()
            requested_status = criteria.get("status")
            if requested_status is not None and self.membership.status != requested_status:
                return _Result()
            return _Result([self.membership])
        if "niam_policies" in sql:
            return _Result()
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
            return _Result(rows)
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
            return _Result(rows)
        return _Result()

    async def scalar(self, statement: object) -> object:
        if self.fail:
            raise RuntimeError("authorization catalog unavailable")
        return "permission-id"

    def add(self, entry: object) -> None:
        self.audit_entries.append(entry)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        return None


def actor(*, active: bool = True) -> AuthorizationActor:
    return AuthorizationActor(
        account=Account(
            id=ACCOUNT_ID,
            identity_id="matrix-identity-000000001",
            status=AccountStatus.active.value if active else AccountStatus.suspended.value,
            is_active=active,
            is_locked=False,
        ),
        session=UserSession(
            id="matrix-session-00000000001",
            account_id=ACCOUNT_ID,
            is_active=active,
            mfa_used=False,
            started_at=datetime.now(UTC) - timedelta(minutes=5),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        ),
    )


def membership(
    *,
    organization_id: str = ORG_ID,
    status: str = MembershipStatus.active.value,
) -> Membership:
    return Membership(
        id=MEMBERSHIP_ID,
        account_id=ACCOUNT_ID,
        organization_id=organization_id,
        facility_id=None,
        department_id=None,
        unit_id=None,
        workspace_id=None,
        status=status,
        is_active=status == MembershipStatus.active.value,
        expires_at=None,
    )


def request(**overrides: object) -> AuthorizationRequest:
    values: dict[str, object] = {
        "subject_account_id": ACCOUNT_ID,
        "action": "read",
        "resource_type": "patients",
        "permission_key": "patients.read",
        "organization_id": ORG_ID,
        "resource_context": {"exists": True, "organization_id": ORG_ID},
    }
    values.update(overrides)
    return AuthorizationRequest(**values)


class ProtectedOperation:
    """Represents the protected read; it runs only after an allow decision."""

    def __init__(self) -> None:
        self.executed = False

    async def run(
        self,
        store: Store,
        actor_context: AuthorizationActor,
        authorization_request: AuthorizationRequest,
    ) -> AuthorizationDecision:
        decision = await AuthorizationDecisionService(store).authorize(
            actor_context, authorization_request
        )
        if decision.allowed:
            self.executed = True
        return decision


async def _authorize(
    store: Store,
    actor_context: AuthorizationActor,
    req: AuthorizationRequest,
) -> AuthorizationDecision:
    operation = ProtectedOperation()
    decision = await operation.run(store, actor_context, req)
    assert operation.executed is decision.allowed, "execution must follow the decision"
    return decision


@pytest.mark.asyncio
async def test_01_exact_authorized_phi_action_is_allowed_and_executes() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read")],
    )
    decision = await _authorize(store, actor(), request())
    assert decision.allowed is True
    assert decision.reason_code is AuthorizationReason.allowed


@pytest.mark.asyncio
async def test_02_action_substitution_is_rejected() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read"), permission("patients.export")],
    )
    decision = await _authorize(
        store,
        actor(),
        request(action="export", resource_type="patients", permission_key="patients.read"),
    )
    assert decision.allowed is False
    assert decision.reason_code is AuthorizationReason.phi_permission_conflict


@pytest.mark.asyncio
async def test_03_resource_substitution_is_rejected() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read"), permission("orders.read")],
    )
    decision = await _authorize(
        store,
        actor(),
        request(
            action="read",
            resource_type="orders",
            permission_key="patients.read",
            resource_context={"exists": True, "organization_id": ORG_ID},
        ),
    )
    assert decision.allowed is False
    # The exact canonical row for orders.read exists and is PHI; the supplied
    # patients.read key does not match it, so the request fails closed before
    # any grant check.
    assert decision.reason_code is AuthorizationReason.phi_permission_conflict


@pytest.mark.asyncio
async def test_04_cross_tenant_access_is_rejected() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read")],
    )
    decision = await _authorize(
        store,
        actor(),
        request(
            organization_id=FOREIGN_ORG_ID,
            resource_context={"exists": True, "organization_id": FOREIGN_ORG_ID},
        ),
    )
    assert decision.allowed is False
    assert decision.reason_code is AuthorizationReason.membership_unresolved


@pytest.mark.asyncio
async def test_05_forged_workspace_context_is_rejected() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read")],
    )
    decision = await _authorize(
        store,
        actor(),
        request(
            workspace_id="ws-claimed",
            resource_context={
                "exists": True,
                "organization_id": ORG_ID,
                "workspace_id": "ws-actual",
            },
        ),
    )
    assert decision.allowed is False
    assert decision.reason_code is AuthorizationReason.workspace_boundary_denied


@pytest.mark.asyncio
async def test_06_missing_actor_is_rejected() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read")],
    )
    decision = await _authorize(store, actor(), request(subject_account_id="other-account"))
    assert decision.allowed is False
    assert decision.reason_code is AuthorizationReason.actor_mismatch


@pytest.mark.asyncio
async def test_07_missing_or_revoked_membership_is_rejected() -> None:
    missing_store = Store(grants=["patients.read"], catalog=[permission("patients.read")])
    missing_decision = await _authorize(missing_store, actor(), request())

    revoked_store = Store(
        membership=membership(status=MembershipStatus.revoked.value),
        grants=["patients.read"],
        catalog=[permission("patients.read")],
    )
    revoked_decision = await _authorize(revoked_store, actor(), request())

    assert missing_decision.allowed is False
    assert missing_decision.reason_code is AuthorizationReason.membership_unresolved
    assert revoked_decision.allowed is False
    assert revoked_decision.reason_code is AuthorizationReason.membership_unresolved


@pytest.mark.asyncio
async def test_08_forged_client_authorization_metadata_is_rejected() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read"), permission("patients.export")],
    )
    decision = await _authorize(
        store,
        actor(),
        request(
            action="export",
            resource_type="patients",
            permission_key="patients.export",
            resource_context={"exists": True, "organization_id": ORG_ID, "self_asserted": True},
        ),
    )
    assert decision.allowed is False
    # The row exists and the key matches, but the client cannot assert a grant
    # it does not hold through resource_context metadata.
    assert decision.reason_code is AuthorizationReason.permission_missing


@pytest.mark.asyncio
async def test_09_replayed_decision_is_not_reused_after_context_change() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read")],
    )
    first = await _authorize(store, actor(), request())
    # The decision object is not a bearer token: a replayed request with a
    # changed tenant context is re-evaluated and must be denied.
    replay = await _authorize(
        store,
        actor(),
        request(
            organization_id=FOREIGN_ORG_ID,
            resource_context={"exists": True, "organization_id": FOREIGN_ORG_ID},
        ),
    )
    assert first.allowed is True
    assert replay.allowed is False
    assert replay is not first


@pytest.mark.asyncio
async def test_10_stale_decision_after_revocation_is_rejected() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read")],
    )
    first = await _authorize(store, actor(), request())
    store.grants = []
    second = await _authorize(store, actor(), request())
    assert first.allowed is True
    assert second.allowed is False
    assert second.reason_code is AuthorizationReason.permission_missing


@pytest.mark.asyncio
async def test_11_unknown_phi_resource_or_action_is_rejected() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read")],
    )
    unknown_resource = await _authorize(
        store,
        actor(),
        request(resource_type="lab_result", action="read", permission_key="lab_result.read"),
    )
    unknown_action = await _authorize(
        store,
        actor(),
        request(resource_type="patients", action="delete", permission_key="patients.delete"),
    )
    assert unknown_resource.reason_code is AuthorizationReason.permission_unknown
    assert unknown_action.reason_code is AuthorizationReason.permission_unknown


@pytest.mark.asyncio
async def test_12_inactive_and_ambiguous_registry_entries_are_rejected() -> None:
    inactive_store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read", status=CatalogStatus.disabled.value)],
    )
    inactive = await _authorize(inactive_store, actor(), request())

    ambiguous_store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[
            permission("patients.read", version=1),
            permission("patients.read", version=2),
        ],
    )
    ambiguous = await _authorize(ambiguous_store, actor(), request())

    assert inactive.reason_code is AuthorizationReason.permission_inactive
    assert ambiguous.reason_code is AuthorizationReason.permission_ambiguous


@pytest.mark.asyncio
async def test_13_malformed_permission_identifiers_are_rejected() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read")],
    )
    malformed_key = await _authorize(store, actor(), request(permission_key="not-a-key"))
    malformed_resource = await _authorize(store, actor(), request(resource_type=""))
    # patients.read is PHI, so a conflicting caller key is a PHI conflict; the
    # empty resource has no canonical row and is simply unknown.
    assert malformed_key.reason_code is AuthorizationReason.phi_permission_conflict
    assert malformed_resource.reason_code is AuthorizationReason.permission_unknown


@pytest.mark.asyncio
async def test_14_resource_ownership_mismatch_is_rejected() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read")],
    )
    decision = await _authorize(
        store,
        actor(),
        request(
            resource_context={"exists": True, "organization_id": FOREIGN_ORG_ID},
        ),
    )
    assert decision.allowed is False
    assert decision.reason_code is AuthorizationReason.cross_tenant_denied


@pytest.mark.asyncio
async def test_15_alias_based_privilege_escalation_is_rejected() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read", "patients.export"],
        catalog=[permission("patients.read"), permission("patients.export")],
        aliases=[alias("clinical_patient", "read", "patients.read")],
    )
    # The alias resolves clinical_patient/read to patients.read. Supplying the
    # export key must not upgrade the request.
    escalated = await _authorize(
        store,
        actor(),
        request(
            namespace="clinical_gateway",
            resource_type="clinical_patient",
            action="read",
            permission_key="patients.export",
        ),
    )
    # An unknown alias must not fall back to a broader permission.
    unknown_alias = await _authorize(
        store,
        actor(),
        request(
            namespace="clinical_gateway",
            resource_type="clinical_patient",
            action="export",
            permission_key="patients.export",
        ),
    )
    assert escalated.allowed is False
    assert escalated.reason_code is AuthorizationReason.phi_permission_conflict
    assert unknown_alias.allowed is False
    assert unknown_alias.reason_code is AuthorizationReason.permission_unknown


@pytest.mark.asyncio
async def test_16_authorization_service_unavailable_denies_closed() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read")],
        fail=True,
    )
    decision = await _authorize(store, actor(), request())
    assert decision.allowed is False
    assert decision.reason_code is AuthorizationReason.internal_failure


@pytest.mark.asyncio
async def test_alias_resolution_allows_only_the_canonical_action() -> None:
    store = Store(
        membership=membership(),
        grants=["patients.read"],
        catalog=[permission("patients.read")],
        aliases=[alias("clinical_patient", "read", "patients.read")],
    )
    decision = await _authorize(
        store,
        actor(),
        request(
            namespace="clinical_gateway",
            resource_type="clinical_patient",
            action="read",
            permission_key="patients.read",
        ),
    )
    assert decision.allowed is True
    assert decision.reason_code is AuthorizationReason.allowed
