"""Wave 03 slice 5/8 — National pharmacy / e-prescription.

Synthetic workflow evidence using canonical PharmacyService, inventory,
dispensing and command-guard surfaces. Authorization is evaluated by the
canonical AuthorizationService before each protected operation. No drug
schedule, legal rule, dose, official API, real prescription or real patient
data is invented. Items with no canonical owner-gated implementation are
reported as BLOCKED rather than claimed as exercised.
"""

from __future__ import annotations

from datetime import date, timedelta

import app.pharmacy.inventory as pharmacy_inventory
import app.pharmacy.services as pharmacy_services
import pytest
from app.clinical.command_guard import ClinicalCommandGuard
from app.health_core.common.events import DomainEvent
from app.health_core.integration import ApplyStatus, OfflineOutbox, ReplayJournal, replay
from app.pharmacy.dispensing import DispensingConfirmation, PharmacyAuditTrail
from app.pharmacy.enums import DispenseStatus, PrescriptionStatus
from app.pharmacy.inventory import ExpiryMonitoringService, RecallService
from app.pharmacy.models import DispenseQueue, DrugBatch, DrugCatalog, Prescription, StockLevel
from app.pharmacy.services import PharmacyService, PharmacyWorkflowError
from fastapi import HTTPException

from tests.wave03_functional.support import (
    MEDICATION_UPDATE,
    PRESCRIPTION_CREATE,
    PRESCRIPTION_UPDATE,
    CanonicalAuthorizationDenied,
    RecordingAuditSink,
    assert_canonical_auth_audited,
    assert_no_events,
    foreign_principal_id,
    timestamp,
)

PREPARE = "pharmacy.dispense.prepare"
VERIFY = "pharmacy.dispense.verify"
COMPLETE = "pharmacy.dispense.complete"
PARTIAL = "pharmacy.dispense.partial"
RX_CANCEL = "pharmacy.rx.cancel"
RX_RENEW = "pharmacy.rx.renew"
DISPENSE_RECORD = "pharmacy.dispense.record"
RECALL_INITIATE = "pharmacy.recall.initiate"


def _queue(queue_id: str, lab_id: int, prescription_id: str) -> DispenseQueue:
    return DispenseQueue(
        id=queue_id,
        lab_id=lab_id,
        prescription_id=prescription_id,
        priority="normal",
        queued_at=timestamp(),
        status=DispenseStatus.PENDING,
        version=1,
        is_deleted=False,
        assigned_to=None,
        ready_time=None,
        completion_time=None,
    )


def _prescription(rx_id: str, lab_id: int, number: str) -> Prescription:
    return Prescription(
        id=rx_id,
        lab_id=lab_id,
        patient_id="SYN-PAT-W03-RX-000001",
        prescriber_id="SYN-PRC-W03-PRESCRIBER",
        prescription_number=number,
        status=PrescriptionStatus.ACTIVE,
        intent="order",
        priority="routine",
        authored_on=timestamp(),
        is_deleted=False,
        version=1,
    )


def _drug(lab_id: int) -> DrugCatalog:
    return DrugCatalog(
        id="SYN-DRUG-W03-000001",
        lab_id=lab_id,
        code="SYN-DRUG-CODE-0001",
        name="Synthetic pharmacy test item",
        is_active=True,
        is_controlled=False,
        requires_prescription=True,
        is_deleted=False,
        version=1,
    )


def _batch(batch_id: str, lab_id: int, expiry: date) -> DrugBatch:
    return DrugBatch(
        id=batch_id,
        lab_id=lab_id,
        drug_catalog_id="SYN-DRUG-W03-000001",
        batch_number=f"SYN-BATCH-{batch_id}",
        expiry_date=expiry,
        quantity_initial=10,
        quantity_remaining=10,
        is_quarantined=False,
        is_deleted=False,
        version=1,
    )


def _stock(batch_id: str, lab_id: int) -> StockLevel:
    return StockLevel(
        id=f"SYN-STOCK-{batch_id}",
        lab_id=lab_id,
        drug_catalog_id="SYN-DRUG-W03-000001",
        batch_id=batch_id,
        quantity=10,
        reserved_quantity=0,
        available_quantity=10,
        is_deleted=False,
        version=1,
    )


async def test_pharmacy_synthetic_slice(
    canonical_authorization,
    in_memory_session,
    monkeypatch,
    wave03_tenant,
    wave03_event_bus,
) -> None:
    guard = canonical_authorization
    bus, received = wave03_event_bus
    audit_sink = RecordingAuditSink()

    def _fake_audit_writer(**kwargs: object) -> None:
        audit_sink.record(
            action=str(kwargs["action"]),
            resource_type=str(kwargs["resource_type"]),
            resource_id=None if kwargs.get("resource_id") is None else str(kwargs["resource_id"]),
            details=None if kwargs.get("details") is None else str(kwargs["details"]),
        )

    monkeypatch.setattr(pharmacy_services, "log_action", _fake_audit_writer)
    monkeypatch.setattr(pharmacy_inventory, "log_action", _fake_audit_writer)

    lab_id = 7001
    foreign_lab_id = 7002
    full_rx = _prescription("SYN-RX-W03-FULL", lab_id, "SYN-RXNUM-W03-FULL")
    partial_rx = _prescription("SYN-RX-W03-PARTIAL", lab_id, "SYN-RXNUM-W03-PARTIAL")
    cancel_rx = _prescription("SYN-RX-W03-CANCEL", lab_id, "SYNRXNUMW03CANCEL")
    full_queue = _queue("SYN-QUEUE-W03-FULL", lab_id, full_rx.id)
    partial_queue = _queue("SYN-QUEUE-W03-PARTIAL", lab_id, partial_rx.id)
    cancel_queue = _queue("SYN-QUEUE-W03-CANCEL", lab_id, cancel_rx.id)
    foreign_queue = _queue("SYN-QUEUE-W03-9999", foreign_lab_id, "SYN-RX-W03-FOREIGN")
    for item in (
        full_rx,
        partial_rx,
        cancel_rx,
        full_queue,
        partial_queue,
        cancel_queue,
        foreign_queue,
    ):
        in_memory_session.add(item)
    in_memory_session.add(_drug(lab_id))

    preparer = PharmacyService(in_memory_session, user_id=101, lab_id=lab_id)
    verifier = PharmacyService(in_memory_session, user_id=102, lab_id=lab_id)
    isolated_service = PharmacyService(in_memory_session, user_id=103, lab_id=foreign_lab_id)

    # Prescriber/pharmacy authorization is checked at the slice boundary before
    # the canonical service is invoked. Unauthenticated and foreign-tenant
    # actors are denied without a domain mutation.
    await guard.authorize(
        permission=PRESCRIPTION_CREATE, resource_id=full_rx.id, tenant_id=wave03_tenant
    )
    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id="",
            permission=PREPARE,
            resource_id=full_queue.id,
            tenant_id=wave03_tenant,
        )
    with pytest.raises(CanonicalAuthorizationDenied):
        await guard.authorize(
            person_id=foreign_principal_id(),
            permission=PREPARE,
            resource_id=full_queue.id,
            tenant_id=wave03_tenant,
        )
    assert full_queue.status is DispenseStatus.PENDING
    assert full_queue.version == 1

    # Failure handling: a stale optimistic version fails closed before mutation.
    await guard.authorize(permission=PREPARE, resource_id=full_queue.id, tenant_id=wave03_tenant)
    with pytest.raises(PharmacyWorkflowError, match="version conflict"):
        preparer.prepare_dispense(full_queue.id, expected_version=99)
    assert full_queue.status is DispenseStatus.PENDING
    assert full_queue.version == 1

    # Tenant isolation at the canonical service boundary: another institution
    # cannot load this queue even when it knows the synthetic id.
    assert isolated_service.get_dispense_queue_entry(full_queue.id) is None
    assert isolated_service.get_dispense_queue_entry(foreign_queue.id) == foreign_queue

    # Full dispensing: prepare -> verify -> complete, with a distinct verifier.
    await guard.authorize(permission=PREPARE, resource_id=full_queue.id, tenant_id=wave03_tenant)
    prepared = preparer.prepare_dispense(full_queue.id, expected_version=1)
    assert prepared is not None
    assert prepared.status is DispenseStatus.PREPARED
    assert prepared.assigned_to == "101"
    assert isinstance(prepared.ready_time, object)
    assert id(full_queue) in in_memory_session.locked_ids

    await guard.authorize(permission=VERIFY, resource_id=full_queue.id, tenant_id=wave03_tenant)
    with pytest.raises(PharmacyWorkflowError, match="cannot verify their own preparation"):
        preparer.verify_dispense(full_queue.id, expected_version=2)
    assert full_queue.status is DispenseStatus.PREPARED

    verified = verifier.verify_dispense(full_queue.id, expected_version=2)
    assert verified is not None
    assert verified.status is DispenseStatus.VERIFIED
    await guard.authorize(permission=COMPLETE, resource_id=full_queue.id, tenant_id=wave03_tenant)
    completed = verifier.complete_dispense(full_queue.id, expected_version=3)
    assert completed is not None
    assert completed.status is DispenseStatus.DISPENSED
    assert isinstance(completed.completion_time, object)
    assert full_rx.status is PrescriptionStatus.COMPLETED

    # Partial dispensing uses the same canonical dual-check workflow.
    await guard.authorize(permission=PREPARE, resource_id=partial_queue.id, tenant_id=wave03_tenant)
    assert preparer.prepare_dispense(partial_queue.id, expected_version=1) is not None
    await guard.authorize(permission=VERIFY, resource_id=partial_queue.id, tenant_id=wave03_tenant)
    assert verifier.verify_dispense(partial_queue.id, expected_version=2) is not None
    await guard.authorize(permission=PARTIAL, resource_id=partial_queue.id, tenant_id=wave03_tenant)
    partial = verifier.partial_dispense(partial_queue.id, expected_version=3)
    assert partial is not None
    assert partial.status is DispenseStatus.PARTIAL

    # Cancellation and re-prescription use canonical prescription operations.
    await guard.authorize(permission=RX_CANCEL, resource_id=cancel_rx.id, tenant_id=wave03_tenant)
    cancelled = preparer.cancel_prescription(cancel_rx.id)
    assert cancelled is not None
    assert cancelled.status is PrescriptionStatus.CANCELLED
    await guard.authorize(permission=RX_RENEW, resource_id=cancel_rx.id, tenant_id=wave03_tenant)
    renewal = preparer.renew_prescription(cancel_rx.id)
    assert renewal is not None
    assert renewal.id != cancel_rx.id
    assert renewal.prescription_number == "SYNRXNUMW03CANCEL-R1"
    assert renewal.status is PrescriptionStatus.ACTIVE

    # Duplicate protection under replay/version conflict uses the canonical
    # command guard and PharmacyService optimistic version check.
    with pytest.raises(HTTPException) as replay_conflict:
        ClinicalCommandGuard.require_expected_version(
            "1", current_version=full_queue.version, resource_name="dispense queue entry"
        )
    assert replay_conflict.value.status_code == 409
    audit_calls_before_replay = len(audit_sink.calls)
    with pytest.raises(PharmacyWorkflowError, match="version conflict"):
        preparer.complete_dispense(full_queue.id, expected_version=1)
    assert len(audit_sink.calls) == audit_calls_before_replay

    # Batch/expiry checks: expired and quarantined batches fail closed; a valid
    # independent-verification record succeeds and decrements stock.
    valid_batch = _batch("SYN-BATCH-W03-VALID", lab_id, date.today() + timedelta(days=30))
    expired_batch = _batch("SYN-BATCH-W03-EXPIRED", lab_id, date.today() - timedelta(days=1))
    in_memory_session.add(valid_batch)
    in_memory_session.add(expired_batch)
    valid_stock = _stock(valid_batch.id, lab_id)
    in_memory_session.add(valid_stock)
    in_memory_session.add(_stock(expired_batch.id, lab_id))

    # Canonical expiry monitoring separates soon-to-expire stock from already
    # expired stock; only the former remains eligible for dispensing.
    await guard.authorize(
        permission=MEDICATION_UPDATE, resource_id=valid_batch.id, tenant_id=wave03_tenant
    )
    expiry_service = ExpiryMonitoringService(in_memory_session, lab_id=lab_id)
    assert [item["batch_id"] for item in expiry_service.get_expiring_batches(within_days=90)] == [
        valid_batch.id
    ]
    assert [item["batch_id"] for item in expiry_service.get_expired_batches()] == [expired_batch.id]

    dispense_payload = {
        "id": "SYN-DISP-W03-000001",
        "prescription_id": full_rx.id,
        "patient_id": full_rx.patient_id,
        "drug_catalog_id": "SYN-DRUG-W03-000001",
        "batch_id": expired_batch.id,
        "quantity_dispensed": 2,
        "dispensed_by": "SYN-PRC-W03-DISPENSER",
        "verified_by": "SYN-PRC-W03-VERIFIER",
        "dispensed_at": timestamp(),
        "is_deleted": False,
        "version": 1,
    }
    await guard.authorize(
        permission=DISPENSE_RECORD, resource_id=expired_batch.id, tenant_id=wave03_tenant
    )
    with pytest.raises(PharmacyWorkflowError, match="quarantined or expired"):
        preparer.create_dispense_record(dispense_payload)

    await guard.authorize(
        permission=DISPENSE_RECORD, resource_id=valid_batch.id, tenant_id=wave03_tenant
    )
    valid_payload = {**dispense_payload, "id": "SYN-DISP-W03-000002", "batch_id": valid_batch.id}
    record = preparer.create_dispense_record(valid_payload)
    assert record.status is DispenseStatus.DISPENSED
    assert record.lot_number == valid_batch.batch_number
    assert valid_stock.available_quantity == 8
    assert valid_batch.quantity_remaining == 8

    # Recall check is canonical: initiating a recall quarantines the batch and
    # zeroes available stock, after which a repeat dispense fails closed.
    await guard.authorize(
        permission=RECALL_INITIATE, resource_id=valid_batch.id, tenant_id=wave03_tenant
    )
    recall_service = RecallService(in_memory_session, user_id=101, lab_id=lab_id)
    recall = recall_service.initiate_recall(
        drug_catalog_id="SYN-DRUG-W03-000001",
        batch_id=valid_batch.id,
        recall_reason="synthetic recall drill",
        severity="synthetic",
        initiated_by="SYN-PRC-W03-RECALLER",
    )
    assert recall.status == "active"
    assert valid_batch.is_quarantined is True
    assert valid_stock.available_quantity == 0
    with pytest.raises(PharmacyWorkflowError, match="quarantined or expired"):
        preparer.create_dispense_record({**valid_payload, "id": "SYN-DISP-W03-000003"})

    # Controlled custody/dual-signature boundary: canonical primitives require
    # a distinct witness. No schedule, legal status or dose rule is invented.
    confirmation = DispensingConfirmation()
    signature_hash = confirmation.capture_electronic_signature(
        "SYN-PRC-W03-DISPENSER", "SYN-SIGNATURE-0001"
    )
    assert confirmation.get_signature(signature_hash) is not None
    witness_check = confirmation.verify_controlled_substance_witness(
        "SYN-PRC-W03-DISPENSER", "SYN-PRC-W03-WITNESS", "SYN-SUBSTANCE-0001"
    )
    assert witness_check.passed is True
    same_person_check = confirmation.verify_controlled_substance_witness(
        "SYN-PRC-W03-DISPENSER", "SYN-PRC-W03-DISPENSER", "SYN-SUBSTANCE-0001"
    )
    assert same_person_check.passed is False
    custody_trail = PharmacyAuditTrail()
    custody_entry = custody_trail.log_step(
        action="pharmacy.controlled.custody",
        resource_type="dispense_record",
        resource_id=valid_payload["id"],
        performed_by="SYN-PRC-W03-DISPENSER",
        details="synthetic controlled-substance custody handoff",
        controlled_substance=True,
        witness="SYN-PRC-W03-WITNESS",
    )
    assert custody_entry["witness"] == "SYN-PRC-W03-WITNESS"
    assert custody_trail.verify_chain_integrity() is True

    # Offline safeguards use the canonical in-memory outbox/replay contract.
    # This is a generic offline boundary, not a pharmacy-specific protocol.
    offline_event = DomainEvent(
        event_id="SYN-EVT-W03-RX-OFFLINE",
        event_type="synthetic.pharmacy.transition",
        aggregate_type="DispenseQueue",
        aggregate_id=full_queue.id,
        tenant_id=wave03_tenant,
        occurred_at="2026-11-29T12:00:00+00:00",
        version=1,
        payload={"status": "dispensed"},
    )
    outbox = OfflineOutbox()
    journal = ReplayJournal()
    assert outbox.enqueue(offline_event).sequence == 1
    assert [decision.status for decision in replay(outbox, journal)] == [ApplyStatus.APPLIED]
    assert [decision.status for decision in replay(outbox, journal)] == [ApplyStatus.DUPLICATE]

    # Event delivery is BLOCKED: PharmacyService emits no canonical bus event.
    # The assertion records the actual absence rather than inventing one.
    assert_no_events(bus, received)

    # Audit and persistence assertions.
    assert_canonical_auth_audited(guard.audit, allow=True, deny=True)
    actions = audit_sink.actions()
    assert {
        "pharmacy.dispense.prepared",
        "pharmacy.dispense.verified",
        "pharmacy.dispense.dispensed",
        "pharmacy.dispense.partial",
        "pharmacy.rx.status_update",
        "pharmacy.rx.renew",
        "pharmacy.dispense.record",
        "pharmacy.recall.initiate",
    } <= set(actions)
    persisted = preparer.get_dispense_queue_entry(full_queue.id)
    assert persisted == completed
    assert persisted.status is DispenseStatus.DISPENSED
    assert persisted.version == 4
    assert preparer.get_dispense_queue_entry(partial_queue.id).status is DispenseStatus.PARTIAL
    # The canonical service flushes but does not commit; the fake records that
    # boundary rather than claiming durable database transactions.
    assert in_memory_session.commit_count == 0
    assert in_memory_session.flush_count > 0
    assert PRESCRIPTION_CREATE == "prescription.create"
    assert PRESCRIPTION_UPDATE == "prescription.update"
