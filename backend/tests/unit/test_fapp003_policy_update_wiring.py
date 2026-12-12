"""Direct regression tests for the F-APP-003 policy-update allowlist wiring.

The route and the service must reject unknown, relationship and server-managed
keys instead of reflecting them onto the ORM entity with ``setattr``.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest
from app.identity.adaptive_auth import routes
from app.identity.adaptive_auth.models import RiskPolicy, SessionPolicy
from app.identity.adaptive_auth.routes import update_risk_policy, update_session_policy
from app.identity.adaptive_auth.services import SessionGovernanceService
from app.identity.adaptive_auth.wave04_policy_schemas import (
    RiskPolicyUpdate,
    SessionPolicyUpdate,
)
from fastapi import HTTPException


def test_every_writable_policy_field_is_a_real_orm_column() -> None:
    """The allowlists must not drift from the mapped columns.

    A field that is accepted by the schema but is not a column would silently
    become a transient Python attribute instead of a persisted change.
    """
    risk_columns = set(RiskPolicy.__table__.columns.keys())
    session_columns = set(SessionPolicy.__table__.columns.keys())

    assert set(RiskPolicyUpdate.model_fields) <= risk_columns
    assert set(SessionPolicyUpdate.model_fields) <= session_columns


class _Result:
    def __init__(self, entity: object) -> None:
        self._entity = entity

    def scalar_one_or_none(self) -> object:
        return self._entity


class _FakeSession:
    def __init__(self, entity: object) -> None:
        self.entity = entity
        self.flushed = False

    async def execute(self, *_args: object, **_kwargs: object) -> _Result:
        return _Result(self.entity)

    async def flush(self) -> None:
        self.flushed = True


def _risk_policy() -> SimpleNamespace:
    return SimpleNamespace(
        policy_id="policy-a",
        name="original",
        description=None,
        risk_threshold_low=10,
        risk_threshold_medium=40,
        risk_threshold_high=70,
        risk_threshold_critical=90,
        actions={},
        scope=None,
        enabled=True,
        is_active=True,
        uuid="risk-uuid",
        to_dict=lambda: {"policy_id": "policy-a"},
    )


def _session_policy() -> SimpleNamespace:
    return SimpleNamespace(
        policy_id="session-a",
        name="original",
        applies_to="web",
        max_sessions=1,
        allow_concurrent=False,
        require_mfa=False,
        session_timeout_minutes=None,
        inactivity_timeout_minutes=None,
        notify_previous_device=True,
        terminate_previous_on_new_login=True,
        enforce_geo_restriction=False,
        allowed_geo=None,
        enforce_ip_restriction=False,
        allowed_ips=None,
        is_active=True,
        uuid="session-uuid",
    )


@pytest.mark.asyncio
async def test_risk_policy_rejects_server_managed_and_relationship_keys() -> None:
    entity = _risk_policy()
    session = _FakeSession(entity)
    bodies: tuple[dict[str, object], ...] = (
        {"is_active": False},
        {"uuid": "attacker"},
        {"updated_at": "2026-01-01T00:00:00Z"},
        {"sessions": []},
        {"__dict__": {}},
        {"_sa_instance_state": "x"},
    )
    for body in bodies:
        with pytest.raises(HTTPException) as excinfo:
            await update_risk_policy("policy-a", body, db=cast(Any, session))
        assert excinfo.value.status_code == 422
    assert entity.is_active is True
    assert entity.uuid == "risk-uuid"
    assert session.flushed is False


@pytest.mark.asyncio
async def test_risk_policy_applies_only_allowlisted_fields() -> None:
    entity = _risk_policy()
    session = _FakeSession(entity)
    await update_risk_policy(
        "policy-a",
        {"name": "tightened", "risk_threshold_high": 80, "enabled": False},
        db=cast(Any, session),
    )
    assert entity.name == "tightened"
    assert entity.risk_threshold_high == 80
    assert entity.enabled is False
    assert entity.risk_threshold_low == 10
    assert session.flushed is True


@pytest.mark.asyncio
async def test_route_rejects_unknown_session_policy_key_before_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called: list[dict[str, object]] = []

    class _StubService:
        def __init__(self, _db: object) -> None:
            pass

        async def update_session_policy(self, _policy_id: str, **kwargs: object) -> None:
            called.append(kwargs)

    monkeypatch.setattr(routes, "SessionGovernanceService", _StubService)
    with pytest.raises(HTTPException) as excinfo:
        await update_session_policy(
            "session-a", {"is_active": False}, db=cast(Any, _FakeSession(None))
        )
    assert excinfo.value.status_code == 422
    assert called == []


@pytest.mark.asyncio
async def test_route_passes_only_validated_session_policy_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called: list[dict[str, object]] = []

    class _StubService:
        def __init__(self, _db: object) -> None:
            pass

        async def update_session_policy(self, policy_id: str, **kwargs: object) -> SimpleNamespace:
            called.append({"policy_id": policy_id, **kwargs})
            return SimpleNamespace(to_dict=lambda: {"policy_id": policy_id})

    monkeypatch.setattr(routes, "SessionGovernanceService", _StubService)
    await update_session_policy(
        "session-a",
        {"max_sessions": 4, "require_mfa": True},
        db=cast(Any, _FakeSession(None)),
    )
    assert called == [{"policy_id": "session-a", "max_sessions": 4, "require_mfa": True}]


@pytest.mark.asyncio
async def test_service_boundary_rejects_injection_independently_of_route() -> None:
    entity = _session_policy()
    service = SessionGovernanceService(cast(Any, _FakeSession(entity)))
    with pytest.raises(ValueError):
        await service.update_session_policy("session-a", is_active=False)
    with pytest.raises(ValueError):
        await service.update_session_policy("session-a", _sa_instance_state="x")
    assert entity.is_active is True

    updated = await service.update_session_policy("session-a", max_sessions=3)
    assert updated is entity
    assert entity.max_sessions == 3
