from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timedelta

import pytest
from app._compat import UTC
from app.identity.lifecycle.models import CitizenLifecycle
from app.identity.lifecycle.services import (
    CitizenService,
    OtpAuthorizationError,
    OtpChallengeError,
    _otp_key,
)

ACTOR = "actor-synthetic-uuid"
TENANT = "tenant-synthetic-1"
FIXED_CODE = "123456"


class FakeChallengeStore:
    """In-process analogue of the canonical shared security store."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float | None]] = {}
        self._lock = threading.RLock()

    def set(self, key: str, value: str, ex: int | None = None) -> None:
        with self._lock:
            self._data[key] = (str(value), time.monotonic() + ex if ex else None)

    def get(self, key: str) -> str | None:
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            if entry[1] is not None and time.monotonic() > entry[1]:
                self._data.pop(key, None)
                return None
            return entry[0]

    def set_if_absent(self, key: str, value: str, ex: int | None = None) -> bool:
        with self._lock:
            if key in self._data:
                return False
            self.set(key, value, ex=ex)
            return True

    def incr(self, key: str) -> int:
        with self._lock:
            current = int(self._data.get(key, ("0", None))[0])
            updated = current + 1
            self.set(key, str(updated))
            return updated

    def expire(self, key: str, seconds: int) -> None:
        with self._lock:
            entry = self._data.get(key)
            if entry is not None:
                self._data[key] = (entry[0], time.monotonic() + seconds)

    def delete(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)


class FakeQuery:
    def __init__(self, citizen: CitizenLifecycle) -> None:
        self._citizen = citizen

    def filter(self, *_args, **_kwargs) -> FakeQuery:
        return self

    def first(self) -> CitizenLifecycle:
        return self._citizen


class FakeDb:
    """Minimal session surface used by the OTP service (no real persistence)."""

    def __init__(self, citizen: CitizenLifecycle) -> None:
        self.citizen = citizen
        self.flushes = 0

    def query(self, _model) -> FakeQuery:
        return FakeQuery(self.citizen)

    def flush(self) -> None:
        self.flushes += 1


@pytest.fixture(autouse=True)
def audit_events(monkeypatch):
    """Capture canonical audit calls without touching the shared DB fixture."""
    events: list[dict] = []

    def _capture(_db, **kwargs):
        events.append(kwargs)

    monkeypatch.setattr("app.services.audit_service.log_action", _capture)
    return events


def _citizen(
    store,
    monkeypatch,
    *,
    citizen_id="C-WAVE04",
    clock=None,
    **service_kwargs,
):
    monkeypatch.setattr(
        "app.identity.lifecycle.services.secrets.randbelow",
        lambda _n: 123456,
    )
    citizen = CitizenLifecycle(
        citizen_id=citizen_id,
        person_id="P-WAVE04",
        status="registered",
        is_active=True,
    )
    db = FakeDb(citizen)
    svc = CitizenService(
        challenge_store=store,
        clock=clock,
        **service_kwargs,
    )
    return citizen, db, svc


async def test_send_and_verify_valid_otp_transitions_status(monkeypatch, caplog):
    store = FakeChallengeStore()
    citizen, db, svc = _citizen(store, monkeypatch)

    with caplog.at_level(logging.INFO):
        sent = await svc.send_otp(
            db,
            citizen.citizen_id,
            actor_id=ACTOR,
            tenant_id=TENANT,
        )
        sent_status = sent.citizen.status
        verified = await svc.verify_otp(
            db,
            citizen.citizen_id,
            code=FIXED_CODE,
            challenge_id=sent.challenge_id,
            actor_id=ACTOR,
            tenant_id=TENANT,
        )

    assert sent_status == "otp_sent"
    assert verified.status == "otp_verified"
    assert verified.otp_verified_at is not None
    assert FIXED_CODE not in caplog.text
    key = _otp_key(citizen.citizen_id, ACTOR, TENANT)
    assert store.get(key) is None
    assert store.get(f"{key}:consumed") == "1"


async def test_wrong_code_is_rejected_without_status_transition(monkeypatch):
    store = FakeChallengeStore()
    citizen, db, svc = _citizen(store, monkeypatch)
    sent = await svc.send_otp(
        db,
        citizen.citizen_id,
        actor_id=ACTOR,
        tenant_id=TENANT,
    )

    with pytest.raises(OtpChallengeError, match="Invalid OTP code"):
        await svc.verify_otp(
            db,
            citizen.citizen_id,
            code="000000",
            challenge_id=sent.challenge_id,
            actor_id=ACTOR,
            tenant_id=TENANT,
        )

    assert citizen.status == "otp_sent"
    assert citizen.otp_verified_at is None


async def test_expired_challenge_is_rejected_across_boundary(monkeypatch):
    store = FakeChallengeStore()
    current = {"now": datetime(2026, 11, 29, 23, 59, 0, tzinfo=UTC)}

    def clock() -> datetime:
        return current["now"]

    citizen, db, svc = _citizen(
        store,
        monkeypatch,
        citizen_id="C-EXPIRED",
        clock=clock,
        otp_ttl_seconds=60,
    )
    sent = await svc.send_otp(
        db,
        citizen.citizen_id,
        actor_id=ACTOR,
        tenant_id=TENANT,
    )
    current["now"] += timedelta(seconds=61)

    with pytest.raises(OtpChallengeError, match="expired"):
        await svc.verify_otp(
            db,
            citizen.citizen_id,
            code=FIXED_CODE,
            challenge_id=sent.challenge_id,
            actor_id=ACTOR,
            tenant_id=TENANT,
        )

    assert citizen.status == "otp_sent"
    assert citizen.otp_verified_at is None


async def test_replay_is_rejected_without_further_transition(monkeypatch):
    store = FakeChallengeStore()
    citizen, db, svc = _citizen(store, monkeypatch)
    sent = await svc.send_otp(
        db,
        citizen.citizen_id,
        actor_id=ACTOR,
        tenant_id=TENANT,
    )
    await svc.verify_otp(
        db,
        citizen.citizen_id,
        code=FIXED_CODE,
        challenge_id=sent.challenge_id,
        actor_id=ACTOR,
        tenant_id=TENANT,
    )
    verified_at = citizen.otp_verified_at

    with pytest.raises(OtpChallengeError, match="already been used"):
        await svc.verify_otp(
            db,
            citizen.citizen_id,
            code=FIXED_CODE,
            challenge_id=sent.challenge_id,
            actor_id=ACTOR,
            tenant_id=TENANT,
        )

    assert citizen.status == "otp_verified"
    assert citizen.otp_verified_at == verified_at


async def test_attempt_limit_is_enforced(monkeypatch):
    store = FakeChallengeStore()
    citizen, db, svc = _citizen(store, monkeypatch, max_otp_attempts=2)
    sent = await svc.send_otp(
        db,
        citizen.citizen_id,
        actor_id=ACTOR,
        tenant_id=TENANT,
    )

    for _ in range(2):
        with pytest.raises(OtpChallengeError, match="Invalid OTP code"):
            await svc.verify_otp(
                db,
                citizen.citizen_id,
                code="000000",
                challenge_id=sent.challenge_id,
                actor_id=ACTOR,
                tenant_id=TENANT,
            )
    with pytest.raises(OtpChallengeError, match="attempt limit"):
        await svc.verify_otp(
            db,
            citizen.citizen_id,
            code=FIXED_CODE,
            challenge_id=sent.challenge_id,
            actor_id=ACTOR,
            tenant_id=TENANT,
        )

    assert citizen.status == "otp_sent"
    assert citizen.otp_verified_at is None


async def test_send_rate_limit_is_enforced(monkeypatch):
    store = FakeChallengeStore()
    citizen, db, svc = _citizen(store, monkeypatch, otp_send_limit=2)

    await svc.send_otp(db, citizen.citizen_id, actor_id=ACTOR, tenant_id=TENANT)
    await svc.send_otp(db, citizen.citizen_id, actor_id=ACTOR, tenant_id=TENANT)
    with pytest.raises(OtpChallengeError, match="send rate limit"):
        await svc.send_otp(db, citizen.citizen_id, actor_id=ACTOR, tenant_id=TENANT)

    assert citizen.status == "otp_sent"
    assert citizen.otp_verified_at is None


async def test_cross_tenant_and_cross_actor_challenges_fail(monkeypatch):
    store = FakeChallengeStore()
    citizen, db, svc = _citizen(store, monkeypatch)
    sent = await svc.send_otp(
        db,
        citizen.citizen_id,
        actor_id=ACTOR,
        tenant_id=TENANT,
    )

    # A different actor/tenant derives a different namespace key, so the
    # challenge is absent there. Either fail-closed error is acceptable.
    with pytest.raises((OtpAuthorizationError, OtpChallengeError)):
        await svc.verify_otp(
            db,
            citizen.citizen_id,
            code=FIXED_CODE,
            challenge_id=sent.challenge_id,
            actor_id=ACTOR,
            tenant_id="tenant-other",
        )
    with pytest.raises((OtpAuthorizationError, OtpChallengeError)):
        await svc.verify_otp(
            db,
            citizen.citizen_id,
            code=FIXED_CODE,
            challenge_id=sent.challenge_id,
            actor_id="actor-other",
            tenant_id=TENANT,
        )

    assert citizen.status == "otp_sent"
    assert citizen.otp_verified_at is None


async def test_unauthorized_missing_actor_scope_fails_closed(monkeypatch):
    store = FakeChallengeStore()
    citizen, db, svc = _citizen(store, monkeypatch)
    sent = await svc.send_otp(
        db,
        citizen.citizen_id,
        actor_id=ACTOR,
        tenant_id=TENANT,
    )

    with pytest.raises(OtpAuthorizationError):
        await svc.verify_otp(
            db,
            citizen.citizen_id,
            code=FIXED_CODE,
            challenge_id=sent.challenge_id,
            actor_id=None,
            tenant_id=TENANT,
        )

    assert citizen.status == "otp_sent"
    assert citizen.otp_verified_at is None


async def test_malformed_code_and_challenge_id_rejected(monkeypatch):
    store = FakeChallengeStore()
    citizen, db, svc = _citizen(store, monkeypatch)
    sent = await svc.send_otp(
        db,
        citizen.citizen_id,
        actor_id=ACTOR,
        tenant_id=TENANT,
    )

    for bad_code, bad_challenge in (
        (None, sent.challenge_id),
        ("12ab34", sent.challenge_id),
        (FIXED_CODE, ""),
    ):
        with pytest.raises(OtpChallengeError):
            await svc.verify_otp(
                db,
                citizen.citizen_id,
                code=bad_code,
                challenge_id=bad_challenge,
                actor_id=ACTOR,
                tenant_id=TENANT,
            )

    assert citizen.status == "otp_sent"
    assert citizen.otp_verified_at is None


async def test_audit_records_success_without_code(monkeypatch, audit_events):
    store = FakeChallengeStore()
    citizen, db, svc = _citizen(store, monkeypatch)
    sent = await svc.send_otp(
        db,
        citizen.citizen_id,
        actor_id=ACTOR,
        tenant_id=TENANT,
    )
    await svc.verify_otp(
        db,
        citizen.citizen_id,
        code=FIXED_CODE,
        challenge_id=sent.challenge_id,
        actor_id=ACTOR,
        tenant_id=TENANT,
    )

    assert len(audit_events) == 2
    details = json.dumps([event["details"] for event in audit_events])
    assert FIXED_CODE not in details
    assert sent.challenge_id in details
