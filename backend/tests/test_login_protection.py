from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

from app._compat import UTC
from app.security.login_protection import (
    LOCKOUT_MINUTES,
    MAX_FAILED_LOGIN_ATTEMPTS,
    is_locked,
    register_failed_login,
    register_successful_login,
)


def test_failed_logins_lock_account_after_threshold() -> None:
    now = datetime.now(UTC)
    user = SimpleNamespace(failed_login_attempts=MAX_FAILED_LOGIN_ATTEMPTS - 1, locked_until=None)

    assert register_failed_login(user, now=now) is True
    assert user.failed_login_attempts == MAX_FAILED_LOGIN_ATTEMPTS
    assert is_locked(user, now=now)
    assert user.locked_until == now + timedelta(minutes=LOCKOUT_MINUTES)


def test_successful_login_clears_expired_lockout_state() -> None:
    now = datetime.now(UTC)
    user = SimpleNamespace(
        failed_login_attempts=5,
        locked_until=now - timedelta(seconds=1),
    )

    register_successful_login(user, now=now)

    assert user.failed_login_attempts == 0
    assert user.locked_until is None


def test_expired_lockout_is_not_active() -> None:
    user = SimpleNamespace(failed_login_attempts=5, locked_until=datetime.now(UTC) - timedelta(seconds=1))

    assert is_locked(user) is False


def test_permanent_administrative_lock_without_expiry_stays_active() -> None:
    user = SimpleNamespace(
        failed_login_attempts=0,
        locked_until=None,
        is_locked=True,
    )

    assert is_locked(user) is True


def test_expired_finite_lockout_does_not_remain_active_with_locked_flag() -> None:
    user = SimpleNamespace(
        failed_login_attempts=5,
        locked_until=datetime.now(UTC) - timedelta(seconds=1),
        is_locked=True,
    )

    assert is_locked(user) is False


def test_successful_unlocked_login_clears_expired_finite_lock_flag() -> None:
    now = datetime.now(UTC)
    user = SimpleNamespace(
        failed_login_attempts=5,
        locked_until=now - timedelta(seconds=1),
        is_locked=True,
    )

    register_successful_login(user, now=now)

    assert user.failed_login_attempts == 0
    assert user.locked_until is None
    assert user.is_locked is False


def test_successful_login_helper_does_not_clear_active_timed_lock() -> None:
    now = datetime.now(UTC)
    expiry = now + timedelta(minutes=2)
    user = SimpleNamespace(
        failed_login_attempts=5,
        locked_until=expiry,
        is_locked=True,
    )

    register_successful_login(user, now=now)

    assert user.failed_login_attempts == 5
    assert user.locked_until == expiry
    assert user.is_locked is True


def test_naive_sqlite_lock_expiry_is_normalized_to_utc() -> None:
    now = datetime.now(UTC)
    naive_expiry = (now + timedelta(minutes=5)).replace(tzinfo=None)
    user = SimpleNamespace(locked_until=naive_expiry, is_locked=False)

    assert is_locked(user, now=now) is True


def test_register_failed_login_normalizes_naive_sqlite_time() -> None:
    now = datetime.now(UTC).replace(tzinfo=None)
    user = SimpleNamespace(failed_login_attempts=MAX_FAILED_LOGIN_ATTEMPTS - 1, locked_until=None)

    assert register_failed_login(user, now=now) is True
    assert user.locked_until == now.replace(tzinfo=UTC) + timedelta(minutes=LOCKOUT_MINUTES)


def test_successful_login_helper_does_not_clear_permanent_administrative_lock() -> None:
    user = SimpleNamespace(
        failed_login_attempts=4,
        locked_until=None,
        is_locked=True,
    )

    register_successful_login(user)

    assert user.failed_login_attempts == 0
    assert user.locked_until is None
    assert user.is_locked is True


def test_failed_login_does_not_convert_permanent_admin_lock_to_timed_lock() -> None:
    user = SimpleNamespace(
        failed_login_attempts=1,
        locked_until=None,
        is_locked=True,
    )

    assert register_failed_login(user) is True
    assert user.failed_login_attempts == 1
    assert user.locked_until is None
    assert user.is_locked is True
