"""Real domain emission -> kernel delivery -> audit -> deterministic replay.

The emitted citizen events originate in canonical ``CitizenService``. The kernel
bus, inbox and recovery engine are canonical in-memory primitives; the dispatch
bridge is labelled test-local. Offline decisions come from canonical Health Core
replay primitives. No broker, database, device store or network is involved.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest
from app.identity.services.audit_service import AuditService
from app.national.repositories.citizen_repository import CitizenRepository
from app.national.services.citizen_service import CitizenService

from .adapters.audit_trace_probe import AuditTraceProbe
from .adapters.offline_replay_probe import (
    APPLIED,
    CONFLICT,
    DUPLICATE,
    OfflineReplayProbe,
)
from .support import (
    CORRELATION_ID,
    TENANT_FOREIGN,
    AuthorizationSessionStub,
    health_event,
    new_event_harness,
    new_fixtures,
    synthetic_nid_hash,
)


async def _register_citizen(fx: object, harness: object) -> str:
    service = CitizenService(CitizenRepository(fx.session), db=fx.session)  # type: ignore[attr-defined]
    created = await service.register_citizen(
        {
            "national_id_hash": synthetic_nid_hash("event-audit-citizen"),
            "first_name": "Synthetic",
            "last_name": "Event",
            "date_of_birth": date(2000, 1, 1),
            "gender": "F",
            "correlation_id": CORRELATION_ID,
        }
    )
    return str(created.id)


@pytest.mark.asyncio
async def test_citizen_emissions_are_captured_and_bridged_to_kernel_bus() -> None:
    fx = new_fixtures()
    harness = new_event_harness()
    try:
        citizen_id = await _register_citizen(fx, harness)
        created = harness.capture.by_name("national.citizen.created")
        assigned = harness.capture.by_name("national.health_number.assigned")
        assert len(created) == 1 and len(assigned) == 1
        assert created[0].payload["citizen_id"] == citizen_id
        assert created[0].payload["correlation_id"] == CORRELATION_ID

        kernel_event = harness.kernel.bridge(created[0], tenant_id=fx.session.tenant_id)
        assert kernel_event.source == "tests.wave04_workstream_f.domain_bridge"
        assert kernel_event.correlation_id == CORRELATION_ID
        harness.kernel.assert_delivered(
            name="national.citizen.created", tenant_id=fx.session.tenant_id
        )
        harness.kernel.assert_tenant_scoped(fx.session.tenant_id)
        assert harness.kernel.bus.store.count() == 1
    finally:
        harness.close()


@pytest.mark.asyncio
async def test_dedup_absence_and_tenant_assertions_are_real() -> None:
    fx = new_fixtures()
    harness = new_event_harness()
    try:
        harness.kernel.assert_no_events()
        await _register_citizen(fx, harness)
        emission = harness.capture.by_name("national.citizen.created")[0]
        event = harness.kernel.bridge(emission, tenant_id=fx.session.tenant_id)

        effects: list[str] = []
        harness.kernel.assert_duplicate_suppressed(
            event, lambda delivered: effects.append(delivered.id)
        )
        assert effects == [event.id]
        with pytest.raises(AssertionError, match="tenant"):
            harness.kernel.assert_tenant_scoped(TENANT_FOREIGN)
    finally:
        harness.close()


@pytest.mark.asyncio
async def test_audit_reference_correlates_domain_event() -> None:
    fx = new_fixtures()
    harness = new_event_harness()
    try:
        await _register_citizen(fx, harness)
        emission = harness.capture.by_name("national.citizen.created")[0]
        event = harness.kernel.bridge(emission, tenant_id=fx.session.tenant_id)

        store = AuthorizationSessionStub()
        entry = await AuditService(store).record_event(
            action="authz.citizen_event.delivered",
            actor_id="SYN-W04F-ACTOR",
            target_type="Citizen",
            target_id=str(emission.payload["citizen_id"]),
            metadata={
                "correlation_id": CORRELATION_ID,
                "event_id": event.id,
                "tenant_id": fx.session.tenant_id,
            },
        )
        assert entry.id
        assert store.flush_count == 1
        assert entry.extra_data["correlation_id"] == CORRELATION_ID
        assert entry.extra_data["event_id"] == event.id
        assert entry.previous_hash is None

        trace = AuditTraceProbe()
        trace.record(
            action="kernel.event.delivered",
            resource_type="Citizen",
            resource_id=str(emission.payload["citizen_id"]),
            details=f"correlation={CORRELATION_ID};event_id={event.id}",
        )
        trace.note_identity_reference(entry.id)
        assert trace.verify() is True
        trace.assert_correlation(CORRELATION_ID)
        trace.assert_identity_reference(store.audit_entries)
    finally:
        harness.close()


@pytest.mark.asyncio
async def test_recovery_job_recovers_after_one_synthetic_handler_failure() -> None:
    fx = new_fixtures()
    harness = new_event_harness()
    try:
        await _register_citizen(fx, harness)
        emission = harness.capture.by_name("national.citizen.created")[0]
        event = harness.kernel.bridge(emission, tenant_id=fx.session.tenant_id)
        attempts = 0
        applied: list[str] = []

        def recovering_handler(replayed: object, _job: object) -> None:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise RuntimeError("SYN-W04F transient handler failure")
            applied.append(str(replayed.id))  # type: ignore[attr-defined]

        harness.kernel.recovery.register_handler("national.citizen.created", recovering_handler)
        job = harness.kernel.recovery.create_job(
            source="tests.wave04_workstream_f.capture",
            target="in_memory_kernel_bus",
            events=[event],
        )
        completed = await harness.kernel.recovery.execute_job(job.id)

        assert completed.status == "completed"
        assert completed.succeeded == 1 and completed.failed == 0
        assert attempts == 2
        assert applied == [event.id]
    finally:
        harness.close()


def test_offline_replay_applied_duplicate_conflict_and_tenant_isolation() -> None:
    probe = OfflineReplayProbe("SYN-W04F-0001")
    first = health_event("synthetic.result.created", version=1)
    second = health_event("synthetic.result.validated", version=2)
    duplicate = replace(first)
    stale = health_event("synthetic.result.stale", version=1)
    gapped = health_event("synthetic.result.gapped", version=4)

    assert probe.apply(first).status is APPLIED
    assert probe.apply(second).status is APPLIED
    assert probe.apply(duplicate).status is DUPLICATE
    assert probe.apply(stale).status is CONFLICT
    assert probe.apply(gapped).status is CONFLICT
    probe.assert_statuses(APPLIED, APPLIED, DUPLICATE, CONFLICT, CONFLICT)
    probe.assert_tenant_isolation()
    probe.assert_version(first, 2)
    probe.assert_enqueued_once(first)
    probe.assert_event_id_reuse_rejected(
        first,
        health_event("synthetic.result.changed", version=1).__class__(
            **{
                **first.to_dict(),
                "event_type": "synthetic.result.changed",
            }
        ),
    )

    foreign = health_event("synthetic.result.foreign", tenant_id=TENANT_FOREIGN, version=1)
    with pytest.raises(Exception, match="different tenant"):
        probe.enqueue(foreign)
    probe.assert_tenant_isolation()
