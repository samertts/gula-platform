from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from app.lims.models import ElectronicSignature, ReferenceRangeDef, ResultValidation, Specimen
from app.lims.services import ResultService
from app.lims.workflows import auto_validate_result
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


def _session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    ReferenceRangeDef.__table__.create(engine)
    return Session(engine)


def test_valid_reference_range_flags_critical_value_but_never_auto_validates() -> None:
    db = _session()
    db.add(
        ReferenceRangeDef(
            test_code="SYNTH",
            lab_id=7,
            instrument_id=11,
            method=None,
            unit="mmol/L",
            ref_range_low=3.5,
            ref_range_high=5.5,
            critical_high=7.0,
            is_active=True,
            is_deleted=False,
            effective_from=date.today() - timedelta(days=1),
        )
    )
    db.commit()

    result = auto_validate_result(
        db,
        7.5,
        "SYNTH",
        lab_id=7,
        instrument_id=11,
        unit="mmol/L",
    )

    assert result["range_found"] is True
    assert result["flags"] == ["high", "critical_high"]
    assert result["validation_status"] == "flagged"
    assert result["auto_validated"] is False
    db.close()


def test_reference_range_is_not_applied_to_wrong_unit_or_instrument() -> None:
    db = _session()
    db.add(
        ReferenceRangeDef(
            test_code="SYNTH",
            lab_id=7,
            instrument_id=11,
            method=None,
            unit="mmol/L",
            ref_range_low=3.5,
            ref_range_high=5.5,
            is_active=True,
            is_deleted=False,
        )
    )
    db.commit()

    wrong_unit = auto_validate_result(db, 99.0, "SYNTH", lab_id=7, instrument_id=11, unit="mg/dL")
    wrong_instrument = auto_validate_result(
        db, 99.0, "SYNTH", lab_id=7, instrument_id=12, unit="mmol/L"
    )

    assert wrong_unit["range_found"] is False
    assert wrong_unit["flags"] == []
    assert wrong_instrument["range_found"] is False
    assert wrong_instrument["flags"] == []
    assert wrong_unit["auto_validated"] is False
    assert wrong_instrument["auto_validated"] is False
    db.close()


def test_manual_validation_fails_closed_without_applicable_reference_range() -> None:
    class Query:
        def filter(self, *_args: object) -> Query:
            return self

        def with_for_update(self) -> Query:
            return self

        def first(self) -> SimpleNamespace:
            return SimpleNamespace(status="verified")

    class FakeDB:
        def query(self, *_args: object) -> Query:
            return Query()

    result = SimpleNamespace(
        validation_status="pending",
        specimen_id=31,
        lab_id=7,
        value_numeric=12.0,
        ref_range_low=None,
        ref_range_high=None,
        ref_range_text=None,
        is_critical=False,
        is_panic=False,
    )

    with pytest.raises(ValueError, match="reference range"):
        ResultService.validate_manually(
            FakeDB(), result, user_id=17, signature_data="test-signature"
        )


def test_reference_range_prefers_patient_specific_gender_and_age_range() -> None:
    db = _session()
    today = date.today()
    db.add_all(
        [
            ReferenceRangeDef(
                test_code="SYNTH",
                lab_id=7,
                instrument_id=11,
                method=None,
                unit="mmol/L",
                ref_range_low=1.0,
                ref_range_high=9.0,
                gender=None,
                age_min_days=None,
                age_max_days=None,
                is_active=True,
                is_deleted=False,
            ),
            ReferenceRangeDef(
                test_code="SYNTH",
                lab_id=7,
                instrument_id=11,
                method=None,
                unit="mmol/L",
                ref_range_low=3.5,
                ref_range_high=5.5,
                gender="M",
                age_min_days=0,
                age_max_days=365,
                is_active=True,
                is_deleted=False,
                effective_from=today - timedelta(days=1),
            ),
        ]
    )
    db.commit()

    selected = auto_validate_result(
        db,
        6.0,
        "SYNTH",
        patient_age_days=120,
        patient_gender="M",
        lab_id=7,
        instrument_id=11,
        unit="mmol/L",
    )

    assert selected["range_found"] is True
    assert selected["reference_range"]["low"] == 3.5
    assert selected["reference_range"]["high"] == 5.5
    assert selected["flags"] == ["high"]
    db.close()


def test_reference_range_with_year_bounds_matches_patient_age_in_days() -> None:
    db = _session()
    db.add(
        ReferenceRangeDef(
            test_code="SYNTH",
            lab_id=7,
            instrument_id=11,
            method=None,
            unit="mmol/L",
            ref_range_low=2.0,
            ref_range_high=8.0,
            gender=None,
            age_min_years=1.0,
            age_max_years=5.0,
            is_active=True,
            is_deleted=False,
        )
    )
    db.commit()

    selected = auto_validate_result(
        db,
        4.0,
        "SYNTH",
        patient_age_days=730,
        patient_gender="M",
        lab_id=7,
        instrument_id=11,
        unit="mmol/L",
    )

    assert selected["range_found"] is True
    assert selected["reference_range"]["low"] == 2.0
    assert selected["reference_range"]["high"] == 8.0
    db.close()


def test_critical_result_requires_separate_signed_acknowledgement_before_validation() -> None:
    class Query:
        def __init__(self, first_value):
            self.first_value = first_value

        def filter(self, *_args: object) -> Query:
            return self

        def with_for_update(self) -> Query:
            return self

        def order_by(self, *_args: object) -> Query:
            return self

        def first(self):
            return self.first_value

    class FakeDB:
        def query(self, model):
            if model is ResultValidation:
                return Query(None)
            return Query(SimpleNamespace(status="verified"))

    result = SimpleNamespace(
        id=91,
        validation_status="flagged",
        specimen_id=31,
        lab_id=7,
        value_numeric=12.0,
        ref_range_low=10.0,
        ref_range_high=11.0,
        ref_range_text=None,
        is_critical=True,
        is_panic=False,
    )

    with pytest.raises(ValueError, match="separate clinician"):
        ResultService.validate_manually(
            FakeDB(), result, user_id=17, signature_data="test-signature"
        )


def test_critical_acknowledgement_records_separate_clinician_and_signature(monkeypatch) -> None:
    # Import order is enforced by the changed-files Ruff gate.
    # The persisted acknowledgement is bound to a distinct clinician.
    # The test pins the audit and signature records for a separate clinician.
    from app.lims.models import ElectronicSignature

    monkeypatch.setattr("app.lims.services.log_action", lambda *_args, **_kwargs: None)

    class Query:
        def __init__(self, value):
            self.value = value

        def filter(self, *_args: object) -> Query:
            return self

        def order_by(self, *_args: object) -> Query:
            return self

        def first(self):
            return self.value

    class FakeDB:
        def __init__(self):
            self.validation_queries = 0
            self.added = []

        def query(self, model):
            if model is ResultValidation:
                self.validation_queries += 1
                return Query(object() if self.validation_queries == 1 else None)
            raise AssertionError(f"Unexpected query model: {model!r}")

        def add(self, value) -> None:
            self.added.append(value)

        def flush(self) -> None:
            pass

    db = FakeDB()
    result = SimpleNamespace(
        id=92,
        is_critical=True,
        is_panic=False,
        validation_status="flagged",
        created_by=17,
        lab_id=7,
        version=4,
        updated_by=None,
        updated_at=None,
    )

    acknowledged = ResultService.acknowledge_critical(
        db,
        result,
        user_id=29,
        notes="Reviewed and escalated to the treating clinician.",
        signature_hash="a" * 64,
    )

    validation = next(item for item in db.added if isinstance(item, ResultValidation))
    signature = next(item for item in db.added if isinstance(item, ElectronicSignature))
    assert acknowledged is result
    assert result.version == 5
    assert validation.action == "critical_acknowledged"
    assert validation.validated_by == 29
    assert validation.is_electronic_signature is True
    assert validation.signature_data == "a" * 64
    assert validation.notes == "Reviewed and escalated to the treating clinician."
    assert signature.signature_type == "critical_acknowledgement"
    assert signature.resource_type == "result"
    assert signature.resource_id == 92
    assert signature.user_id == 29


def test_critical_result_acknowledgement_requires_matching_non_revoked_signature() -> None:
    class Query:
        def __init__(self, value):
            self.value = value

        def filter(self, *_args: object) -> Query:
            return self

        def with_for_update(self) -> Query:
            return self

        def order_by(self, *_args: object) -> Query:
            return self

        def first(self):
            return self.value

    acknowledgement = SimpleNamespace(
        validated_by=29,
        signature_data="a" * 64,
    )

    class FakeDB:
        def query(self, model):
            if model is Specimen:
                return Query(SimpleNamespace(status="verified"))
            if model is ResultValidation:
                return Query(acknowledgement)
            if model is ElectronicSignature:
                return Query(None)
            raise AssertionError(f"Unexpected query model: {model!r}")

    result = SimpleNamespace(
        id=93,
        validation_status="flagged",
        specimen_id=32,
        lab_id=7,
        value_numeric=12.0,
        ref_range_low=10.0,
        ref_range_high=11.0,
        ref_range_text=None,
        is_critical=True,
        is_panic=False,
    )

    with pytest.raises(ValueError, match="signature record is missing"):
        ResultService.validate_manually(
            FakeDB(), result, user_id=17, signature_data="validation-signature"
        )


def test_critical_acknowledgement_cannot_be_replaced_by_second_clinician() -> None:
    class Query:
        def __init__(self, value):
            self.value = value

        def filter(self, *_args: object) -> Query:
            return self

        def order_by(self, *_args: object) -> Query:
            return self

        def first(self):
            return self.value

    existing_acknowledgement = SimpleNamespace(
        validated_by=29,
        signature_data="a" * 64,
    )

    class FakeDB:
        def __init__(self):
            self.validation_queries = 0

        def query(self, model):
            if model is not ResultValidation:
                raise AssertionError(f"Unexpected query model: {model!r}")
            self.validation_queries += 1
            if self.validation_queries == 1:
                return Query(object())
            return Query(existing_acknowledgement)

    result = SimpleNamespace(
        id=94,
        is_critical=True,
        is_panic=False,
        validation_status="flagged",
        created_by=17,
        lab_id=7,
        version=5,
        updated_by=None,
        updated_at=None,
    )

    with pytest.raises(ValueError, match="already been acknowledged by another clinician"):
        ResultService.acknowledge_critical(
            FakeDB(),
            result,
            user_id=31,
            notes="Second clinician attempted acknowledgement.",
            signature_hash="b" * 64,
        )


def test_critical_result_rejects_a_tampered_server_hmac() -> None:
    from datetime import datetime, timezone

    signed_at = datetime.now(timezone.utc)
    acknowledgement = SimpleNamespace(
        validated_by=29,
        signature_data="b" * 64,
        validated_at=signed_at,
        notes="Critical result reviewed and acknowledged.",
    )
    signature = SimpleNamespace(
        lab_id=7,
        user_id=29,
        signature_type="critical_acknowledgement",
        resource_type="result",
        resource_id=95,
        signature_hash="b" * 64,
        is_revoked=False,
        expires_at=None,
    )

    class Query:
        def __init__(self, value):
            self.value = value

        def filter(self, *_args: object) -> Query:
            return self

        def with_for_update(self) -> Query:
            return self

        def order_by(self, *_args: object) -> Query:
            return self

        def first(self):
            return self.value

    class FakeDB:
        def query(self, model):
            if model is Specimen:
                return Query(SimpleNamespace(status="verified"))
            if model is ResultValidation:
                return Query(acknowledgement)
            if model is ElectronicSignature:
                return Query(signature)
            raise AssertionError(f"Unexpected query model: {model!r}")

    result = SimpleNamespace(
        id=95,
        validation_status="flagged",
        specimen_id=33,
        lab_id=7,
        value_numeric=12.0,
        ref_range_low=10.0,
        ref_range_high=11.0,
        ref_range_text=None,
        is_critical=True,
        is_panic=False,
    )

    with pytest.raises(ValueError, match="HMAC verification failed"):
        ResultService.validate_manually(
            FakeDB(), result, user_id=17, signature_data="validation-signature"
        )


def test_critical_result_accepts_valid_server_hmac_with_matching_signature() -> None:
    import hashlib
    import hmac
    from datetime import datetime, timezone

    from app.config import AUDIT_ANCHOR_KEY

    signed_at = datetime.now(timezone.utc)
    notes = "Critical result reviewed and escalated."
    payload = "\\n".join(
        (
            "GULA-CRITICAL-ACK-V1",
            "7",
            "29",
            "96",
            signed_at.isoformat(),
            notes,
        ),
    )
    signature_hash = hmac.new(
        AUDIT_ANCHOR_KEY.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    acknowledgement = SimpleNamespace(
        validated_by=29,
        signature_data=signature_hash,
        validated_at=signed_at,
        notes=notes,
    )
    signature_record = SimpleNamespace(
        lab_id=7,
        user_id=29,
        signature_type="critical_acknowledgement",
        resource_type="result",
        resource_id=96,
        signature_hash=signature_hash,
        is_revoked=False,
        expires_at=None,
    )

    class Query:
        def __init__(self, value):
            self.value = value

        def filter(self, *_args: object) -> Query:
            return self

        def with_for_update(self) -> Query:
            return self

        def order_by(self, *_args: object) -> Query:
            return self

        def first(self):
            return self.value

    class FakeDB:
        def __init__(self):
            self.added = []

        def query(self, model):
            if model is Specimen:
                return Query(SimpleNamespace(status="verified"))
            if model is ResultValidation:
                return Query(acknowledgement)
            if model is ElectronicSignature:
                return Query(signature_record)
            raise AssertionError(f"Unexpected query model: {model!r}")

        def add(self, value) -> None:
            self.added.append(value)

        def flush(self) -> None:
            return None

    db = FakeDB()
    result = SimpleNamespace(
        id=96,
        validation_status="flagged",
        specimen_id=34,
        lab_id=7,
        value_numeric=12.0,
        ref_range_low=10.0,
        ref_range_high=11.0,
        ref_range_text=None,
        is_critical=True,
        is_panic=False,
        version=6,
        updated_by=None,
        updated_at=None,
    )

    validated = ResultService.validate_manually(
        db, result, user_id=17, signature_data="validator-signature"
    )

    assert validated.validation_status == "validated"
    assert validated.validated_by == 17
    assert result.version == 7
    assert any(
        isinstance(item, ResultValidation) and item.action == "manual_validated"
        for item in db.added
    )
