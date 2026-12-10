"""Wave 04 B — inventory, recall, controlled custody and accountability (12-16, 18)."""

from __future__ import annotations

import json

import pytest
from app.models.outbox import OutboxEvent
from app.pharmacy.models import DispenseRecord, DrugBatch, Recall, StockLevel, StockMovement
from app.pharmacy.wave04_lifecycle import (
    BLOCKED_NOT_APPROVED,
    InvalidLifecycleCommand,
    LifecycleState,
    PolicyBlocked,
    UnauthorizedTransition,
    Wave04Operation,
)

from tests.wave04_pharmacy.support import (
    BATCH_ID,
    DRUG_ID,
    FOREIGN_TENANT,
    PATIENT,
    SECOND_PATIENT,
    VERIFIER,
    WITNESS,
    actor,
    assert_no_outbox,
    assert_stock_movement_recorded,
    build_harness,
    build_policy,
    command,
    run,
    seed_dispensed_state,
    seed_prescription,
)


def test_behavior_12_batch_expiry_tracking_through_canonical_service(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    receipt = run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.TRACK_BATCH,
                idempotency_key="SYN-W04-IDEM-BATCH",
                expected_version=6,
                drug_catalog_id=DRUG_ID,
                batch_id="SYN-W04-BATCH-NEW",
                payload={
                    "batch_number": "SYN-LOT-NEW",
                    "expiry_date": "2099-12-31",
                    "quantity_initial": 12,
                },
            )
        )
    )
    assert receipt.state_after is LifecycleState.BATCH_TRACKED
    batches = [
        item for item in harness.session.of_type(DrugBatch) if item.batch_number == "SYN-LOT-NEW"
    ]
    assert len(batches) == 1
    assert str(batches[0].expiry_date) == "2099-12-31"
    assert harness.record().batch_ids == ("SYN-W04-BATCH-NEW",)


def test_behavior_13_stock_movement_only_not_balance_reconciliation(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    stock = harness.session.of_type(StockLevel)[0]
    quantity_before = stock.quantity
    available_before = stock.available_quantity
    receipt = run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.RECONCILE_STOCK,
                idempotency_key="SYN-W04-IDEM-STOCK",
                expected_version=6,
                quantity=4,
                drug_catalog_id=DRUG_ID,
                batch_id=BATCH_ID,
                payload={"movement_type": "adjusted"},
            )
        )
    )
    assert receipt.state_after is LifecycleState.STOCK_MOVEMENT_RECORDED
    assert_stock_movement_recorded(harness)
    movements = harness.session.of_type(StockMovement)
    assert len(movements) == 1
    assert movements[0].reference_type == "wave04.movement"
    assert stock.quantity == quantity_before
    assert stock.available_quantity == available_before
    audit = harness.audit.entries[-1]
    assert audit.details["record_kind"] == "stock_movement_only"
    assert audit.details["balance_reconciled"] is False
    assert receipt.event_type == "pharmacy.wave04.reconcile_stock"


def test_behavior_14_recall_affected_patient_traceability_is_tenant_scoped(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    dispense = run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.DISPENSE_FULL,
                idempotency_key="SYN-W04-IDEM-RECALL-DISP",
                expected_version=6,
                patient_ref=PATIENT,
                quantity=1,
                batch_id=BATCH_ID,
                drug_catalog_id=DRUG_ID,
                verifier_ref=VERIFIER,
            )
        )
    )
    assert dispense.canonical_entity_id is not None
    receipt = run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.TRACE_RECALL,
                idempotency_key="SYN-W04-IDEM-RECALL",
                expected_version=7,
                patient_ref=PATIENT,
                batch_id=BATCH_ID,
                drug_catalog_id=DRUG_ID,
                payload={"recall_ref": "SYN-W04-RECALL-0001", "affected_patients": [PATIENT]},
            )
        )
    )
    assert receipt.state_after is LifecycleState.RECALL_TRACED
    assert len(harness.session.of_type(Recall)) == 1
    assert harness.record().affected_patients == (PATIENT,)
    assert harness.record().tenant_id == "SYN-W04-TENANT-0001"
    foreign = harness.repository.get(tenant_id=FOREIGN_TENANT, aggregate_id="SYN-W04-RX-0001")
    assert foreign.affected_patients == ()
    assert foreign.version == 0
    assert "pharmacy.wave04.trace_recall" in harness.event_types()


def test_behavior_15_controlled_custody_metadata_only(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    objects_before = set(harness.session.objects)
    canonical_actions_before = len(harness.canonical_audit.actions)
    receipt = run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.CONTROLLED_CUSTODY,
                idempotency_key="SYN-W04-IDEM-CUSTODY",
                expected_version=6,
                witness_ref=WITNESS,
                payload={"witness_ref": WITNESS, "custody_ref": "SYN-W04-CUSTODY-0001"},
            )
        )
    )
    assert receipt.state_after is LifecycleState.CUSTODY_METADATA_RECORDED
    new_objects = [item for item in harness.session.objects if item not in objects_before]
    assert len(new_objects) == 1
    assert all(isinstance(item, OutboxEvent) for item in new_objects)
    assert len(harness.canonical_audit.actions) == canonical_actions_before
    audit = harness.audit.entries[-1]
    assert audit.details["record_kind"] == "audit_event_metadata_only"
    assert audit.details["witness_ref"] == WITNESS
    assert audit.details["custody_ref"] == "SYN-W04-CUSTODY-0001"
    assert audit.details["idempotency_key"] == "SYN-W04-IDEM-CUSTODY"
    assert audit.actor_id == "SYN-W04-PHARM-0001"
    event = json.loads(harness.events()[-1].payload)
    assert event["payload"]["operation"] == "controlled_custody"
    assert event["payload"]["state_after"] == "custody_metadata_recorded"


def test_behavior_16_pharmacist_accountability_immutable_audit(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    receipt = run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.ATTEST_PHARMACIST,
                idempotency_key="SYN-W04-IDEM-ATTEST",
                expected_version=6,
                payload={"attestation": "synthetic independent check"},
            )
        )
    )
    assert receipt.state_after is LifecycleState.AUDIT_ATTESTED
    assert harness.audit.verify_chain() is True
    assert harness.audit.entries[-1].details["state_after"] == "audit_attested"
    assert receipt.audit_reference.startswith("AUDIT-")


def test_controlled_rule_not_approved_blocks_custody(monkeypatch) -> None:
    harness = build_harness(monkeypatch, policy=build_policy(blocked_domains=["controlled"]))
    seed_prescription(harness)
    with pytest.raises(PolicyBlocked, match=BLOCKED_NOT_APPROVED):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.CONTROLLED_CUSTODY,
                    idempotency_key="SYN-W04-IDEM-CUSTODY-BLOCK",
                    expected_version=6,
                    witness_ref=WITNESS,
                    payload={"witness_ref": WITNESS, "custody_ref": "SYN-W04-CUSTODY-0002"},
                )
            )
        )
    assert harness.state() is LifecycleState.PRESCRIPTION_VERIFIED
    assert harness.audit.entries == []
    assert_no_outbox(harness)


def test_recall_failure_rolls_back_recall_stock_and_event(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    dispense = run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.DISPENSE_FULL,
                idempotency_key="SYN-W04-IDEM-RECALL-DISP-FAIL",
                expected_version=6,
                patient_ref=PATIENT,
                quantity=2,
                batch_id=BATCH_ID,
                drug_catalog_id=DRUG_ID,
                verifier_ref=VERIFIER,
            )
        )
    )
    assert dispense.canonical_entity_id is not None
    before_quantity = harness.record().dispensed_quantity
    with pytest.raises(Exception, match="synthetic failure injected"):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.TRACE_RECALL,
                    idempotency_key="SYN-W04-IDEM-RECALL-FAIL",
                    expected_version=7,
                    patient_ref=PATIENT,
                    batch_id=BATCH_ID,
                    drug_catalog_id=DRUG_ID,
                    payload={
                        "recall_ref": "SYN-W04-RECALL-FAIL",
                        "affected_patients": [PATIENT, SECOND_PATIENT],
                    },
                    failure_point="after_write",
                )
            )
        )
    assert harness.session.of_type(Recall) == []
    assert harness.record().dispensed_quantity == before_quantity
    assert harness.record().affected_patients == (PATIENT,)
    assert "pharmacy.wave04.trace_recall" not in harness.event_types()
    assert harness.state() is LifecycleState.DISPENSED


def test_unauthorized_and_foreign_tenant_cannot_trace_recall(monkeypatch) -> None:
    harness = build_harness(monkeypatch, permissions=())
    seed_prescription(harness)
    seed_dispensed_state(harness)
    with pytest.raises(UnauthorizedTransition):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.TRACE_RECALL,
                    idempotency_key="SYN-W04-IDEM-RECALL-DENY",
                    expected_version=7,
                    patient_ref=PATIENT,
                    batch_id=BATCH_ID,
                    drug_catalog_id=DRUG_ID,
                    payload={"recall_ref": "SYN-W04-RECALL-DENY", "affected_patients": [PATIENT]},
                )
            )
        )
    seed_dispensed_state(harness, tenant_id=FOREIGN_TENANT)
    with pytest.raises(UnauthorizedTransition):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.TRACE_RECALL,
                    idempotency_key="SYN-W04-IDEM-RECALL-FOREIGN",
                    expected_version=1,
                    tenant_id=FOREIGN_TENANT,
                    actor_context=actor(tenant_id=FOREIGN_TENANT),
                    patient_ref=SECOND_PATIENT,
                    batch_id=BATCH_ID,
                    drug_catalog_id=DRUG_ID,
                    payload={
                        "recall_ref": "SYN-W04-RECALL-FOREIGN",
                        "affected_patients": [SECOND_PATIENT],
                    },
                )
            )
        )
    assert harness.session.of_type(Recall) == []
    assert_no_outbox(harness)


def test_recall_requires_synthetic_batch_and_catalog(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    seed_dispensed_state(harness)
    with pytest.raises(InvalidLifecycleCommand):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.TRACE_RECALL,
                    idempotency_key="SYN-W04-IDEM-RECALL-INVALID",
                    expected_version=7,
                    patient_ref=PATIENT,
                    payload={
                        "recall_ref": "SYN-W04-RECALL-INVALID",
                        "affected_patients": [PATIENT],
                    },
                )
            )
        )
    assert harness.session.of_type(Recall) == []
    assert harness.session.of_type(DispenseRecord) == []
