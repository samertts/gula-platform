"""Wave 03 slice 1/8 — Platform Core.

Synthetic end-to-end evidence for authorization, persistence, append-only audit,
event delivery, offline replay and tenant isolation. This is development
evidence only: no production route, database, network or real identity is used.
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from app.health_core.authorization import AuthorizationDenied, PolicyId, Principal
from app.health_core.contracts.authorization import Role
from app.health_core.integration import ApplyStatus, OfflineOutbox, ReplayJournal, replay
from sqlalchemy import Column, Integer, String
from sqlalchemy.orm import declarative_base

from tests.wave03_functional.support import (
    InMemorySession,
    assert_authorization_audited,
    assert_tenant_scoped_events,
    facility_id,
    foreign_tenant,
    organization_id,
    principal_id,
    publish_domain_event,
)


def test_platform_core_synthetic_slice(authorized_context, wave03_tenant, wave03_event_bus) -> None:
    guard = authorized_context
    bus, received = wave03_event_bus

    patient = guard._clinical.identity.register_patient(
        tenant_id=wave03_tenant, label="wave03-platform-core"
    )
    owner = Principal(
        principal_id=principal_id(),
        tenant_id=wave03_tenant,
        roles=frozenset({Role.VIEWER, Role.CLINICIAN, Role.LAB_TECHNICIAN}),
        organization_ids=frozenset({organization_id()}),
        facility_ids=frozenset({facility_id()}),
    ).with_patient_scope(patient.ref)

    encounter = guard.create_encounter(
        owner,
        tenant_id=wave03_tenant,
        idempotency_key="SYN-ENC-W03-0001",
        patient_ref=patient.ref,
        practitioner_id=principal_id(),
        facility_id=facility_id(),
        reason="synthetic platform-core consultation",
    )

    # Authorization: a scoped read succeeds; an unscoped read is denied before
    # the wrapped clinical service is touched.
    assert (
        guard.get_encounter(owner, tenant_id=wave03_tenant, encounter_id=encounter.encounter_id)
        == encounter
    )
    unscoped_viewer = Principal(
        principal_id=principal_id(),
        tenant_id=wave03_tenant,
        roles=frozenset({Role.VIEWER}),
        organization_ids=frozenset({organization_id()}),
        facility_ids=frozenset({facility_id()}),
    )
    with pytest.raises(AuthorizationDenied) as denied:
        guard.get_encounter(
            unscoped_viewer,
            tenant_id=wave03_tenant,
            encounter_id=encounter.encounter_id,
        )
    assert denied.value.decision.policy_id is PolicyId.DENY_PATIENT_SCOPE

    # Tenant isolation: a foreign tenant principal is denied even with a patient
    # scope, because tenant equality is checked before any resource lookup.
    foreign_principal = Principal(
        principal_id="SYN-ACT-000000009999",
        tenant_id=foreign_tenant(),
        roles=frozenset({Role.VIEWER}),
    ).with_patient_scope(patient.ref)
    with pytest.raises(AuthorizationDenied) as foreign_denied:
        guard.get_encounter(
            foreign_principal,
            tenant_id=wave03_tenant,
            encounter_id=encounter.encounter_id,
        )
    assert foreign_denied.value.decision.policy_id is PolicyId.DENY_TENANT

    # Persistence: the guarded read returns the same frozen encounter from the
    # in-memory repository after all denials.
    assert (
        guard.get_encounter(owner, tenant_id=wave03_tenant, encounter_id=encounter.encounter_id)
        == encounter
    )

    # Audit assertion: every allow and deny is recorded in the append-only,
    # hash-chained authorization audit log.
    assert_authorization_audited(guard.engine, allow=True, deny=True)

    # Event delivery: a real Health Core domain event is bridged into the
    # canonical kernel bus and store; no synthetic event body is invented.
    clinical_event = next(
        item for item in guard._clinical.event_history() if item.event_type == "encounter.created"
    )
    event = publish_domain_event(
        bus,
        source_event=clinical_event,
        event_name="wave03.slice.completed",
        tenant_id=wave03_tenant,
        resource_id=encounter.encounter_id,
    )
    assert received == [event]
    assert bus.store.count() == 1
    assert_tenant_scoped_events(received, wave03_tenant)

    # The same domain event is also replayed through the synthetic offline
    # outbox and replay journal.
    outbox = OfflineOutbox()
    assert outbox.enqueue(clinical_event).sequence == 1
    journal = ReplayJournal()
    assert [decision.status for decision in replay(outbox, journal)] == [ApplyStatus.APPLIED]
    assert journal.applied_event_ids == frozenset({clinical_event.event_id})
    assert [decision.status for decision in replay(outbox, journal)] == [ApplyStatus.DUPLICATE]

    # Failure handling: a divergent event reusing the same version is rejected
    # and does not mutate the replay journal.
    divergent = replace(
        clinical_event,
        event_id="SYN-EVT-W03-PC-CONFLICT",
        payload={"divergent": True},
    )
    outbox.enqueue(divergent)
    conflict_decisions = replay(outbox, journal)
    assert conflict_decisions[-1].status is ApplyStatus.CONFLICT
    assert journal.applied_event_ids == frozenset({clinical_event.event_id})

    # Tenant isolation in replay: the same aggregate id in another synthetic
    # tenant has an independent version chain.
    foreign_event = replace(
        clinical_event,
        event_id="SYN-EVT-W03-PC-FOREIGN",
        tenant_id=foreign_tenant(),
    )
    foreign_journal = ReplayJournal()
    assert foreign_journal.apply(foreign_event).status is ApplyStatus.APPLIED
    assert journal.applied_event_ids.isdisjoint(foreign_journal.applied_event_ids)


_PersistenceBase = declarative_base()


class _FakePersistenceRow(_PersistenceBase):
    __tablename__ = "wave03_fake_persistence_rows"

    id = Column(String, primary_key=True)
    rank = Column(Integer, nullable=False)


def test_in_memory_persistence_fake_semantics() -> None:
    """Prove that the shared fake has real in-memory ordering/lock/commit rules.

    This is not database transaction evidence. It only shows that the fake does
    not silently ignore order_by, with_for_update, commit and rollback.
    """
    session = InMemorySession()
    row_a = _FakePersistenceRow(id="SYN-ROW-A", rank=2)
    session.add(row_a)
    session.flush()
    session.commit()
    assert session.commit_count == 1

    row_b = _FakePersistenceRow(id="SYN-ROW-B", rank=1)
    session.add(row_b)
    ordered = session.query(_FakePersistenceRow).order_by(_FakePersistenceRow.rank).all()
    assert [row.id for row in ordered] == [row_b.id, row_a.id]

    locked = session.query(_FakePersistenceRow).with_for_update().all()
    assert {id(row) for row in locked} == {id(row_a), id(row_b)}
    assert session.locked_ids == frozenset({id(row_a), id(row_b)})

    session.rollback()
    assert session.rollback_count == 1
    assert [row.id for row in session.query(_FakePersistenceRow).all()] == [row_a.id]
    assert session.locked_ids == frozenset()
