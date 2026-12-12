"""Wave 03 slice 4/8 — National identity / MPI.

Synthetic canonical-ID and MPI-evidence slice. It reuses the original Iraqi NID
policy: the gateway is NON_CRITICAL STUB local validation only, no government
verification is synthesized, and no duplicate citizen database is created.
Authorization is evaluated by the canonical AuthorizationService at the slice
boundary before protected domain operations. No network, official API, secret
or real government data is involved.
"""

from __future__ import annotations

from datetime import date

import pytest
from app.domain.exceptions import ConflictError
from app.gateways.mode import AdapterMode
from app.gateways.national_identity_gateway import NationalIdentityGateway
from app.models.canonical_patient import CanonicalPatient, CitizenLink
from app.national.domain.citizen import Citizen as NationalCitizen
from app.national.repositories.citizen_repository import CitizenRepository
from app.national.services.citizen_service import CitizenService
from app.services.identity import hash_national_id, nid_hash_candidates, normalize_national_id
from app.services.mpi.canonical_service import find_or_create_canonical, link_citizen
from app.services.mpi.matcher import Candidate, build_profile, score
from app.services.mpi.models import Citizen

from tests.wave03_functional.support import (
    PATIENT_CREATE,
    CanonicalAuthorizationDenied,
    SharedEventBridge,
    assert_canonical_auth_audited,
    assert_tenant_scoped_events,
    foreign_principal_id,
    patient_ref,
)


async def test_national_identity_mpi_synthetic_slice(
    canonical_authorization,
    in_memory_session,
    monkeypatch,
    wave03_tenant,
    wave03_event_bus,
) -> None:
    guard = canonical_authorization
    bus, received = wave03_event_bus
    monkeypatch.setattr("app.config.NID_HMAC_KEY", "SYN-WAVE03-NONSECRET-KEY")

    # Canonical authorization is enforced before the NID local-validation call.
    synthetic_citizen_id = "SYN-CIT-W03-000001"
    await guard.authorize(permission=PATIENT_CREATE, resource_id=synthetic_citizen_id)

    # Canonical normalization: Arabic-Indic digits and separators must produce
    # the same HMAC as the ASCII form. These digits are synthetic test data.
    submitted_nid = "١٢٣٤-٥٦٧٨٩٠١٢"
    normalized = normalize_national_id(submitted_nid)
    assert normalized == "123456789012"
    digest = hash_national_id(submitted_nid)
    assert digest == hash_national_id(normalized)
    assert nid_hash_candidates(submitted_nid)[0] == digest

    # Original NID policy: STUB local length validation only, NON_CRITICAL,
    # never an official government verification grant.
    gateway = NationalIdentityGateway()
    monkeypatch.setattr(gateway, "mode", AdapterMode.STUB)
    result = gateway.call(
        action="verify_national_id",
        fallback={"valid": False, "source": "fallback"},
        national_id=normalized,
    )
    assert result.trust_level.value == "non_critical"
    assert result.source == "api"
    assert result.data["source"] == "stub_local_validation"
    assert result.data["valid"] is True
    assert "MoI production credential" in result.data["message"]
    short_result = gateway.call(
        action="verify_national_id",
        fallback={"valid": False, "source": "fallback"},
        national_id="123",
    )
    assert short_result.data["valid"] is False

    # Canonical MPI: one synthetic citizen, one canonical record, one link.
    citizen = Citizen(
        id=1,
        citizen_ulid=synthetic_citizen_id,
        nid_hash=digest,
        nid_verified=False,
        name_canonical="synthetic citizen",
        name_blocking_key="SYNTHETICCITIZEN"[:20],
        birth_year=1990,
        gender="X",
        status="active",
        version=1,
    )
    in_memory_session.add(citizen)
    await guard.authorize(permission=PATIENT_CREATE, resource_id=citizen.citizen_ulid)
    canonical = find_or_create_canonical(in_memory_session, citizen)
    assert canonical.national_id_hash == digest
    assert canonical.source_system == "mpi"
    assert citizen.nid_verified is False
    assert find_or_create_canonical(in_memory_session, citizen) is canonical
    assert len([obj for obj in in_memory_session.objects if isinstance(obj, CanonicalPatient)]) == 1
    assert len([obj for obj in in_memory_session.objects if isinstance(obj, CitizenLink)]) == 1

    # Canonical matcher uses the hashed NID short-circuit; no name is invented.
    profile = build_profile(name="Synthetic Citizen", nid_hash=digest)
    candidate = Candidate(
        id=citizen.id,
        citizen_ulid=citizen.citizen_ulid,
        name_canonical=citizen.name_canonical,
        phone_last10=None,
        birth_year=citizen.birth_year,
        birth_month=citizen.birth_month,
        birth_day=citizen.birth_day,
        gender=citizen.gender,
        nid_hash=citizen.nid_hash,
        family_id_hash=None,
    )
    assert score(profile, candidate).method == "nid_exact"

    # Failure handling: conflicting canonical links fail closed.
    await guard.authorize(permission=PATIENT_CREATE, resource_id=f"{citizen.citizen_ulid}-CONFLICT")
    with pytest.raises(ConflictError):
        link_citizen(in_memory_session, citizen_id=citizen.id, canonical_id=999)

    # Canonical authorization negatives: unauthenticated and foreign-tenant
    # actors are denied by AuthorizationService before a protected call.
    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id="",
            permission=PATIENT_CREATE,
            resource_id="SYN-CIT-W03-UNAUTH",
        )
    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id=foreign_principal_id(),
            permission=PATIENT_CREATE,
            resource_id="SYN-CIT-W03-FOREIGN",
        )
    assert len([obj for obj in in_memory_session.objects if isinstance(obj, CanonicalPatient)]) == 1

    # Real shared-bus events emitted by CitizenService.register_citizen are
    # bridged into the captured canonical kernel bus and store.
    bridge = SharedEventBridge(bus, tenant_id=wave03_tenant, id_prefix="SYN-EVT-W03-NID")
    monkeypatch.setattr("app.national.services.citizen_service.events", bridge)
    citizen_service = CitizenService(CitizenRepository(in_memory_session), db=in_memory_session)
    registration = {
        "id": "SYN-NATCIT-W03-000001",
        "tenant_id": wave03_tenant,
        "first_name": "Synthetic",
        "last_name": "Citizen",
        "date_of_birth": date(1990, 1, 1),
        "gender": "unknown",
        "national_id_verified": False,
        "is_deleted": False,
        "version": 1,
    }
    await guard.authorize(permission=PATIENT_CREATE, resource_id=registration["id"])
    registered = await citizen_service.register_citizen(registration)
    assert registered.health_number.startswith("IQ")
    assert [event.name for event in received] == [
        "national.citizen.created",
        "national.health_number.assigned",
    ]
    assert bus.store.count() == 2
    assert_tenant_scoped_events(received, wave03_tenant)
    assert {event.data["citizen_id"] for event in received} == {registration["id"]}

    # Tenant isolation: a denied foreign actor emits no event and mutates no
    # citizen record through this slice.
    events_before_denial = len(received)
    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id=foreign_principal_id(),
            permission=PATIENT_CREATE,
            resource_id="SYN-NATCIT-W03-9999",
            tenant_id=wave03_tenant,
        )
    assert len(received) == events_before_denial
    assert [
        obj for obj in in_memory_session.objects if isinstance(obj, NationalCitizen)
    ].__len__() == 1

    # Audit and persistence assertions.
    assert_canonical_auth_audited(guard.audit, allow=True, deny=True)
    assert in_memory_session.commit_count >= 1
    assert patient_ref() == "SYN-PAT-000000000001"
