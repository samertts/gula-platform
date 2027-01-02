from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from app._compat import UTC, to_utc_datetime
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
from app.identity.policy_engine import PolicyContext, PolicyEngine
from app.identity.services.authorization_decision import (
    AuthorizationActor,
    AuthorizationDecisionService,
    AuthorizationReason,
    AuthorizationRequest,
)


class _Result:
    def __init__(self, values: Iterable[object]) -> None:
        self.values = list(values)

    def scalars(self) -> _Result:
        return self

    def all(self) -> list[object]:
        return self.values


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


def _permission_row(key: str) -> Permission:
    resource, _, action = key.rpartition(".")
    return Permission(
        id=f"perm-{key}",
        permission_key=key,
        resource=resource,
        action=action,
        status=CatalogStatus.active.value,
        data_classification=DataClassification.phi.value,
        sensitivity=PermissionSensitivity.high.value,
        version=1,
    )


class _AuthorizationSession:
    def __init__(
        self,
        *,
        membership: Membership | None = None,
        permission_exists: bool = True,
        effective_permissions: list[str] | None = None,
        policies: list[IdentityPolicy] | None = None,
        catalog: list[Permission] | None = None,
        aliases: list[PermissionAlias] | None = None,
        fail: bool = False,
    ) -> None:
        self.membership = membership
        self.permission_exists = permission_exists
        self.effective_permissions = effective_permissions or []
        self.policies = policies or []
        self.fail = fail
        if catalog is not None:
            self.catalog = list(catalog)
        elif permission_exists:
            self.catalog = [_permission_row(key) for key in self.effective_permissions]
        else:
            self.catalog = []
        self.aliases = list(aliases or [])

    async def execute(self, statement: object):
        if self.fail:
            raise RuntimeError("simulated policy store failure")
        sql = str(statement)
        criteria = _criteria(statement)
        if "niam_role_assignments" in sql:
            return SimpleNamespace(
                all=lambda: [
                    (key, None, None) for key in self.effective_permissions
                ]
            )
        if "niam_memberships" in sql:
            return _Result([self.membership] if self.membership else [])
        if "niam_policies" in sql:
            return _Result(self.policies)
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
        return _Result([])

    async def scalar(self, statement):
        if self.fail:
            raise RuntimeError("simulated catalog failure")
        return "permission-id" if self.permission_exists else None

    def add(self, entry) -> None:
        del entry

    async def flush(self) -> None:
        return None


def _actor(*, active: bool = True, mfa: bool = False) -> AuthorizationActor:
    account = Account(
        id="account-1",
        identity_id="identity-1",
        status=AccountStatus.active.value if active else AccountStatus.suspended.value,
        is_active=active,
        is_locked=False,
    )
    session = UserSession(
        id="session-1",
        account_id="account-1",
        is_active=active,
        mfa_used=mfa,
        started_at=datetime.now(UTC) - timedelta(minutes=5),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    return AuthorizationActor(account=account, session=session)


def _membership() -> Membership:
    return Membership(
        id="membership-1",
        account_id="account-1",
        organization_id="org-1",
        facility_id=None,
        department_id=None,
        unit_id=None,
        workspace_id=None,
        status=MembershipStatus.active.value,
        is_active=True,
        expires_at=None,
    )


def _request(**overrides) -> AuthorizationRequest:
    values = {
        "subject_account_id": "account-1",
        "action": "read",
        "resource_type": "lab_result",
        "resource_id": "result-1",
        "permission_key": "lab_result.read",
        "organization_id": "org-1",
        "resource_context": {"exists": True, "organization_id": "org-1"},
    }
    values.update(overrides)
    return AuthorizationRequest(**values)


@pytest.mark.asyncio
async def test_missing_trusted_actor_denies_compatibility_engine() -> None:
    result = await PolicyEngine().evaluate(
        PolicyContext(
            subject_id="account-1",
            subject_type="account",
            action="read",
            resource_type="lab_result",
        ),
    )
    assert result is False


@pytest.mark.asyncio
async def test_actor_mismatch_denies_before_database_access() -> None:
    service = AuthorizationDecisionService(_AuthorizationSession())
    decision = await service._evaluate(_actor(), _request(subject_account_id="other-account"))
    assert decision.reason_code is AuthorizationReason.actor_mismatch


@pytest.mark.asyncio
async def test_inactive_account_denies() -> None:
    service = AuthorizationDecisionService(_AuthorizationSession())
    decision = await service._evaluate(_actor(active=False), _request())
    assert decision.reason_code is AuthorizationReason.account_inactive


@pytest.mark.asyncio
async def test_resource_id_requires_server_resolution() -> None:
    service = AuthorizationDecisionService(
        _AuthorizationSession(membership=_membership(), effective_permissions=["lab_result.read"])
    )
    decision = await service._evaluate(
        _actor(), _request(resource_context={"organization_id": "org-1"})
    )
    assert decision.reason_code is AuthorizationReason.resource_unresolved


@pytest.mark.asyncio
async def test_scope_mismatch_denies_cross_tenant_request() -> None:
    service = AuthorizationDecisionService(_AuthorizationSession())
    decision = await service._evaluate(
        _actor(),
        _request(
            organization_id="org-2", resource_context={"exists": True, "organization_id": "org-2"}
        ),
    )
    assert decision.reason_code is AuthorizationReason.membership_unresolved


@pytest.mark.asyncio
async def test_unknown_permission_denies() -> None:
    service = AuthorizationDecisionService(
        _AuthorizationSession(membership=_membership(), permission_exists=False),
    )
    decision = await service._evaluate(_actor(), _request())
    assert decision.reason_code is AuthorizationReason.permission_unknown


@pytest.mark.asyncio
async def test_missing_effective_permission_denies() -> None:
    service = AuthorizationDecisionService(
        _AuthorizationSession(
            membership=_membership(),
            permission_exists=True,
            effective_permissions=[],
            catalog=[_permission_row("lab_result.read")],
        ),
    )
    decision = await service._evaluate(_actor(), _request())
    assert decision.reason_code is AuthorizationReason.permission_missing


@pytest.mark.asyncio
async def test_active_rbac_and_context_allow() -> None:
    service = AuthorizationDecisionService(
        _AuthorizationSession(membership=_membership(), effective_permissions=["lab_result.read"]),
    )
    decision = await service._evaluate(_actor(), _request())
    assert decision.allowed is True
    assert decision.reason_code is AuthorizationReason.allowed


@pytest.mark.asyncio
async def test_explicit_deny_policy_overrides_rbac_allow() -> None:
    deny = IdentityPolicy(
        policy_id="clinical-deny-v2",
        effect="deny",
        actions=["read"],
        resources=["lab_result"],
        priority=10,
        version="2.0",
        is_active=True,
        is_enabled=True,
    )
    allow = IdentityPolicy(
        policy_id="clinical-allow-v1",
        effect="allow",
        actions=["read"],
        resources=["lab_result"],
        priority=100,
        version="1.0",
        is_active=True,
        is_enabled=True,
    )
    service = AuthorizationDecisionService(
        _AuthorizationSession(
            membership=_membership(),
            effective_permissions=["lab_result.read"],
            policies=[allow, deny],
        ),
    )
    decision = await service._evaluate(_actor(), _request())
    assert decision.reason_code is AuthorizationReason.policy_denied
    assert decision.policy_id == "clinical-deny-v2"
    assert decision.policy_version == "2.0"


@pytest.mark.asyncio
async def test_invalid_purpose_denies_without_fallback() -> None:
    service = AuthorizationDecisionService(_AuthorizationSession())
    decision = await service._evaluate(
        _actor(),
        _request(purpose="UNTRUSTED_PURPOSE", purpose_validated=False),
    )
    assert decision.reason_code is AuthorizationReason.purpose_invalid


@pytest.mark.asyncio
async def test_sensitive_action_requires_mfa_step_up() -> None:
    service = AuthorizationDecisionService(
        _AuthorizationSession(
            membership=_membership(), effective_permissions=["lab_result.export"]
        ),
    )
    decision = await service._evaluate(
        _actor(mfa=False),
        _request(action="export", permission_key="lab_result.export", sensitivity="high"),
    )
    assert decision.reason_code is AuthorizationReason.step_up_required
    assert decision.required_assurance == "MFA"


@pytest.mark.asyncio
async def test_break_glass_is_not_an_admin_bypass() -> None:
    service = AuthorizationDecisionService(_AuthorizationSession())
    decision = await service._evaluate(
        _actor(mfa=True),
        _request(
            break_glass=True,
            break_glass_authorized=False,
            environment={"break_glass_reason": "emergency"},
        ),
    )
    assert decision.reason_code is AuthorizationReason.break_glass_workflow_required


@pytest.mark.asyncio
async def test_database_failure_fails_closed() -> None:
    service = AuthorizationDecisionService(_AuthorizationSession(fail=True))
    decision = await service.authorize(_actor(), _request())
    assert decision.allowed is False
    assert decision.reason_code is AuthorizationReason.internal_failure


def test_scope_helper_rejects_workspace_crossing() -> None:
    request = _request(workspace_id="workspace-2")
    membership = SimpleNamespace(
        organization_id="org-1",
        facility_id=None,
        department_id=None,
        unit_id=None,
        workspace_id="workspace-1",
    )
    reason = AuthorizationDecisionService._check_scope(request, membership)
    assert reason is AuthorizationReason.workspace_boundary_denied


@pytest.mark.asyncio
async def test_role_assignment_rejects_client_selected_account_mismatch() -> None:
    from app.identity.api.roles import RoleAssignmentRequest, assign_role
    from fastapi import HTTPException

    class _Db:
        async def get(self, model, object_id):
            del model, object_id
            return _membership()

    with pytest.raises(HTTPException) as error:
        await assign_role(
            RoleAssignmentRequest(
                account_id="attacker-account",
                membership_id="membership-1",
                role_id="role-1",
            ),
            _actor(),
            _Db(),
        )
    assert error.value.status_code == 403


def test_role_router_does_not_expose_internal_decision_helper() -> None:
    from app.identity.api.roles import router

    paths = {route.path for route in router.routes}
    assert "/roles/effective" in paths
    assert all("require_phase8_decision" not in path for path in paths)


def test_organization_scope_is_broader_than_explicit_workspace_scope() -> None:
    request = _request(workspace_id="workspace-2")
    organization_membership = SimpleNamespace(
        organization_id="org-1",
        facility_id=None,
        department_id=None,
        unit_id=None,
        workspace_id=None,
    )
    assert AuthorizationDecisionService._check_scope(request, organization_membership) is None


class _RelationshipSession(_AuthorizationSession):
    def __init__(self, relationship, **kwargs) -> None:
        super().__init__(**kwargs)
        self.relationship = relationship

    async def execute(self, statement):
        if "niam_citizen_relationships" in str(statement):
            return _Result([self.relationship])
        return await super().execute(statement)


@pytest.mark.asyncio
async def test_relationship_access_requires_explicit_scope_and_purpose() -> None:
    relationship = SimpleNamespace(
        patient_id="patient-1",
        citizen_id=None,
        purpose="citizen_workspace",
        is_active_at=lambda: True,
        allows=lambda resource, write=False: resource == "patient_record" and not write,
    )
    service = AuthorizationDecisionService(
        _RelationshipSession(
            relationship,
            membership=_membership(),
            effective_permissions=["patient_record.read"],
        ),
    )
    decision = await service._evaluate(
        _actor(),
        _request(
            resource_type="patient_record",
            permission_key="patient_record.read",
            relationship_type="self",
            purpose="citizen_workspace",
            purpose_validated=True,
            resource_context={
                "exists": True,
                "organization_id": "org-1",
                "patient_id": "patient-1",
            },
        ),
    )
    assert decision.allowed is True


@pytest.mark.asyncio
async def test_relationship_purpose_mismatch_denies() -> None:
    relationship = SimpleNamespace(
        patient_id="patient-1",
        citizen_id=None,
        purpose="citizen_workspace",
        is_active_at=lambda: True,
        allows=lambda resource, write=False: True,
    )
    service = AuthorizationDecisionService(
        _RelationshipSession(
            relationship,
            membership=_membership(),
            effective_permissions=["patient_record.read"],
        ),
    )
    decision = await service._evaluate(
        _actor(),
        _request(
            resource_type="patient_record",
            permission_key="patient_record.read",
            relationship_type="self",
            purpose="TREATMENT",
            purpose_validated=True,
            resource_context={
                "exists": True,
                "organization_id": "org-1",
                "patient_id": "patient-1",
            },
        ),
    )
    assert decision.reason_code is AuthorizationReason.relationship_denied


@pytest.mark.asyncio
async def test_role_permission_query_is_bound_to_the_membership_and_its_scope():
    from app.identity.services.authorization_service_v2 import RolePermissionService
    from sqlalchemy.dialects import postgresql

    class _RoleSession:
        statement = None

        async def execute(self, statement):
            self.statement = statement
            return SimpleNamespace(all=lambda: [("lab_result.read", None, None)])

    session = _RoleSession()
    permissions = await RolePermissionService(session).effective_permissions(
        "account-1",
        "org-1",
        facility_id="facility-1",
        department_id="ward-1",
        unit_id="unit-1",
        workspace_id="workspace-1",
    )

    assert permissions == {"lab_result.read"}
    sql = str(session.statement.compile(dialect=postgresql.dialect())).lower()
    assert "join niam_memberships" in sql
    assert "niam_memberships.account_id" in sql
    assert "niam_memberships.status" in sql
    assert "niam_memberships.is_active" in sql
    assert "niam_role_assignments.membership_id" in sql
    assert "niam_memberships.facility_id is null" in sql
    assert "niam_role_assignments.facility_id = niam_memberships.facility_id" in sql
    assert "niam_memberships.department_id is null" in sql
    assert "niam_role_assignments.department_id = niam_memberships.department_id" in sql
    assert "niam_memberships.unit_id is null" in sql
    assert "niam_memberships.workspace_id is null" in sql


@pytest.mark.asyncio
async def test_expired_membership_and_role_assignments_do_not_produce_permissions():
    from app.identity.services.authorization_service_v2 import RolePermissionService

    expired = datetime.now(UTC) - timedelta(seconds=1)
    future = datetime.now(UTC) + timedelta(minutes=5)

    class _RoleSession:
        async def execute(self, statement):
            return SimpleNamespace(
                all=lambda: [
                    ("expired-membership.permission", None, expired),
                    ("expired-role.permission", expired, None),
                    ("valid.permission", future, future),
                ]
            )

    permissions = await RolePermissionService(_RoleSession()).effective_permissions(
        "account-1",
        "org-1",
    )

    assert permissions == {"valid.permission"}


@pytest.mark.asyncio
async def test_authorization_decision_rejects_expired_naive_sqlite_membership():
    expired = (datetime.now(UTC) - timedelta(seconds=2)).replace(tzinfo=None)
    membership = _membership()
    membership.expires_at = expired
    service = AuthorizationDecisionService(_AuthorizationSession(membership=membership))

    decision = await service._evaluate(_actor(), _request())

    assert decision.reason_code is AuthorizationReason.membership_unresolved


@pytest.mark.asyncio
async def test_authorization_decision_rejects_permanently_locked_actor():
    actor = _actor()
    actor.account.is_locked = True
    actor.account.locked_until = None
    service = AuthorizationDecisionService(
        _AuthorizationSession(membership=_membership(), effective_permissions=["lab_result.read"])
    )

    decision = await service._evaluate(actor, _request())

    assert decision.reason_code is AuthorizationReason.account_inactive


@pytest.mark.asyncio
async def test_organization_wide_membership_can_support_narrower_facility_role():
    from app.identity.services.authorization_service_v2 import RolePermissionService
    from sqlalchemy.dialects import postgresql

    class _RoleSession:
        statement = None

        async def execute(self, statement):
            self.statement = statement
            return SimpleNamespace(all=lambda: [("patient.read", None, None)])

    session = _RoleSession()
    permissions = await RolePermissionService(session).effective_permissions(
        "account-1",
        "org-1",
        facility_id="facility-2",
    )

    assert permissions == {"patient.read"}
    sql = str(session.statement.compile(dialect=postgresql.dialect())).lower()
    assert "niam_memberships.facility_id is null" in sql
    assert "niam_role_assignments.facility_id = niam_memberships.facility_id" in sql


