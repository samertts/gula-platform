"""Canonical MPI links and citizen-event emission on synthetic records only.

DB, lock and national-registry boundaries are IN_MEMORY_SIMULATION; the
identity decisions themselves are made by canonical MPI/citizen modules.
"""

from __future__ import annotations

from datetime import date

import pytest
from app.domain.exceptions import ConflictError
from app.models.canonical_patient import CanonicalPatient, CitizenLink, PatientLink
from app.models.patient import Gender, Patient
from app.national.repositories.citizen_repository import CitizenRepository
from app.national.services.citizen_service import CitizenService
from app.services.mpi.canonical_service import (
    find_or_create_canonical,
    get_canonical_by_citizen,
    get_canonical_by_patient,
    link_citizen,
    link_patient,
    merge_canonicals,
)
from app.services.mpi.models import Citizen

from .support import (
    CORRELATION_ID,
    LAB_FOREIGN,
    TENANT_FOREIGN,
    new_event_harness,
    new_fixtures,
    synthetic_nid_hash,
)


def patient(*, lab_id: int, seed: str) -> Patient:
    return Patient(
        id=int("9" + str(abs(hash(seed)) % 10**8)),
        lab_id=lab_id,
        national_id_hash=synthetic_nid_hash(seed),
        health_id=f"SYNH-{seed[:8]}",
        full_name=f"Synthetic Person {seed}",
        birth_date=date(2000, 1, 1),
        gender=Gender.female.value,
        phone="SYN-PHONE-0001",
        email=None,
    )


def citizen(*, seed: str) -> Citizen:
    return Citizen(
        id=int("8" + str(abs(hash(seed)) % 10**8)),
        citizen_ulid=f"SYNULID{abs(hash(seed)) % 10**12:012d}",
        nid_hash=synthetic_nid_hash(seed),
        nid_verified=True,
        name_canonical=f"Synthetic Citizen {seed}",
        name_blocking_key=f"SYN{seed[:8]}",
        birth_year=2000,
        birth_month=1,
        birth_day=1,
        gender="F",
        status="active",
    )


@pytest.mark.asyncio
async def test_find_or_create_is_idempotent_and_commit_is_explicit() -> None:
    fx = new_fixtures()
    row = patient(lab_id=fx.session.lab_ids[0], seed="mpi-create")
    fx.add("patient", row)

    first = find_or_create_canonical(fx.session, row)
    second = find_or_create_canonical(fx.session, row)

    assert first.id and first.id == second.id
    assert get_canonical_by_patient(fx.session, row.id) is second
    assert len(fx.session.query(CanonicalPatient).all()) == 1
    assert len(fx.session.query(PatientLink).all()) == 1
    assert fx.session.flush_count == 1  # second lookup is a read; no redundant write
    assert fx.session.commit_count == 0
    snapshot_before_commit = fx.session.snapshot()
    assert any(item["model"] == "CanonicalPatient" for item in snapshot_before_commit)
    fx.session.commit()
    assert fx.session.commit_count == 1
    assert fx.session.commit_snapshots[-1] == snapshot_before_commit


@pytest.mark.asyncio
async def test_mpi_tenant_boundary_and_duplicate_patient_are_enforced() -> None:
    primary = new_fixtures()
    foreign = new_fixtures(tenant_id=TENANT_FOREIGN, lab_id=LAB_FOREIGN)
    seed = "mpi-tenant"
    primary_row = patient(lab_id=primary.session.lab_ids[0], seed=seed)
    primary.add("patient", primary_row)
    foreign_row = patient(lab_id=foreign.session.lab_ids[0], seed=seed)
    foreign.add("patient", foreign_row)

    find_or_create_canonical(primary.session, primary_row)
    find_or_create_canonical(foreign.session, foreign_row)

    assert {item.tenant_id for item in primary.store.snapshot(TENANT_FOREIGN)} == set()
    assert primary.session.query(CanonicalPatient).count() == 1
    assert foreign.session.query(CanonicalPatient).count() == 1
    with pytest.raises(RuntimeError, match="duplicate PatientLink"):
        primary.session.add(PatientLink(patient_id=primary_row.id, canonical_id="SYN-OTHER"))


@pytest.mark.asyncio
async def test_conflicting_link_is_denied_and_rollback_is_recorded() -> None:
    fx = new_fixtures()
    row = patient(lab_id=fx.session.lab_ids[0], seed="mpi-conflict")
    fx.add("patient", row)
    canonical = find_or_create_canonical(fx.session, row)
    fx.session.commit()

    link_patient(fx.session, row.id, canonical.id, method="auto_create", confidence=1.0)
    with pytest.raises(ConflictError, match="different canonical"):
        link_patient(fx.session, row.id, "SYN-W04F-CANONICAL-9999")
    fx.session.rollback()

    assert fx.session.rollback_count == 1
    assert fx.session.query(PatientLink).count() == 1
    assert fx.session.locked_ids == frozenset()


@pytest.mark.asyncio
async def test_citizen_registration_emits_real_event_and_links_citizen() -> None:
    fx = new_fixtures()
    harness = new_event_harness()
    try:
        service = CitizenService(CitizenRepository(fx.session), db=fx.session)
        created = await service.register_citizen(
            {
                "national_id_hash": synthetic_nid_hash("citizen-register"),
                "first_name": "Synthetic",
                "last_name": "Citizen",
                "date_of_birth": date(2000, 1, 1),
                "gender": "F",
                "phone": "SYN-PHONE-0002",
                "correlation_id": CORRELATION_ID,
            }
        )
        emissions = harness.capture.by_name("national.citizen.created")
        assert len(emissions) == 1
        assert emissions[0].payload["citizen_id"] == created.id
        assert emissions[0].payload["correlation_id"] == CORRELATION_ID
        assert len(harness.capture.by_name("national.health_number.assigned")) == 1

        mpi_citizen = citizen(seed="mpi-link")
        fx.add("mpi_citizen", mpi_citizen)
        canonical = find_or_create_canonical(fx.session, mpi_citizen)
        link_citizen(
            fx.session,
            mpi_citizen.id,
            canonical.id,
            method="manual",
            confidence=1.0,
        )
        assert get_canonical_by_citizen(fx.session, mpi_citizen.id).id == canonical.id
        assert len(fx.session.query(CitizenLink).all()) == 1
    finally:
        harness.close()


@pytest.mark.asyncio
async def test_merge_preserves_one_survivor_and_counts_commit_semantics() -> None:
    fx = new_fixtures()
    first = patient(lab_id=fx.session.lab_ids[0], seed="merge-a")
    second = patient(lab_id=fx.session.lab_ids[0], seed="merge-b")
    fx.add("first", first)
    fx.add("second", second)
    canonical_a = find_or_create_canonical(fx.session, first)
    canonical_b = find_or_create_canonical(fx.session, second)
    canonical_a.id = "SYN-W04F-CANON-A"
    canonical_b.id = "SYN-W04F-CANON-B"
    fx.session.commit()

    survivor = merge_canonicals(fx.session, canonical_a.id, canonical_b.id)
    assert survivor is canonical_a
    assert canonical_b.full_name.endswith(f"(merged into {canonical_a.id})")
    assert canonical_b.is_verified is False
    assert fx.session.execute_count >= 2  # two canonical version updates
    assert fx.session.flush_count >= 2
    assert fx.session.commit_count == 1
    assert len(fx.session.locked_ids) >= 2  # explicit lock request was recorded
