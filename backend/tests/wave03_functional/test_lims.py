"""Wave 03 slice 2/8 — LIMS.

Synthetic end-to-end order -> specimen -> result -> verification evidence using
the canonical Health Core laboratory workflow, authorization guard, audit chain
and kernel event bus. No analyzer, database, network or real patient data.
"""

from __future__ import annotations

import pytest
from app.health_core.authorization import AuthorizationDenied, PolicyId, Principal
from app.health_core.common import InvalidStateTransitionError
from app.health_core.contracts.authorization import Role
from app.health_core.lab import SpecimenStatus, VerificationDecision

from tests.wave03_functional.support import (
    assert_authorization_audited,
    assert_tenant_scoped_events,
    facility_id,
    foreign_tenant,
    organization_id,
    principal_id,
    publish_domain_event,
)


def test_lims_synthetic_slice(authorized_context, wave03_tenant, wave03_event_bus) -> None:
    guard = authorized_context
    bus, received = wave03_event_bus

    patient = guard._clinical.identity.register_patient(
        tenant_id=wave03_tenant, label="wave03-lims"
    )
    lab_actor = Principal(
        principal_id=principal_id(),
        tenant_id=wave03_tenant,
        roles=frozenset({Role.VIEWER, Role.CLINICIAN, Role.LAB_TECHNICIAN}),
        organization_ids=frozenset({organization_id()}),
        facility_ids=frozenset({facility_id()}),
    ).with_patient_scope(patient.ref)

    order = guard.place_order(
        lab_actor,
        tenant_id=wave03_tenant,
        patient_ref=patient.ref,
        test_codes=("GLU",),
        idempotency_key="SYN-KEY-W03-LAB-0001",
        actor_id=principal_id(),
    )
    specimen = guard.register_specimen(
        lab_actor,
        tenant_id=wave03_tenant,
        order_id=order.order_id,
        barcode="SYN-BAR-W03-0001",
        actor_id=principal_id(),
    )
    assert specimen.status is SpecimenStatus.REGISTERED

    # Failure handling: an illegal lifecycle transition is rejected and leaves
    # the persisted specimen unchanged.
    with pytest.raises(InvalidStateTransitionError):
        guard.transition_specimen(
            lab_actor,
            tenant_id=wave03_tenant,
            specimen_id=specimen.specimen_id,
            to_status=SpecimenStatus.FINAL,
            actor_id=principal_id(),
        )
    assert (
        guard.get_specimen(
            lab_actor, tenant_id=wave03_tenant, specimen_id=specimen.specimen_id
        ).status
        is SpecimenStatus.REGISTERED
    )

    specimen = guard.transition_specimen(
        lab_actor,
        tenant_id=wave03_tenant,
        specimen_id=specimen.specimen_id,
        to_status=SpecimenStatus.COLLECTED,
        actor_id=principal_id(),
    )
    specimen = guard.transition_specimen(
        lab_actor,
        tenant_id=wave03_tenant,
        specimen_id=specimen.specimen_id,
        to_status=SpecimenStatus.RECEIVED,
        actor_id=principal_id(),
    )
    assert specimen.status is SpecimenStatus.RECEIVED

    result = guard.record_result(
        lab_actor,
        tenant_id=wave03_tenant,
        order_id=order.order_id,
        specimen_id=specimen.specimen_id,
        patient_ref=patient.ref,
        test_code="GLU",
        value=92.0,
        unit="mg/dL",
        idempotency_key="SYN-KEY-W03-LAB-0002",
        actor_id=principal_id(),
    )
    verification = guard.verify_result(
        lab_actor,
        tenant_id=wave03_tenant,
        result_id=result.result_id,
        reviewer_id=principal_id(),
        decision=VerificationDecision.VERIFIED,
        idempotency_key="SYN-KEY-W03-LAB-0003",
    )
    assert verification.status.value == "verified"

    # Authorization: a clinician without the lab-technician role cannot register
    # a specimen, and denial happens before repository mutation.
    clinician_only = Principal(
        principal_id=principal_id(),
        tenant_id=wave03_tenant,
        roles=frozenset({Role.VIEWER, Role.CLINICIAN}),
        organization_ids=frozenset({organization_id()}),
        facility_ids=frozenset({facility_id()}),
    ).with_patient_scope(patient.ref)
    denied_order = guard.place_order(
        lab_actor,
        tenant_id=wave03_tenant,
        patient_ref=patient.ref,
        test_codes=("GLU",),
        idempotency_key="SYN-KEY-W03-LAB-DENY",
        actor_id=principal_id(),
    )
    with pytest.raises(AuthorizationDenied) as denied:
        guard.register_specimen(
            clinician_only,
            tenant_id=wave03_tenant,
            order_id=denied_order.order_id,
            barcode="SYN-BAR-W03-DENY",
            actor_id=principal_id(),
        )
    assert denied.value.decision.policy_id is PolicyId.DENY_MISSING_PERMISSION
    assert guard.list_orders(lab_actor, tenant_id=wave03_tenant)[0].order_id == order.order_id

    # Persistence: every aggregate is retrievable through the guarded read path.
    assert guard.get_order(lab_actor, tenant_id=wave03_tenant, order_id=order.order_id) == order
    assert (
        guard.get_result(lab_actor, tenant_id=wave03_tenant, result_id=result.result_id) == result
    )
    assert (
        guard.get_verification(
            lab_actor, tenant_id=wave03_tenant, verification_id=verification.verification_id
        )
        == verification
    )

    # Audit assertion: all decisions, including the denial, form a valid chain.
    assert_authorization_audited(guard.engine, allow=True, deny=True)

    # Event delivery: domain events are immutable and tenant scoped; the kernel
    # bus receives the synthetic publication.
    lab_events = guard._lab.all_events(tenant_id=wave03_tenant)
    event_types = {event.event_type for event in lab_events}
    assert {"lab_order.placed", "result.recorded", "result.verified"} <= event_types
    assert {event.tenant_id for event in lab_events} == {wave03_tenant}
    assert guard._lab.provenance(tenant_id=wave03_tenant, aggregate_id=result.result_id)

    verified_event = next(item for item in lab_events if item.event_type == "result.verified")
    event = publish_domain_event(
        bus,
        source_event=verified_event,
        event_name="wave03.slice.completed",
        tenant_id=wave03_tenant,
        resource_id=result.result_id,
    )
    assert received == [event]
    assert_tenant_scoped_events(received, wave03_tenant)

    # Tenant isolation: a foreign tenant cannot read the tenant's order through
    # the same guarded service even after passing a coarse role check.
    foreign_reader = Principal(
        principal_id="SYN-ACT-000000009999",
        tenant_id=foreign_tenant(),
        roles=frozenset({Role.VIEWER, Role.LAB_TECHNICIAN}),
    ).with_patient_scope(patient.ref)
    with pytest.raises(AuthorizationDenied) as foreign_denied:
        guard.get_order(foreign_reader, tenant_id=wave03_tenant, order_id=order.order_id)
    assert foreign_denied.value.decision.policy_id is PolicyId.DENY_TENANT
    assert all(event.tenant_id != foreign_tenant() for event in lab_events)
