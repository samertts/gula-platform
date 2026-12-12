"""Direct regression tests for the F-APP-004 offline-batch allowlist wiring.

``OfflineService.apply_batch`` must validate each change with the canonical
per-entity allowlist before assigning any value to an ORM instance.

The real NHDW models declare relationships to classes that are not registered
on the NHDW registry in this repository, so this test drives ``apply_batch``
through a minimal stand-in model. The validation boundary under test is the
offline service itself, which receives whatever ``_get_model_class`` resolves.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from app.database import Base
from app.nhdw.offline import OfflineChange, OfflineService, SyncBatch
from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

LAB_ID = 42
USER_ID = 7
DEVICE = "SYN-DEVICE"

_FakeBase = declarative_base()


class _FakeAdmission(_FakeBase):
    __tablename__ = "fapp004_fake_admissions"

    id = Column(String(26), primary_key=True)
    lab_id = Column(Integer, nullable=False)
    created_by = Column(Integer, nullable=True)
    updated_by = Column(Integer, nullable=True)
    patient_id = Column(Integer, nullable=True)
    hospital_id = Column(Integer, nullable=True)
    department_id = Column(Integer, nullable=True)
    admission_type = Column(String(20), nullable=True)
    notes = Column(Text, nullable=True)
    is_deleted = Column(Boolean, default=False, nullable=False)
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    def soft_delete(self) -> None:
        self.is_deleted = True
        self.deleted_at = datetime.now(UTC)


@pytest.fixture()
def db(monkeypatch: pytest.MonkeyPatch) -> Iterator[Session]:
    monkeypatch.setattr("app.nhdw.offline.log_action", lambda *a, **k: None)
    monkeypatch.setattr(
        "app.nhdw.offline._get_model_class",
        lambda entity_type: _FakeAdmission if entity_type == "nhdw_admissions" else None,
    )
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    _FakeBase.metadata.create_all(engine, tables=[_FakeAdmission.__table__])
    Base.metadata.create_all(engine, tables=[OfflineChange.__table__])
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _change(
    change_id: int = 1,
    *,
    data: dict[str, Any] | None = None,
    action: str = "upsert",
) -> OfflineChange:
    return OfflineChange(
        id=change_id,
        entity_type="nhdw_admissions",
        entity_id="SYNTHETIC0000000000000001",
        action=action,
        data=data,
        timestamp=datetime(2026, 12, 12, 10, 0, tzinfo=UTC),
        device_id=DEVICE,
    )


def _batch(*changes: OfflineChange) -> SyncBatch:
    return SyncBatch(changes=list(changes), device_id=DEVICE)


def _admission_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "patient_id": 1,
        "hospital_id": 2,
        "department_id": 3,
        "admission_type": "emergency",
    }
    payload.update(overrides)
    return payload


def test_allowlisted_upsert_applies_and_forces_server_tenant(db: Session) -> None:
    result = OfflineService.apply_batch(
        db, lab_id=LAB_ID, user_id=USER_ID, batch=_batch(_change(data=_admission_payload()))
    )
    assert result["applied"] == 1
    assert result["rejected"] == 0
    row = db.query(_FakeAdmission).one()
    assert row.lab_id == LAB_ID
    assert row.created_by == USER_ID
    assert row.patient_id == 1
    assert row.department_id == 3


@pytest.mark.parametrize(
    "forbidden",
    [
        {"lab_id": 999},
        {"created_by": 999},
        {"updated_at": "2026-01-01T00:00:00+00:00"},
        {"version": 99},
        {"uuid": "attacker"},
    ],
)
def test_server_managed_fields_are_rejected_before_assignment(
    db: Session, forbidden: dict[str, Any]
) -> None:
    result = OfflineService.apply_batch(
        db,
        lab_id=LAB_ID,
        user_id=USER_ID,
        batch=_batch(_change(data=_admission_payload(**forbidden))),
    )
    assert result["applied"] == 0
    assert result["rejected"] == 1
    assert db.query(_FakeAdmission).count() == 0


@pytest.mark.parametrize(
    "forbidden",
    [
        {"hospital": {"id": 2}},
        {"patient": {"id": 1}},
        {"_sa_instance_state": "x"},
        {"__dict__": {}},
    ],
)
def test_relationship_and_internal_attributes_are_rejected(
    db: Session, forbidden: dict[str, Any]
) -> None:
    result = OfflineService.apply_batch(
        db,
        lab_id=LAB_ID,
        user_id=USER_ID,
        batch=_batch(_change(data=_admission_payload(**forbidden))),
    )
    assert result["applied"] == 0
    assert result["rejected"] == 1


def test_unknown_and_cross_entity_fields_are_rejected(db: Session) -> None:
    for forbidden in ({"not_a_column": "x"}, {"transfer_date": "2026-01-01"}):
        result = OfflineService.apply_batch(
            db,
            lab_id=LAB_ID,
            user_id=USER_ID,
            batch=_batch(_change(data=_admission_payload(**forbidden))),
        )
        assert result["applied"] == 0
        assert result["rejected"] == 1
    assert db.query(_FakeAdmission).count() == 0


def test_unknown_entity_type_is_rejected(db: Session) -> None:
    change = _change(data=_admission_payload())
    change.entity_type = "nhdw_not_a_table"
    result = OfflineService.apply_batch(db, lab_id=LAB_ID, user_id=USER_ID, batch=_batch(change))
    assert result["applied"] == 0
    assert result["rejected"] == 1


def test_update_and_delete_only_touch_allowlisted_columns(db: Session) -> None:
    db.add(
        _FakeAdmission(
            id="SYNTHETIC0000000000000001",
            lab_id=LAB_ID,
            created_by=USER_ID,
            patient_id=1,
            hospital_id=2,
            department_id=3,
            admission_type="emergency",
            notes="original",
        )
    )
    db.flush()

    result = OfflineService.apply_batch(
        db,
        lab_id=LAB_ID,
        user_id=USER_ID,
        batch=_batch(_change(data={"notes": "updated"})),
    )
    assert result["applied"] == 1
    row = db.query(_FakeAdmission).one()
    assert row.notes == "updated"
    assert row.updated_by == USER_ID
    assert row.patient_id == 1

    result = OfflineService.apply_batch(
        db,
        lab_id=LAB_ID,
        user_id=USER_ID,
        batch=_batch(_change(change_id=2, action="delete", data=None)),
    )
    assert result["applied"] == 1
    assert row.is_deleted is True


def test_mixed_batch_applies_valid_and_reports_rejected(db: Session) -> None:
    result = OfflineService.apply_batch(
        db,
        lab_id=LAB_ID,
        user_id=USER_ID,
        batch=_batch(
            _change(change_id=1, data=_admission_payload()),
            _change(change_id=2, data=_admission_payload(lab_id=999)),
        ),
    )
    assert result["applied"] == 1
    assert result["rejected"] == 1
    row = db.query(_FakeAdmission).one()
    assert row.lab_id == LAB_ID


def test_every_allowlisted_field_is_a_real_orm_column() -> None:
    """Allowlists must not drift from the mapped NHDW models.

    A key accepted by the validator but absent from the mapper would raise a
    ``TypeError`` during ``model(**data)`` instead of a clean rejection, so the
    validator's field set is checked against the real mapped attributes.
    """
    from app.nhdw.offline import _get_model_class
    from app.nhdw.wave04_batch_schemas import ENTITY_ALLOWLISTS

    for entity_type, allowed in ENTITY_ALLOWLISTS.items():
        model = _get_model_class(entity_type)
        assert model is not None, entity_type
        assert getattr(model, "__module__", "").startswith("app.nhdw"), entity_type
        attributes = set(model.__mapper__.columns.keys())
        assert allowed <= attributes, (entity_type, sorted(allowed - attributes))
