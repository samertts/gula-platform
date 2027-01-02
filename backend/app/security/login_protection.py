"""Account-level brute-force protection for both citizen and lab accounts."""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from typing import Any

from app._compat import UTC, to_utc_datetime

MAX_FAILED_LOGIN_ATTEMPTS = int(os.getenv("MAX_FAILED_LOGIN_ATTEMPTS", "5"))
LOCKOUT_MINUTES = int(os.getenv("LOGIN_LOCKOUT_MINUTES", "15"))


def is_locked(user: Any, now: datetime | None = None) -> bool:
    locked_until = getattr(user, "locked_until", None)
    if not isinstance(locked_until, datetime):
        # NIAM administrative locks have no expiry and must remain locked
        # until an authorized administrator explicitly unlocks the account.
        locked_flag: object = getattr(user, "is_locked", False)
        return bool(locked_flag)
    current = to_utc_datetime(now or datetime.now(UTC))
    return bool(to_utc_datetime(locked_until) > current)


def register_failed_login(user: Any, now: datetime | None = None) -> bool:
    """Increment failures without changing an indefinite administrative lock."""
    if getattr(user, "is_locked", False) and getattr(user, "locked_until", None) is None:
        return True
    current = to_utc_datetime(now or datetime.now(UTC))
    attempts = int(getattr(user, "failed_login_attempts", 0) or 0) + 1
    user.failed_login_attempts = attempts
    if attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
        user.locked_until = current + timedelta(minutes=LOCKOUT_MINUTES)
        return True
    return False


def register_successful_login(user: Any, now: datetime | None = None) -> None:
    """Clear expired temporary lockout state after the caller verifies login eligibility.

    An active timed lock is never cleared by this helper. An indefinite
    administrative lock is preserved until an authorized unlock operation.
    """
    locked_until = getattr(user, "locked_until", None)
    permanent_lock = bool(getattr(user, "is_locked", False)) and not isinstance(
        locked_until, datetime
    )

    if isinstance(locked_until, datetime):
        current = to_utc_datetime(now or datetime.now(UTC))
        if to_utc_datetime(locked_until) > current:
            return

    user.failed_login_attempts = 0
    user.locked_until = None
    if hasattr(user, "is_locked") and not permanent_lock:
        user.is_locked = False
