from __future__ import annotations

import json
import logging
from datetime import date

from app.core.legacy_bridge import SerialDeviceBridge
from app.services.governance.identity_governance import IdentityGovernanceService

SYNTHETIC_NAME = "Synthetic Patient Zulu"
SYNTHETIC_NID = "1234567890123"
SYNTHETIC_PASSPORT = "SYN-PASSPORT-987"
SYNTHETIC_VISA = "SYN-VISA-555"
SYNTHETIC_RESIDENCY = "SYN-RESIDENCY-321"
SYNTHETIC_CLINICAL = "GLUCOSE|SYNTH-PATIENT|9.9"


def test_legacy_stream_logs_metadata_only_and_returns_parsed_payload(caplog):
    bridge = SerialDeviceBridge("analyzer-alpha")
    with caplog.at_level(logging.INFO, logger="gula.legacy_bridge"):
        result = bridge.translate_raw_stream(SYNTHETIC_CLINICAL.encode())

    assert result["parameter"] == "GLUCOSE"
    assert result["value"] == "SYNTH-PATIENT"
    assert "GLUCOSE" not in caplog.text
    assert "SYNTH-PATIENT" not in caplog.text
    assert "[REDACTED]" in caplog.text
    assert "byte_length" in caplog.text


def test_legacy_stream_redacts_email_and_national_id_in_log(caplog):
    payload = b"PATIENT|synthetic.user@example.com|1234567890"
    bridge = SerialDeviceBridge("analyzer-beta")
    with caplog.at_level(logging.INFO, logger="gula.legacy_bridge"):
        bridge.translate_raw_stream(payload)

    assert "synthetic.user@example.com" not in caplog.text
    assert "1234567890" not in caplog.text
    assert "PATIENT" not in caplog.text


def test_legacy_translation_exception_does_not_echo_payload(caplog):
    class ExplodingBuffer:
        def decode(self, *_args, **_kwargs):
            raise ValueError("LEAKED-CLINICAL-PAYLOAD")

    bridge = SerialDeviceBridge("analyzer-gamma")
    with caplog.at_level(logging.ERROR, logger="gula.legacy_bridge"):
        result = bridge.translate_raw_stream(ExplodingBuffer())

    assert result == {}
    assert "LEAKED-CLINICAL-PAYLOAD" not in caplog.text
    assert "ValueError:" not in caplog.text
    assert "ValueError" in caplog.text


def test_identity_governance_registration_logs_are_redacted(caplog):
    svc = IdentityGovernanceService(nid_hmac_key="synthetic-key")
    with caplog.at_level(logging.INFO, logger="gula.identity.governance"):
        citizen = svc.register_citizen(
            full_name=SYNTHETIC_NAME,
            national_id=SYNTHETIC_NID,
        )
        svc.register_newborn(
            full_name="Newborn " + SYNTHETIC_NAME,
            date_of_birth=date(2026, 1, 1),
            gender="unknown",
            parent_national_id=SYNTHETIC_NID,
        )
        svc.register_foreigner(
            full_name="Foreign " + SYNTHETIC_NAME,
            passport_number=SYNTHETIC_PASSPORT,
            country_of_origin="SY",
            visa_number=SYNTHETIC_VISA,
        )
        svc.register_resident(
            full_name="Resident " + SYNTHETIC_NAME,
            residency_number=SYNTHETIC_RESIDENCY,
        )
        svc.register_visitor(
            full_name="Visitor " + SYNTHETIC_NAME,
            passport_number=SYNTHETIC_PASSPORT,
            visa_number=SYNTHETIC_VISA,
            country_of_origin="SY",
        )
        unknown = svc.register_unknown_patient(approximate_age=40)

    for secret in (
        SYNTHETIC_NAME,
        SYNTHETIC_NID,
        SYNTHETIC_PASSPORT,
        SYNTHETIC_VISA,
        SYNTHETIC_RESIDENCY,
        citizen.health_number,
        unknown.health_number,
    ):
        assert secret not in caplog.text
    assert caplog.text.count("[REDACTED]") >= 6


def test_governance_history_stores_hashes_not_document_numbers():
    svc = IdentityGovernanceService(nid_hmac_key="synthetic-key")
    foreigner = svc.register_foreigner(
        full_name="Foreign Synthetic",
        passport_number=SYNTHETIC_PASSPORT,
        country_of_origin="SY",
        visa_number=SYNTHETIC_VISA,
    )
    serialized = json.dumps(foreigner.history)

    assert SYNTHETIC_PASSPORT not in serialized
    assert SYNTHETIC_VISA not in serialized
    assert svc._hash_national_id(SYNTHETIC_PASSPORT) in serialized


def test_log_isolation_between_two_identity_services(caplog):
    first = IdentityGovernanceService(nid_hmac_key="synthetic-key")
    second = IdentityGovernanceService(nid_hmac_key="synthetic-key")

    with caplog.at_level(logging.INFO, logger="gula.identity.governance"):
        first_record = first.register_citizen("First Synthetic", "1111111111111")
        first_text = caplog.text
        caplog.clear()
        second_record = second.register_citizen("Second Synthetic", "2222222222222")
        second_text = caplog.text

    assert "Second Synthetic" not in first_text
    assert "First Synthetic" not in second_text
    assert first_record.health_number not in second_text
    assert second_record.health_number not in first_text
