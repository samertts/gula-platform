"""NIAM authentication lockout semantics for permanent and timed locks."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app._compat import UTC
from app.identity.models.account import AccountStatus
from app.identity.services import account_service as account_service_module
from app.identity.services.account_service import AccountService


class _Repository:
    def __init__(self, account):
        self.account = account
        self.session = SimpleNamespace(flush=AsyncMock())

    async def find_by_login(self, login):
        return self.account

    async def get_by_id(self, account_id):
        return self.account if self.account.id == account_id else None


def _account(*, locked_until, is_locked=True):
    return SimpleNamespace(
        id="account-1",
        status=AccountStatus.locked.value,
        is_active=True,
        is_locked=is_locked,
        locked_until=locked_until,
        lock_reason="administrative lock",
        failed_login_attempts=5,
        password_hash="hash",
        last_failed_login=None,
        last_login=None,
    )


@pytest.mark.asyncio
async def test_permanent_administrative_lock_cannot_auto_unlock(monkeypatch):
    account = _account(locked_until=None)
    repository = _Repository(account)
    monkeypatch.setattr(account_service_module, "AccountRepository", lambda session: repository)
    monkeypatch.setattr(account_service_module, "verify_password", lambda password, hashed: True)

    result = await AccountService(SimpleNamespace()).authenticate("person@example.com", "valid-password")

    assert result is None
    assert account.status == AccountStatus.locked.value
    assert account.is_locked is True
    assert account.locked_until is None
    assert account.lock_reason == "administrative lock"
    repository.session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_finite_lockout_still_in_force_cannot_unlock(monkeypatch):
    account = _account(locked_until=datetime.now(UTC) + timedelta(minutes=5), is_locked=True)
    repository = _Repository(account)
    monkeypatch.setattr(account_service_module, "AccountRepository", lambda session: repository)
    monkeypatch.setattr(account_service_module, "verify_password", lambda password, hashed: True)

    result = await AccountService(SimpleNamespace()).authenticate("person@example.com", "valid-password")

    assert result is None
    assert account.status == AccountStatus.locked.value
    assert account.is_locked is True
    repository.session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_expired_finite_lockout_unlocks_and_clears_lock_reason(monkeypatch):
    account = _account(locked_until=datetime.now(UTC) - timedelta(seconds=1), is_locked=True)
    repository = _Repository(account)
    monkeypatch.setattr(account_service_module, "AccountRepository", lambda session: repository)
    monkeypatch.setattr(account_service_module, "verify_password", lambda password, hashed: True)

    result = await AccountService(SimpleNamespace()).authenticate("person@example.com", "valid-password")

    assert result is account
    assert account.status == AccountStatus.active.value
    assert account.is_locked is False
    assert account.locked_until is None
    assert account.lock_reason is None
    assert account.failed_login_attempts == 0
    repository.session.flush.assert_awaited_once()



@pytest.mark.asyncio
async def test_lock_account_creates_permanent_lock_that_authentication_cannot_clear(monkeypatch):
    account = SimpleNamespace(
        id="account-1",
        status=AccountStatus.active.value,
        is_active=True,
        is_locked=False,
        locked_until=None,
        lock_reason=None,
        failed_login_attempts=0,
        password_hash="hash",
        last_failed_login=None,
        last_login=None,
    )
    repository = _Repository(account)
    monkeypatch.setattr(account_service_module, "AccountRepository", lambda session: repository)
    monkeypatch.setattr(account_service_module, "verify_password", lambda password, hashed: True)
    service = AccountService(SimpleNamespace())

    assert await service.lock_account(account.id, "administrative review") is True
    assert account.status == AccountStatus.locked.value
    assert account.is_locked is True
    assert account.locked_until is None
    assert account.lock_reason == "administrative review"

    result = await service.authenticate("person@example.com", "valid-password")

    assert result is None
    assert account.status == AccountStatus.locked.value
    assert account.is_locked is True
    assert account.lock_reason == "administrative review"
    assert repository.session.flush.await_count == 1


@pytest.mark.asyncio
async def test_future_lock_expiry_denies_login_even_if_lock_flags_are_inconsistent(monkeypatch):
    account = _account(locked_until=datetime.now(UTC) + timedelta(minutes=2), is_locked=False)
    account.status = AccountStatus.active.value
    repository = _Repository(account)
    monkeypatch.setattr(account_service_module, "AccountRepository", lambda session: repository)
    monkeypatch.setattr(account_service_module, "verify_password", lambda password, hashed: True)

    result = await AccountService(SimpleNamespace()).authenticate(
        "person@example.com", "valid-password"
    )

    assert result is None
    assert account.status == AccountStatus.active.value
    assert account.is_locked is False
    repository.session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_inconsistent_active_but_locked_account_fails_closed(monkeypatch):
    account = _account(locked_until=datetime.now(UTC) - timedelta(seconds=1), is_locked=True)
    account.status = AccountStatus.active.value
    repository = _Repository(account)
    monkeypatch.setattr(account_service_module, "AccountRepository", lambda session: repository)
    monkeypatch.setattr(account_service_module, "verify_password", lambda password, hashed: True)

    result = await AccountService(SimpleNamespace()).authenticate("person@example.com", "valid-password")

    assert result is None
    assert account.status == AccountStatus.active.value
    assert account.is_locked is True
    repository.session.flush.assert_not_awaited()
