from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta

from app._compat import UTC
from app.citizen_platform.identity import EmergencyQRService

HMAC_KEY = "synthetic-hmac-key-not-a-secret"
CITIZEN_A = "SYN-CITIZEN-A"
CITIZEN_B = "SYN-CITIZEN-B"


class FakeConsumptionStore:
    def __init__(self) -> None:
        self._data: dict[str, str] = {}
        self._lock = threading.Lock()

    def set_if_absent(self, key: str, value: str, ex: int | None = None) -> bool:
        with self._lock:
            if key in self._data:
                return False
            self._data[key] = value
            return True

    def get(self, key: str) -> str | None:
        return self._data.get(key)


class Clock:
    def __init__(self, value: datetime) -> None:
        self.now = value

    def __call__(self) -> datetime:
        return self.now


def _service(start=None, hours=24, store=None):
    clock = Clock(start or datetime(2026, 11, 29, 23, 30, tzinfo=UTC))
    return EmergencyQRService(
        HMAC_KEY,
        qr_expiry_hours=hours,
        consumption_store=store or FakeConsumptionStore(),
        clock=clock,
    ), clock


def test_issuance_and_verification_across_midnight_boundary():
    svc, clock = _service()
    qr = svc.generate_qr(CITIZEN_A)

    assert qr.expires_at == (clock.now + timedelta(hours=24)).isoformat()
    clock.now += timedelta(minutes=15)
    result = svc.verify_qr_token(qr.qr_id, qr.token)
    assert result == {"valid": True, "citizen_id": CITIZEN_A}


def test_expiry_is_parsed_not_lexically_compared_at_midnight():
    svc, clock = _service()
    qr = svc.generate_qr(CITIZEN_A)
    expiry = datetime.fromisoformat(qr.expires_at)

    clock.now = expiry - timedelta(seconds=1)
    assert svc.verify_qr_token(qr.qr_id, qr.token)["valid"] is True

    svc2, clock2 = _service()
    qr2 = svc2.generate_qr(CITIZEN_A)
    clock2.now = datetime.fromisoformat(qr2.expires_at)
    assert svc2.verify_qr_token(qr2.qr_id, qr2.token) == {
        "valid": False,
        "reason": "qr_expired",
    }


def test_token_tampering_is_rejected():
    svc, _clock = _service()
    qr = svc.generate_qr(CITIZEN_A)
    tampered = qr.token[:-1] + ("0" if qr.token[-1] != "0" else "1")

    assert svc.verify_qr_token(qr.qr_id, tampered) == {
        "valid": False,
        "reason": "signature_mismatch",
    }
    assert qr.active is True


def test_cross_citizen_token_rejection():
    svc, _clock = _service()
    first = svc.generate_qr(CITIZEN_A)
    second = svc.generate_qr(CITIZEN_B)

    assert svc.verify_qr_token(first.qr_id, second.token) == {
        "valid": False,
        "reason": "binding_mismatch",
    }
    assert svc.verify_qr_token(
        first.qr_id,
        first.token,
        expected_citizen_id=CITIZEN_B,
    ) == {"valid": False, "reason": "citizen_mismatch"}
    assert first.active is True


def test_single_use_replay_is_rejected():
    shared_store = FakeConsumptionStore()
    svc, _clock = _service(store=shared_store)
    qr = svc.generate_qr(CITIZEN_A)

    assert svc.verify_qr_token(qr.qr_id, qr.token)["valid"] is True
    assert svc.verify_qr_token(qr.qr_id, qr.token) == {
        "valid": False,
        "reason": "qr_replay",
    }


def test_deactivation_is_reachable_and_enforced():
    svc, _clock = _service()
    qr = svc.generate_qr(CITIZEN_A)

    assert svc.deactivate_qr(qr.qr_id) is True
    assert svc.verify_qr_token(qr.qr_id, qr.token) == {
        "valid": False,
        "reason": "qr_deactivated",
    }
    assert svc.deactivate_qr("SYN-NO-SUCH-QR") is False


def test_malformed_token_and_missing_qr_fail_closed(caplog):
    svc, _clock = _service()
    qr = svc.generate_qr(CITIZEN_A)

    with caplog.at_level(logging.WARNING, logger="gula.citizen.identity"):
        assert svc.verify_qr_token(qr.qr_id, "not-a-token")["valid"] is False
        assert svc.verify_qr_token("SYN-NO-SUCH-QR", qr.token) == {
            "valid": False,
            "reason": "qr_not_found",
        }

    assert CITIZEN_A not in caplog.text
    assert qr.token not in caplog.text


def test_invalid_expiry_hours_fails_closed():
    try:
        EmergencyQRService(HMAC_KEY, qr_expiry_hours=0)
    except ValueError:
        return
    raise AssertionError("qr_expiry_hours=0 must be rejected")
