"""Workspace service hardening tests for IAM Phase 5."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from app._compat import UTC
from app.identity.models.account import AccountStatus, AccountType
from app.identity.models.workspace import WorkspaceStatus, WorkspaceType
from app.identity.services.workspace_service import WorkspaceAccessDenied, WorkspaceService


class _Scalars:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return list(self.rows)


class _Result:
    def __init__(self, *, rows=(), scalar=None):
        self._rows = rows
        self._scalar = scalar

    def scalars(self):
        return _Scalars(self._rows)

    def scalar_one_or_none(self):
        return self._scalar


class _AsyncSession:
    def __init__(self, results):
        self.results = list(results)
        self.added = []
        self.flush_count = 0

    async def execute(self, statement):
        assert self.results, "Unexpected database query in workspace test"
        return self.results.pop(0)

    def add(self, value):
        self.added.append(value)

    async def flush(self):
        self.flush_count += 1



def account(account_id="account-1", identity_id="identity-1"):
    return SimpleNamespace(
        id=account_id,
        uuid=f"uuid-{account_id}",
        identity_id=identity_id,
        account_type=AccountType.human.value,
        status=AccountStatus.active.value,
        is_active=True,
        is_locked=False,
        locked_until=None,
    )


def workspace(workspace_id="workspace-1", *, status=WorkspaceStatus.active.value, owner="account-1"):
    return SimpleNamespace(
        id=workspace_id,
        uuid=f"uuid-{workspace_id}",
        workspace_key=f"citizen:{owner}",
        workspace_type=WorkspaceType.citizen.value,
        name="Citizen Workspace",
        name_ar="مساحة المواطن",
        status=status,
        owner_account_id=owner,
        organization_id=None,
        facility_id=None,
        department_id=None,
        professional_type=None,
        is_personal=True,
        version=1,
    )


@pytest.mark.asyncio
async def test_switch_creates_server_context_for_eligible_active_workspace():
    target = workspace()
    session = _AsyncSession(
        [
            _Result(rows=[target]),
            _Result(rows=[]),
            _Result(scalar=None),
        ],
    )

    context = await WorkspaceService(session).switch(account(), "session-1", target.id)

    assert context.account_id == "account-1"
    assert context.identity_id == "identity-1"
    assert context.workspace_id == target.id
    assert context.version == 1
    assert session.added == [context]
    assert session.flush_count == 1


@pytest.mark.asyncio
async def test_switch_rejects_restricted_workspace_even_when_listed():
    target = workspace(status=WorkspaceStatus.restricted.value)
    session = _AsyncSession([_Result(rows=[target]), _Result(rows=[])])

    with pytest.raises(WorkspaceAccessDenied, match="not available"):
        await WorkspaceService(session).switch(account(), "session-1", target.id)

    assert session.added == []


@pytest.mark.asyncio
async def test_switch_rejects_existing_context_owned_by_another_account():
    target = workspace()
    foreign_context = SimpleNamespace(
        account_id="account-2",
        is_active=True,
        workspace_id="workspace-foreign",
        version=4,
    )
    session = _AsyncSession(
        [_Result(rows=[target]), _Result(rows=[]), _Result(scalar=foreign_context)],
    )

    with pytest.raises(WorkspaceAccessDenied, match="does not belong"):
        await WorkspaceService(session).switch(account(), "session-1", target.id)

    assert session.added == []


@pytest.mark.asyncio
async def test_existing_citizen_workspace_is_returned_without_duplicate_side_effect():
    existing = workspace()
    session = _AsyncSession([_Result(scalar=existing)])

    result = await WorkspaceService(session).ensure_citizen_workspace(account())

    assert result is existing
    assert session.added == []
    assert session.flush_count == 0


@pytest.mark.asyncio
async def test_ineligible_account_cannot_provision_citizen_workspace():
    inactive = account()
    inactive.status = AccountStatus.suspended.value
    session = _AsyncSession([])

    assert await WorkspaceService(session).ensure_citizen_workspace(inactive) is None
    assert session.added == []


@pytest.mark.asyncio
async def test_professional_workspace_requires_verified_record_before_lookup():
    session = _AsyncSession([_Result(scalar=None)])

    result = await WorkspaceService(session).ensure_professional_workspace(account(), "physician")

    assert result is None
    assert session.added == []



@pytest.mark.asyncio
async def test_locked_until_future_denies_workspace_list_before_any_query():
    user = account()
    user.locked_until = datetime.now(UTC) + timedelta(minutes=5)
    session = _AsyncSession([])

    result = await WorkspaceService(session).list_eligible(user)

    assert result == []
    assert session.results == []


@pytest.mark.asyncio
async def test_locked_until_future_denies_citizen_workspace_provisioning():
    user = account()
    user.locked_until = datetime.now(UTC) + timedelta(minutes=5)
    session = _AsyncSession([])

    result = await WorkspaceService(session).ensure_citizen_workspace(user)

    assert result is None
    assert session.results == []


@pytest.mark.asyncio
async def test_professional_workspace_is_hidden_after_verification_is_revoked():
    revoked_workspace = workspace()
    revoked_workspace.workspace_type = WorkspaceType.professional.value
    revoked_workspace.professional_type = "physician"
    session = _AsyncSession(
        [
            _Result(rows=[revoked_workspace]),
            _Result(rows=[]),
            _Result(rows=[]),
            _Result(rows=[]),
            _Result(rows=[]),
        ],
    )

    result = await WorkspaceService(session).list_eligible(account())

    assert result == []


@pytest.mark.asyncio
async def test_expired_naive_professional_verification_hides_stored_workspace():
    expired = (datetime.now(UTC) - timedelta(seconds=2)).replace(tzinfo=None)
    expired_workspace = workspace()
    expired_workspace.workspace_type = WorkspaceType.professional.value
    expired_workspace.professional_type = "physician"
    session = _AsyncSession(
        [
            _Result(rows=[expired_workspace]),
            _Result(rows=[SimpleNamespace(professional_type="physician", expires_at=expired)]),
            _Result(rows=[]),
            _Result(rows=[]),
            _Result(rows=[]),
        ],
    )

    result = await WorkspaceService(session).list_eligible(account())

    assert result == []


@pytest.mark.asyncio
async def test_future_naive_professional_verification_remains_eligible():
    future = (datetime.now(UTC) + timedelta(minutes=5)).replace(tzinfo=None)
    session = _AsyncSession(
        [
            _Result(rows=[SimpleNamespace(professional_type="physician", expires_at=future)]),
        ],
    )

    result = await WorkspaceService(session)._verified_professional_types("account-1")

    assert result == {"physician"}


@pytest.mark.asyncio
async def test_expired_naive_professional_verification_does_not_provision_workspace():
    expired = (datetime.now(UTC) - timedelta(seconds=2)).replace(tzinfo=None)
    session = _AsyncSession(
        [
            _Result(rows=[SimpleNamespace(expires_at=expired)]),
        ],
    )

    result = await WorkspaceService(session).ensure_professional_workspace(
        account(), "physician"
    )

    assert result is None
    assert session.added == []


@pytest.mark.asyncio
async def test_professional_workspace_remains_visible_while_verification_is_active():
    verified_workspace = workspace()
    verified_workspace.workspace_type = WorkspaceType.professional.value
    verified_workspace.professional_type = "physician"
    session = _AsyncSession(
        [
            _Result(rows=[verified_workspace]),
            _Result(rows=[SimpleNamespace(professional_type="physician", expires_at=None)]),
            _Result(rows=[]),
            _Result(rows=[]),
            _Result(rows=[]),
        ],
    )

    result = await WorkspaceService(session).list_eligible(account())

    assert result == [verified_workspace]


@pytest.mark.asyncio
async def test_verified_profession_automatically_provisions_one_professional_workspace():
    session = _AsyncSession(
        [
            _Result(rows=[SimpleNamespace(professional_type="physician", expires_at=None)]),
            _Result(rows=[SimpleNamespace(expires_at=None)]),
            _Result(scalar=None),
        ],
    )

    result = await WorkspaceService(session).ensure_verified_professional_workspaces(account())

    assert len(result) == 1
    assert result[0].workspace_type == WorkspaceType.professional.value
    assert result[0].professional_type == "physician"
    assert result[0].owner_account_id == "account-1"
    assert session.flush_count == 2
