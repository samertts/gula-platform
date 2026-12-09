"""Regression matrix for NIAM control-plane authorization.

These tests exercise the real SQL lookup in
``app.identity.api.access.require_niam_control_plane_authority`` against the
test database. They cover actor/session binding, active assignment, active
role, organizational/scope agreement, membership validity and revocation,
audit durability, and default-deny behavior.

Audit durability is asserted against a dedicated engine: the allow/deny entry
must survive the ``get_db`` rollback path that runs when the dependency raises
``HTTPException``. A flushed-only entry would be lost there.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from app._compat import UTC
from app.clinical_gateway.session_facade import SyncSessionAsyncFacade
from app.database import get_db
from app.identity.api import access as access_module
from app.identity.api.access import require_niam_control_plane_authority
from app.identity.api.workspaces import NiamActor, get_current_niam_actor_sync
from app.identity.models.audit import IdentityAuditEntry
from app.identity.models.authorization import (
    CatalogStatus,
    Role,
    RoleAssignment,
    RoleAssignmentStatus,
)
from app.identity.models.membership import Membership, MembershipStatus
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

ACCOUNT_ID = "acct-control-plane-00001"
OTHER_ACCOUNT_ID = "acct-control-plane-00099"
ORG_ID = "org-control-plane-000001"
OTHER_ORG_ID = "org-control-plane-000099"
ROLE_ID = "role-control-plane-00001"
MEMBERSHIP_ID = "mem-control-plane-00001"
ASSIGNMENT_ID = "asg-control-plane-00001"

AUTHORITY_ROLES = (
    "master_admin",
    "ministry_admin",
    "organization_administrator",
    "security_administrator",
    "compliance_officer",
)


@pytest.fixture(scope="module", autouse=True)
def _identity_schema(_session_engine: Engine) -> Iterator[None]:
    """Create the NIAM identity tables for this module.

    The shared conftest engine creates the clinical/domain metadata but the
    identity domain owns a separate ``IdentityBase`` metadata object. Create it
    once for this module and remove it afterwards so the test database contract
    is explicit and does not depend on test ordering.
    """
    # IdentityBase.metadata contains unrelated tables that reference clinical
    # tables outside this metadata. Create only the four tables this module
    # exercises, in dependency order.
    tables = (
        Role.__table__,
        Membership.__table__,
        RoleAssignment.__table__,
        IdentityAuditEntry.__table__,
    )
    for table in tables:
        table.create(bind=_session_engine, checkfirst=True)
    try:
        yield
    finally:
        for table in reversed(tables):
            table.drop(bind=_session_engine, checkfirst=True)


@pytest.fixture()
def durable_engine() -> Iterator[Engine]:
    """Isolated engine used to prove audit entries survive a request rollback."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = (
        Role.__table__,
        Membership.__table__,
        RoleAssignment.__table__,
        IdentityAuditEntry.__table__,
    )
    for table in tables:
        table.create(bind=engine, checkfirst=True)
    try:
        yield engine
    finally:
        engine.dispose()


def _seed_durable(
    engine: Engine,
    *,
    role_key: str = "organization_administrator",
    with_assignment: bool = True,
) -> None:
    with sessionmaker(bind=engine)() as session:
        _add_role(session, role_key=role_key)
        _add_membership(session)
        if with_assignment:
            _add_assignment(session)
        session.commit()


def _actor(account_id: str = ACCOUNT_ID) -> NiamActor:
    return NiamActor(
        account=SimpleNamespace(id=account_id),
        session=SimpleNamespace(uuid="session-control-plane-0001"),
    )


def _add_role(
    db: Session,
    *,
    role_key: str = "organization_administrator",
    status: str = CatalogStatus.active.value,
    scope_type: str = "organization",
) -> Role:
    role = Role(
        id=ROLE_ID,
        uuid="uuid-control-plane-role-01",
        role_key=role_key,
        name="Control Plane Role",
        scope_type=scope_type,
        status=status,
        is_system=True,
        version=1,
    )
    db.add(role)
    return role


def _add_membership(
    db: Session,
    *,
    account_id: str = ACCOUNT_ID,
    organization_id: str = ORG_ID,
    status: str = MembershipStatus.active.value,
    is_active: bool = True,
    scope_type: str = "organization",
    expires_at: datetime | None = None,
    revoked_at: datetime | None = None,
    suspended_at: datetime | None = None,
    facility_id: str | None = None,
    department_id: str | None = None,
    unit_id: str | None = None,
    workspace_id: str | None = None,
) -> Membership:
    membership = Membership(
        id=MEMBERSHIP_ID,
        uuid="uuid-control-plane-membership-01",
        membership_key="control-plane-membership-key",
        account_id=account_id,
        organization_id=organization_id,
        facility_id=facility_id,
        department_id=department_id,
        unit_id=unit_id,
        workspace_id=workspace_id,
        relationship_type="employee",
        scope_type=scope_type,
        status=status,
        source="administrative_provisioning",
        is_active=is_active,
        expires_at=expires_at,
        revoked_at=revoked_at,
        suspended_at=suspended_at,
        version=1,
    )
    db.add(membership)
    return membership


def _add_assignment(
    db: Session,
    *,
    account_id: str = ACCOUNT_ID,
    organization_id: str = ORG_ID,
    status: str = RoleAssignmentStatus.active.value,
    scope_type: str = "organization",
    expires_at: datetime | None = None,
    facility_id: str | None = None,
    department_id: str | None = None,
    unit_id: str | None = None,
    workspace_id: str | None = None,
) -> RoleAssignment:
    assignment = RoleAssignment(
        id=ASSIGNMENT_ID,
        uuid="uuid-control-plane-assignment-01",
        assignment_key="control-plane-assignment-key",
        account_id=account_id,
        membership_id=MEMBERSHIP_ID,
        role_id=ROLE_ID,
        organization_id=organization_id,
        facility_id=facility_id,
        department_id=department_id,
        unit_id=unit_id,
        workspace_id=workspace_id,
        scope_type=scope_type,
        status=status,
        expires_at=expires_at,
        version=1,
    )
    db.add(assignment)
    return assignment


def _seed_valid(db: Session, *, role_key: str = "organization_administrator") -> None:
    _add_role(db, role_key=role_key)
    _add_membership(db)
    _add_assignment(db)
    db.flush()


async def _authorize(db: Session) -> None:
    await require_niam_control_plane_authority(actor=_actor(), db=db)


@pytest.mark.asyncio
@pytest.mark.parametrize("role_key", AUTHORITY_ROLES)
async def test_all_documented_authority_roles_are_allowed(db: Session, role_key: str) -> None:
    _seed_valid(db, role_key=role_key)

    await _authorize(db)

    entry = db.scalar(
        select(IdentityAuditEntry).where(
            IdentityAuditEntry.action == "AUTHZ_ALLOW_SENSITIVE"
        )
    )
    assert entry is not None
    assert entry.actor_id == ACCOUNT_ID
    assert entry.target_type == "niam_control_plane"
    assert entry.organization_id == ORG_ID
    assert entry.extra_data["role_key"] == role_key
    assert entry.extra_data["decision"] == "allow"


@pytest.mark.asyncio
async def test_no_assignment_is_denied_and_audited(db: Session) -> None:
    _add_role(db)
    _add_membership(db)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403
    entry = db.scalar(
        select(IdentityAuditEntry).where(IdentityAuditEntry.action == "AUTHZ_DENY")
    )
    assert entry is not None
    assert entry.actor_id == ACCOUNT_ID
    assert entry.outcome == "denied"
    assert entry.extra_data["decision"] == "deny"


@pytest.mark.asyncio
async def test_role_outside_authority_set_is_denied(db: Session) -> None:
    _seed_valid(db, role_key="organization_viewer")

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_disabled_role_is_denied(db: Session) -> None:
    _add_role(db, status=CatalogStatus.disabled.value)
    _add_membership(db)
    _add_assignment(db)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status",
    [
        RoleAssignmentStatus.pending.value,
        RoleAssignmentStatus.suspended.value,
        RoleAssignmentStatus.expired.value,
        RoleAssignmentStatus.revoked.value,
    ],
)
async def test_inactive_assignment_is_denied(db: Session, status: str) -> None:
    _add_role(db)
    _add_membership(db)
    _add_assignment(db, status=status)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_expired_assignment_is_denied(db: Session) -> None:
    _add_role(db)
    _add_membership(db)
    _add_assignment(db, expires_at=datetime.now(UTC) - timedelta(days=1))
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status",
    [
        MembershipStatus.pending.value,
        MembershipStatus.suspended.value,
        MembershipStatus.expired.value,
        MembershipStatus.revoked.value,
        MembershipStatus.deactivated.value,
    ],
)
async def test_invalid_membership_status_is_denied(db: Session, status: str) -> None:
    _add_role(db)
    _add_membership(db, status=status)
    _add_assignment(db)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_inactive_membership_flag_is_denied(db: Session) -> None:
    _add_role(db)
    _add_membership(db, is_active=False)
    _add_assignment(db)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_expired_membership_is_denied(db: Session) -> None:
    _add_role(db)
    _add_membership(db, expires_at=datetime.now(UTC) - timedelta(days=1))
    _add_assignment(db)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kwargs",
    [
        {"revoked_at": datetime.now(UTC)},
        {"suspended_at": datetime.now(UTC)},
    ],
)
async def test_revoked_or_suspended_membership_timestamp_is_denied(
    db: Session, kwargs: dict[str, Any]
) -> None:
    _add_role(db)
    _add_membership(db, **kwargs)
    _add_assignment(db)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_membership_for_another_account_is_denied(db: Session) -> None:
    _add_role(db)
    _add_membership(db, account_id=OTHER_ACCOUNT_ID)
    _add_assignment(db)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_organization_mismatch_between_assignment_and_membership_is_denied(
    db: Session,
) -> None:
    _add_role(db)
    _add_membership(db, organization_id=OTHER_ORG_ID)
    _add_assignment(db, organization_id=ORG_ID)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "resource_column",
    ["facility_id", "department_id", "unit_id", "workspace_id"],
)
async def test_resource_scope_mismatch_between_assignment_and_membership_is_denied(
    db: Session, resource_column: str
) -> None:
    _add_role(db)
    membership_scope: dict[str, Any] = {resource_column: "resource-membership-01"}
    assignment_scope: dict[str, Any] = {resource_column: "resource-assignment-02"}
    _add_membership(db, **membership_scope)
    _add_assignment(db, **assignment_scope)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "membership_scope,assignment_scope",
    [
        ("facility", "facility"),
        ("facility", "organization"),
        ("workspace", "organization"),
    ],
)
async def test_non_organization_scope_is_denied(
    db: Session, membership_scope: str, assignment_scope: str
) -> None:
    _add_role(db)
    _add_membership(db, scope_type=membership_scope)
    _add_assignment(db, scope_type=assignment_scope)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_assignment_for_another_account_is_denied(db: Session) -> None:
    _add_role(db)
    _add_membership(db)
    _add_assignment(db, account_id=OTHER_ACCOUNT_ID)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_audit_failure_denies_valid_authority(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_valid(db)

    async def _fail(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("audit store unavailable")

    monkeypatch.setattr(access_module, "_record_decision", _fail)

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_non_organization_role_scope_is_denied(db: Session) -> None:
    # Defense in depth: an authority-named role row that is not itself
    # organization-scoped must not authorize national control-plane access even
    # if an organization-scoped assignment/membership pair exists.
    _add_role(db, scope_type="facility")
    _add_membership(db)
    _add_assignment(db)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_deny_audit_survives_request_rollback(durable_engine: Engine) -> None:
    # No assignment => deny. The deny entry must be committed before the
    # dependency raises, because get_db() rolls back on exception.
    _seed_durable(durable_engine, with_assignment=False)
    Session = sessionmaker(bind=durable_engine)

    db = Session()
    try:
        with pytest.raises(HTTPException) as exc:
            await _authorize(db)
        assert exc.value.status_code == 403
        db.rollback()
    finally:
        db.close()

    with Session() as check:
        entry = check.scalar(
            select(IdentityAuditEntry).where(IdentityAuditEntry.action == "AUTHZ_DENY")
        )
        assert entry is not None
        assert entry.actor_id == ACCOUNT_ID
        assert entry.outcome == "denied"
        assert entry.extra_data["decision"] == "deny"


@pytest.mark.asyncio
async def test_allow_audit_survives_request_rollback(durable_engine: Engine) -> None:
    _seed_durable(durable_engine)
    Session = sessionmaker(bind=durable_engine)

    db = Session()
    try:
        await _authorize(db)
        # The request transaction contract is rollback-on-error; an allow entry
        # committed by the dependency must not depend on a later commit.
        db.rollback()
    finally:
        db.close()

    with Session() as check:
        entry = check.scalar(
            select(IdentityAuditEntry).where(
                IdentityAuditEntry.action == "AUTHZ_ALLOW_SENSITIVE"
            )
        )
        assert entry is not None
        assert entry.actor_id == ACCOUNT_ID
        assert entry.outcome == "success"
        assert entry.extra_data["decision"] == "allow"


@pytest.mark.asyncio
async def test_audit_commit_failure_denies_valid_authority(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_valid(db)

    async def _fail_commit(self: SyncSessionAsyncFacade) -> None:
        raise RuntimeError("commit unavailable")

    monkeypatch.setattr(SyncSessionAsyncFacade, "commit", _fail_commit)

    with pytest.raises(HTTPException) as exc:
        await _authorize(db)

    assert exc.value.status_code == 403


def test_fastapi_wiring_runs_dependency_on_sync_session(db: Session) -> None:
    # Regression guard for the real application wiring: the framework must be
    # able to execute the dependency against the sync ``get_db`` session. An
    # async-session dependency over the sync engine would raise at runtime.
    _seed_valid(db)
    app = FastAPI()

    @app.get("/probe")
    def probe(
        actor: NiamActor = Depends(require_niam_control_plane_authority),
    ) -> dict[str, str]:
        return {"account": actor.account.id}

    def _db_override() -> Iterator[Session]:
        yield db

    app.dependency_overrides[get_current_niam_actor_sync] = _actor
    app.dependency_overrides[get_db] = _db_override

    with TestClient(app) as client:
        response = client.get("/probe")

    assert response.status_code == 200
    assert response.json() == {"account": ACCOUNT_ID}
