"""Wave 03 slice 3/8 — EHR.

Synthetic end-to-end encounter -> note -> diagnosis -> observation -> medical
record -> FHIR R4 round-trip evidence using canonical Health Core services.
Development evidence only; no production clinical claim.
"""

from __future__ import annotations

import pytest
from app.health_core.authorization import AuthorizationDenied, PolicyId, Principal
from app.health_core.clinical import ClinicalValidationError, Severity
from app.health_core.contracts.authorization import Role
from app.health_core.fhir import FhirR4Adapter

from tests.wave03_functional.support import (
    assert_authorization_audited,
    assert_tenant_scoped_events,
    facility_id,
    foreign_tenant,
    organization_id,
    principal_id,
    publish_domain_event,
    timestamp,
)


def test_ehr_synthetic_slice(authorized_context, wave03_tenant, wave03_event_bus) -> None:
    guard = authorized_context
    bus, received = wave03_event_bus

    patient = guard._clinical.identity.register_patient(tenant_id=wave03_tenant, label="wave03-ehr")
    clinician = Principal(
        principal_id=principal_id(),
        tenant_id=wave03_tenant,
        roles=frozenset({Role.VIEWER, Role.CLINICIAN, Role.LAB_TECHNICIAN}),
        organization_ids=frozenset({organization_id()}),
        facility_ids=frozenset({facility_id()}),
    ).with_patient_scope(patient.ref)

    encounter = guard.create_encounter(
        clinician,
        tenant_id=wave03_tenant,
        idempotency_key="SYN-ENC-W03-EHR-0001",
        patient_ref=patient.ref,
        practitioner_id=principal_id(),
        facility_id=facility_id(),
        reason="synthetic EHR consultation",
    )

    # Authorization: a viewer cannot add a note, and the denial occurs before
    # the clinical service writes anything.
    viewer = Principal(
        principal_id=principal_id(),
        tenant_id=wave03_tenant,
        roles=frozenset({Role.VIEWER}),
        organization_ids=frozenset({organization_id()}),
        facility_ids=frozenset({facility_id()}),
    ).with_patient_scope(patient.ref)
    with pytest.raises(AuthorizationDenied) as denied:
        guard.add_note(
            viewer,
            tenant_id=wave03_tenant,
            encounter_id=encounter.encounter_id,
            idempotency_key="SYN-NOT-W03-DENY",
            author_practitioner_id=principal_id(),
            text="synthetic denial probe",
        )
    assert denied.value.decision.policy_id is PolicyId.DENY_MISSING_PERMISSION
    assert (
        guard.open_medical_record(clinician, tenant_id=wave03_tenant, patient_ref=patient.ref).notes
        == ()
    )

    note = guard.add_note(
        clinician,
        tenant_id=wave03_tenant,
        encounter_id=encounter.encounter_id,
        idempotency_key="SYN-NOT-W03-0001",
        author_practitioner_id=principal_id(),
        text="Synthetic note for Wave 03 evidence",
    )
    diagnosis = guard.record_diagnosis(
        clinician,
        tenant_id=wave03_tenant,
        idempotency_key="SYN-DIA-W03-0001",
        patient_ref=patient.ref,
        encounter_id=encounter.encounter_id,
        code="J18.9",
        description="Synthetic pneumonia",
        severity=Severity.MODERATE,
    )
    observation = guard.record_observation(
        clinician,
        tenant_id=wave03_tenant,
        idempotency_key="SYN-OBS-W03-0001",
        patient_ref=patient.ref,
        encounter_id=encounter.encounter_id,
        code="8867-4",
        display="Heart rate",
        value=72.0,
        unit="bpm",
        recorded_at=timestamp(),
    )

    # Failure handling: malformed clinical codes fail domain validation and do
    # not add a second observation to the persisted medical record.
    with pytest.raises(ClinicalValidationError):
        guard.record_observation(
            clinician,
            tenant_id=wave03_tenant,
            idempotency_key="SYN-OBS-W03-INVALID",
            patient_ref=patient.ref,
            encounter_id=encounter.encounter_id,
            code="NOT-A-LOINC-CODE",
            display="Invalid synthetic observation",
            value=1.0,
            unit="bpm",
            recorded_at=timestamp(),
        )

    record = guard.open_medical_record(clinician, tenant_id=wave03_tenant, patient_ref=patient.ref)
    assert note in record.notes
    assert diagnosis in record.diagnoses
    assert observation in record.observations
    assert record.item_count == 4

    # FHIR round-trip through the synthetic adapter, using real service output.
    adapter = FhirR4Adapter()
    fhir_observation = adapter.serialize(observation)
    assert fhir_observation["resourceType"] == "Observation"
    assert adapter.deserialize(fhir_observation) == observation

    # Audit and event assertions.
    assert_authorization_audited(guard.engine, allow=True, deny=True)
    clinical_events = guard._clinical.event_history()
    event_types = {event.event_type for event in clinical_events}
    assert {
        "note.added",
        "diagnosis.recorded",
        "observation.recorded",
        "medical_record.opened",
    } <= event_types
    assert {event.tenant_id for event in clinical_events} == {wave03_tenant}

    observation_event = next(
        item for item in clinical_events if item.event_type == "observation.recorded"
    )
    bus_event = publish_domain_event(
        bus,
        source_event=observation_event,
        event_name="wave03.slice.completed",
        tenant_id=wave03_tenant,
        resource_id=observation.observation_id,
    )
    assert received == [bus_event]
    assert bus.store.get(bus_event.id) == bus_event

    # Tenant isolation: a foreign tenant principal is denied on the patient's
    # medical record, and no clinical event is emitted for that tenant.
    foreign_reader = Principal(
        principal_id="SYN-ACT-000000009999",
        tenant_id=foreign_tenant(),
        roles=frozenset({Role.VIEWER}),
    ).with_patient_scope(patient.ref)
    with pytest.raises(AuthorizationDenied) as foreign_denied:
        guard.open_medical_record(foreign_reader, tenant_id=wave03_tenant, patient_ref=patient.ref)
    assert foreign_denied.value.decision.policy_id is PolicyId.DENY_TENANT
    assert all(event.tenant_id != foreign_tenant() for event in clinical_events)
