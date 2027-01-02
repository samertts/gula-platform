"""Canonical-person identity resolution tests for NIAM account creation."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app._compat import UTC
from app.identity.models.account import AccountType
from app.identity.repositories.account_repository import AccountRepository
from sqlalchemy.dialects import postgresql


@pytest.mark.asyncio
async def test_human_person_resolution_checks_status_expiry_and_person_state():
    session = SimpleNamespace(
        execute=AsyncMock(
            return_value=SimpleNamespace(
                scalar_one_or_none=lambda: SimpleNamespace(
                    person_id="person-1", expires_at=None
                )
            )
        )
    )
    repository = AccountRepository(session)

    result = await repository.resolve_person_id("identity-1")

    assert result == "person-1"
    statement = session.execute.await_args.args[0]
    sql = str(statement.compile(dialect=postgresql.dialect())).lower()
    assert "niam_identities.expires_at" in sql
    assert "niam_identities.identity_type not in" in sql
    assert "niam_persons.is_active" in sql
    assert "niam_persons.is_deceased" in sql
    assert "for update of niam_identities, niam_persons" in sql


@pytest.mark.asyncio
async def test_nonhuman_identity_resolution_is_active_unexpired_and_type_specific():
    session = SimpleNamespace(
        execute=AsyncMock(
            return_value=SimpleNamespace(
                scalar_one_or_none=lambda: SimpleNamespace(
                    id="identity-machine-1", expires_at=None
                )
            )
        )
    )
    repository = AccountRepository(session)

    valid = await repository.validate_nonhuman_identity(
        "identity-machine-1",
        AccountType.machine,
    )

    assert valid is True
    statement = session.execute.await_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled).lower()
    assert "niam_identities.identity_type in" in sql
    assert any(
        isinstance(value, (list, tuple, set)) and "machine" in value
        for value in compiled.params.values()
    )
    assert "niam_identities.status" in sql
    assert "niam_identities.is_active" in sql
    assert "niam_identities.expires_at" in sql
    assert "machine" in {str(value) for value in compiled.params.values()}


@pytest.mark.asyncio
async def test_expired_human_identity_is_rejected_after_utc_normalization():
    expired = (datetime.now(UTC) - timedelta(seconds=2)).replace(tzinfo=None)
    identity = SimpleNamespace(person_id="person-1", expires_at=expired)
    session = SimpleNamespace(
        execute=AsyncMock(
            return_value=SimpleNamespace(scalar_one_or_none=lambda: identity)
        )
    )
    repository = AccountRepository(session)

    assert await repository.resolve_person_id("identity-1") is None


@pytest.mark.asyncio
async def test_expired_nonhuman_identity_is_rejected_after_utc_normalization():
    expired = (datetime.now(UTC) - timedelta(seconds=2)).replace(tzinfo=None)
    identity = SimpleNamespace(id="identity-machine-1", expires_at=expired)
    session = SimpleNamespace(
        execute=AsyncMock(
            return_value=SimpleNamespace(scalar_one_or_none=lambda: identity)
        )
    )
    repository = AccountRepository(session)

    assert (
        await repository.validate_nonhuman_identity(
            "identity-machine-1", AccountType.machine
        )
        is False
    )
