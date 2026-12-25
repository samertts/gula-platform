from datetime import date

from app.services import patient_service


def test_patient_creation_audit_does_not_record_patient_pii(db, make_lab, monkeypatch):
    lab = make_lab()
    captured = {}

    def capture_audit(_db, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(patient_service, "log_action", capture_audit)
    monkeypatch.setattr(patient_service, "_resolve_mpi", lambda *args: (None, "not_matched"))

    response = patient_service.create_patient(
        db=db,
        lab_id=lab.id,
        user_id=1,
        user_role="lab_admin",
        full_name="Synthetic Sensitive Patient",
        phone="07701234567",
        birth_date=date(1990, 1, 1),
        gender="female",
    )

    assert response["message"] == "Patient created"
    assert captured["details"] == "Created patient record"
    assert "Synthetic Sensitive Patient" not in str(captured)
    assert "07701234567" not in str(captured)
