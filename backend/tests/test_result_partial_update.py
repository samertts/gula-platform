from __future__ import annotations

from app.models.lab_order import LabOrder
from app.models.lab_result import LabResult
from app.models.patient import Patient
from app.services import order_service


def _make_result(db, make_lab, doctor_user_id=None, order_status="completed"):
    lab = make_lab()
    patient = Patient(lab_id=lab.id, full_name="Synthetic Test Patient", phone="07700000000")
    db.add(patient)
    db.flush()
    order = LabOrder(
        patient_id=patient.id,
        lab_id=lab.id,
        status=order_status,
        doctor_user_id=doctor_user_id,
        version=1,
    )
    db.add(order)
    db.flush()
    result = LabResult(
        order_id=order.id,
        test_name="Hemoglobin",
        value=13.0,
        value_text="13.0",
        unit="g/dL",
        normal_range_low=12.0,
        normal_range_high=16.0,
        flag="normal",
        version=1,
    )
    db.add(result)
    db.flush()
    return lab, result


def test_partial_result_update_preserves_omitted_fields(db, make_lab, monkeypatch):
    monkeypatch.setattr(order_service, "log_action", lambda *args, **kwargs: None)
    lab, result = _make_result(db, make_lab)

    response = order_service.update_result(
        db=db,
        result_id=result.id,
        lab_id=lab.id,
        user_id=1,
        user_role="technician",
        expected_version=1,
        value=14.0,
        provided_fields={"value"},
    )

    updated = db.query(LabResult).filter(LabResult.id == result.id).one()
    assert response["version"] == 2
    assert updated.value == 14.0
    assert updated.value_text == "13.0"
    assert updated.unit == "g/dL"
    assert updated.normal_range_low == 12.0
    assert updated.normal_range_high == 16.0
    assert updated.flag == "normal"


def test_partial_result_update_can_explicitly_clear_nullable_field(db, make_lab, monkeypatch):
    monkeypatch.setattr(order_service, "log_action", lambda *args, **kwargs: None)
    lab, result = _make_result(db, make_lab)

    response = order_service.update_result(
        db=db,
        result_id=result.id,
        lab_id=lab.id,
        user_id=1,
        user_role="technician",
        expected_version=1,
        value_text=None,
        provided_fields={"value_text"},
    )

    updated = db.query(LabResult).filter(LabResult.id == result.id).one()
    assert response["version"] == 2
    assert updated.value == 13.0
    assert updated.value_text is None
    assert updated.unit == "g/dL"
    assert updated.normal_range_low == 12.0
    assert updated.normal_range_high == 16.0
    assert updated.flag == "normal"


def test_result_update_rejects_empty_patch_without_incrementing_version(db, make_lab, monkeypatch):
    monkeypatch.setattr(order_service, "log_action", lambda *args, **kwargs: None)
    lab, result = _make_result(db, make_lab)

    response = order_service.update_result(
        db=db,
        result_id=result.id,
        lab_id=lab.id,
        user_id=1,
        user_role="technician",
        expected_version=1,
        provided_fields=set(),
    )

    updated = db.query(LabResult).filter(LabResult.id == result.id).one()
    assert response["status_code"] == 400
    assert updated.version == 1
    assert updated.value == 13.0


def test_doctor_can_only_update_assigned_order(db, make_lab, make_lab_user, monkeypatch):
    monkeypatch.setattr(order_service, "log_action", lambda *args, **kwargs: None)
    lab = make_lab()
    assigned_doctor = make_lab_user(lab_id=lab.id, role="doctor")
    other_doctor = make_lab_user(lab_id=lab.id, role="doctor")
    patient = Patient(lab_id=lab.id, full_name="Synthetic Test Patient", phone="07700000001")
    db.add(patient)
    db.flush()
    order = LabOrder(
        patient_id=patient.id,
        lab_id=lab.id,
        doctor_user_id=assigned_doctor.id,
        status="completed",
        version=1,
    )
    db.add(order)
    db.flush()
    result = LabResult(
        order_id=order.id,
        test_name="Hemoglobin",
        value=13.0,
        value_text="13.0",
        unit="g/dL",
        normal_range_low=12.0,
        normal_range_high=16.0,
        flag="normal",
        version=1,
    )
    db.add(result)
    db.flush()

    denied = order_service.update_result(
        db=db,
        result_id=result.id,
        lab_id=lab.id,
        user_id=other_doctor.id,
        user_role="doctor",
        expected_version=1,
        value=15.0,
        provided_fields={"value"},
    )
    assert denied["status_code"] == 404

    allowed = order_service.update_result(
        db=db,
        result_id=result.id,
        lab_id=lab.id,
        user_id=assigned_doctor.id,
        user_role="doctor",
        expected_version=1,
        value=14.0,
        provided_fields={"value"},
    )
    assert allowed["version"] == 2
    updated = db.query(LabResult).filter(LabResult.id == result.id).one()
    assert updated.value == 14.0


def test_cancelled_order_results_are_immutable(db, make_lab, monkeypatch):
    monkeypatch.setattr(order_service, "log_action", lambda *args, **kwargs: None)
    lab, result = _make_result(db, make_lab, order_status="cancelled")
    result_id = result.id
    lab_id = lab.id
    db.commit()

    response = order_service.update_result(
        db=db,
        result_id=result_id,
        lab_id=lab_id,
        user_id=1,
        user_role="technician",
        expected_version=1,
        value=14.0,
        provided_fields={"value"},
    )

    updated = db.query(LabResult).filter(LabResult.id == result_id).one()
    assert response["status_code"] == 409
    assert updated.value == 13.0
    assert updated.version == 1
