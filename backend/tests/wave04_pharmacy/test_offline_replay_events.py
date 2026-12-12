"""Wave 04 B — offline replay, canonical events and synthetic KIMADIA contract."""

from __future__ import annotations

import json
import socket
from dataclasses import replace

import pytest
from app.models.outbox import OutboxEvent
from app.pharmacy.models import DispenseRecord
from app.pharmacy.wave04_kimadia_adapter import (
    KIMADIA_APPROVAL_STATUS,
    KIMADIA_CONTRACT_VERSION,
    KIMADIA_NO_TRANSPORT,
    KimadiaContractError,
    build_dispense_payload,
    build_prescription_payload,
    contract_fields,
    synthetic_external_reference,
)
from app.pharmacy.wave04_lifecycle import (
    DuplicateReplay,
    InboxEntry,
    InvalidTransition,
    LifecycleState,
    PolicyBlocked,
    ReplayConflict,
    Wave04Operation,
)

from tests.wave04_pharmacy.support import (
    BATCH_ID,
    DRUG_ID,
    PATIENT,
    VERIFIER,
    assert_no_outbox,
    build_harness,
    build_policy,
    command,
    run,
    seed_prescription,
)

EVENT_ID = "SYN-W04-EVENT-0001"
KEY = "SYN-W04-IDEM-REPLAY-0001"


def _replay(
    harness,
    *,
    key: str = KEY,
    event_id: str = EVENT_ID,
    expected_version: int = 6,
    quantity: int = 3,
):
    return run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.REPLAY_OFFLINE,
                idempotency_key=key,
                event_id=event_id,
                correlation_id="SYN-W04-CORR-0001",
                expected_version=expected_version,
                patient_ref=PATIENT,
                quantity=quantity,
                batch_id=BATCH_ID,
                drug_catalog_id=DRUG_ID,
                verifier_ref=VERIFIER,
                payload={"original_event_id": event_id, "idempotency_key": key},
            )
        )
    )


def test_behavior_17_offline_replay_applies_once(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    receipt = _replay(harness)
    assert receipt.state_after is LifecycleState.REPLAY_APPLIED
    assert len(harness.session.of_type(DispenseRecord)) == 1
    assert len(harness.events()) == 1
    inbox = harness.repository.inbox_get(tenant_id="SYN-W04-TENANT-0001", event_id=EVENT_ID)
    assert inbox is not None
    assert inbox.status == "processed"
    assert inbox.idempotency_key == KEY
    assert inbox.schema_version == 1
    assert inbox.source_service == "wave04.synthetic.offline"


def test_duplicate_replay_cannot_double_dispense(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    _replay(harness)
    events_before = len(harness.events())
    audit_before = len(harness.audit.entries)
    with pytest.raises(DuplicateReplay):
        _replay(harness, expected_version=7)
    assert len(harness.session.of_type(DispenseRecord)) == 1
    assert harness.record().dispensed_quantity == 3
    assert len(harness.events()) == events_before
    assert len(harness.audit.entries) == audit_before


def test_replay_conflict_is_deterministic_not_last_write_wins(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    harness.repository.inbox_put(
        InboxEntry(
            event_id="SYN-W04-EVENT-CONFLICT",
            event_type="pharmacy.wave04.replay_offline",
            schema_version=1,
            source_service="wave04.synthetic.offline",
            tenant_id="SYN-W04-TENANT-0001",
            entity_id="SYN-W04-RX-0001",
            correlation_id="SYN-W04-CORR-CONFLICT",
            idempotency_key="SYN-W04-IDEM-CONFLICT",
            actor_id="SYN-W04-PHARM-0001",
            payload="{}",
            status="pending_review",
            fingerprint="SYN-W04-DETERMINISTIC-FINGERPRINT",
        )
    )
    with pytest.raises(ReplayConflict):
        _replay(harness, key="SYN-W04-IDEM-DIFFERENT", event_id="SYN-W04-EVENT-CONFLICT")
    assert harness.session.of_type(DispenseRecord) == []
    assert harness.state() is LifecycleState.PRESCRIPTION_VERIFIED
    assert_no_outbox(harness)


def test_offline_conflict_failure_rolls_back_inbox_and_dispense(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    with pytest.raises(Exception, match="synthetic failure injected"):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.REPLAY_OFFLINE,
                    idempotency_key="SYN-W04-IDEM-REPLAY-FAIL",
                    event_id="SYN-W04-EVENT-FAIL",
                    expected_version=6,
                    patient_ref=PATIENT,
                    quantity=9,
                    batch_id=BATCH_ID,
                    drug_catalog_id=DRUG_ID,
                    verifier_ref=VERIFIER,
                    payload={"original_event_id": "SYN-W04-EVENT-FAIL"},
                    failure_point="after_write",
                )
            )
        )
    assert (
        harness.repository.inbox_get(tenant_id="SYN-W04-TENANT-0001", event_id="SYN-W04-EVENT-FAIL")
        is None
    )
    assert harness.session.of_type(DispenseRecord) == []
    assert_no_outbox(harness)
    assert harness.audit.entries == []


def test_no_approved_policy_blocks_replay_before_any_write(monkeypatch) -> None:
    harness = build_harness(monkeypatch, policy=build_policy(approved=False))
    seed_prescription(harness)
    with pytest.raises(PolicyBlocked):
        _replay(harness)
    assert harness.repository.inbox_get(tenant_id="SYN-W04-TENANT-0001", event_id=EVENT_ID) is None
    assert harness.session.of_type(DispenseRecord) == []
    assert_no_outbox(harness)


def test_behavior_18_emit_domain_event_operation_emits_without_state_change(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    assert len(harness.events()) == 0
    receipt = run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.EMIT_DOMAIN_EVENT,
                idempotency_key="SYN-W04-IDEM-EVENT",
                expected_version=6,
                payload={"event_label": "SYN-W04-LABEL-0001"},
            )
        )
    )
    assert receipt.state_before is LifecycleState.PRESCRIPTION_VERIFIED
    assert receipt.state_after is LifecycleState.PRESCRIPTION_VERIFIED
    assert receipt.state_after is receipt.state_before
    assert not hasattr(LifecycleState, "EVENT_EMITTED")
    assert harness.state() is LifecycleState.PRESCRIPTION_VERIFIED
    assert harness.record().version == 7
    assert receipt.canonical_entity_id is None
    outbox_rows = harness.events()
    assert len(outbox_rows) == 1
    event = outbox_rows[0]
    assert event.event_type == receipt.event_type == "pharmacy.wave04.emit_domain_event"
    assert event.status == "pending"
    envelope = json.loads(event.payload)
    assert envelope["event_type"] == "pharmacy.wave04.emit_domain_event"
    assert envelope["aggregate_type"] == "pharmacy.prescription"
    assert envelope["aggregate_id"] == "SYN-W04-RX-0001"
    assert envelope["payload"]["operation"] == "emit_domain_event"
    assert envelope["payload"]["state_after"] == "prescription_verified"
    assert envelope["payload"]["canonical_entity_id"] is None
    assert outbox_rows[0].id == receipt.outbox_id
    assert harness.audit.entries[-1].details["record_kind"] == "domain_event_only"

    harness.repository.put(replace(harness.record(), state="unknown", version=7))
    outbox_after_success = len(harness.events())
    with pytest.raises(InvalidTransition, match="illegal transition"):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.EMIT_DOMAIN_EVENT,
                    idempotency_key="SYN-W04-IDEM-EVENT-UNKNOWN",
                    expected_version=7,
                    payload={"event_label": "SYN-W04-LABEL-0002"},
                )
            )
        )
    assert len(harness.events()) == outbox_after_success


def test_replay_offline_emits_canonical_envelope(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    events_before = len(harness.session.of_type(OutboxEvent))
    assert events_before == 0
    receipt = _replay(harness)
    outbox_rows = harness.session.of_type(OutboxEvent)
    assert len(outbox_rows) == 1
    event = outbox_rows[0]
    assert event.event_type == receipt.event_type
    assert event.status == "pending"
    envelope = json.loads(event.payload)
    assert envelope["event_type"] == "pharmacy.wave04.replay_offline"
    assert envelope["aggregate_type"] == "pharmacy.prescription"
    assert envelope["aggregate_id"] == "SYN-W04-RX-0001"
    assert envelope["user_id"] == "SYN-W04-PHARM-0001"
    assert envelope["org_id"] == "SYN-W04-ORG-0001"
    assert envelope["causation_id"] == EVENT_ID
    assert envelope["correlation_id"] == "SYN-W04-CORR-0001"
    assert envelope["payload"]["policy_status"] == "APPROVED"
    assert outbox_rows[0].id == receipt.outbox_id


def test_kimadia_payload_is_versioned_synthetic_and_transport_free(monkeypatch) -> None:
    def _no_socket(*_: object, **__: object) -> None:
        raise AssertionError("network call attempted by synthetic adapter")

    monkeypatch.setattr(socket, "socket", _no_socket)
    prescription = build_prescription_payload(
        prescription_id="SYN-W04-RX-SECRET-0001",
        facility_id="SYN-W04-FAC-SECRET-0001",
        lifecycle_state="dispensed",
        allowed_fields={"policy_status": "synthetic-1"},
    )
    dispense = build_dispense_payload(
        dispense_id="SYN-W04-DISP-SECRET-0001",
        prescription_id="SYN-W04-RX-SECRET-0001",
        quantity=2,
        lifecycle_state="dispensed",
    )
    for payload in (prescription, dispense):
        data = payload.to_dict()
        assert data["contract_version"] == KIMADIA_CONTRACT_VERSION
        assert data["approval_status"] == KIMADIA_APPROVAL_STATUS
        assert data["transport"] == KIMADIA_NO_TRANSPORT
        assert data["network_calls"] == 0
        serialized = json.dumps(data)
        assert "SYN-W04-RX-SECRET-0001" not in serialized
        assert "SYN-W04-FAC-SECRET-0001" not in serialized
        assert "SYN-W04-DISP-SECRET-0001" not in serialized
    assert prescription.payload["external_prescription_id"].startswith("SYN-KIMADIA-PRESCRIPTION-")
    assert dispense.payload["external_dispense_id"].startswith(
        "SYN-KIMADIA-DISPNSE-"
    ) or dispense.payload["external_dispense_id"].startswith("SYN-KIMADIA-DISPENSE-")
    assert "contract_version" in contract_fields()
    assert "network_calls" in contract_fields()


def test_kimadia_contract_rejects_unknown_fields_and_non_positive_quantity() -> None:
    with pytest.raises(KimadiaContractError, match="unknown synthetic payload fields"):
        build_prescription_payload(
            prescription_id="SYN-W04-RX-0001",
            facility_id="SYN-W04-FAC-0001",
            lifecycle_state="dispensed",
            allowed_fields={"real_patient_id": "x"},
        )
    with pytest.raises(KimadiaContractError, match="quantity must be positive"):
        build_dispense_payload(
            dispense_id="SYN-W04-DISP-0001",
            prescription_id="SYN-W04-RX-0001",
            quantity=0,
            lifecycle_state="dispensed",
        )
    with pytest.raises(KimadiaContractError):
        synthetic_external_reference("unknown", "SYN-W04-X")
