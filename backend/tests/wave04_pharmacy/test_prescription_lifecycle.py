"""Wave 04 B — prescription lifecycle behaviors 1-11 and cross-cutting guards."""

from __future__ import annotations

import json

import pytest
from app.models.outbox import OutboxEvent
from app.pharmacy.enums import PrescriptionStatus
from app.pharmacy.models import DispenseRecord, Prescription
from app.pharmacy.wave04_lifecycle import (
    BLOCKED_NOT_APPROVED,
    CanonicalAuditAdapter,
    DuplicateReplay,
    IdempotencyConflict,
    InvalidLifecycleCommand,
    InvalidTransition,
    LifecycleState,
    PolicyBlocked,
    RuleOutcome,
    SyntheticPolicy,
    UnauthorizedTransition,
    VerificationBlocked,
    Wave04Operation,
)

from tests.wave04_pharmacy.support import (
    BATCH_ID,
    DRUG_ID,
    FACILITY_ID,
    FOREIGN_TENANT,
    PATIENT,
    PHARMACY_REF,
    PRESCRIBER,
    RX_NUMBER,
    TENANT,
    VERIFIER,
    actor,
    assert_no_outbox,
    authorization_port,
    build_harness,
    build_policy,
    command,
    run,
    seed_prescription,
)


def _create(harness, key: str = "SYN-W04-IDEM-0001", expected_version: int = 0):
    return run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.CREATE_PRESCRIPTION,
                idempotency_key=key,
                expected_version=expected_version,
                patient_ref=PATIENT,
                prescription_number=RX_NUMBER,
                payload={"medication_name": "SYN medication", "diagnosis": "SYN diagnosis"},
            )
        )
    )


def _through_pharmacy_verified(harness) -> None:
    _create(harness)
    run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.VERIFY_PRESCRIBER,
                idempotency_key="SYN-W04-IDEM-0002",
                expected_version=1,
                payload={"prescriber_ref": PRESCRIBER},
            )
        )
    )
    run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.VALIDATE_CLINICAL,
                idempotency_key="SYN-W04-IDEM-0003",
                expected_version=2,
                payload={"policy_context": "synthetic"},
            )
        )
    )
    run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.LINK_PATIENT,
                idempotency_key="SYN-W04-IDEM-0004",
                expected_version=3,
                patient_ref=PATIENT,
                payload={"linkage_ref": "SYN-W04-LINK-0001"},
            )
        )
    )
    run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.VERIFY_PHARMACY,
                idempotency_key="SYN-W04-IDEM-0005",
                expected_version=4,
                payload={"pharmacy_ref": PHARMACY_REF},
            )
        )
    )


def test_behaviors_1_to_7_full_lifecycle_with_canonical_persistence(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    receipts = [_create(harness)]
    receipts.append(
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.VERIFY_PRESCRIBER,
                    idempotency_key="SYN-W04-IDEM-0002",
                    expected_version=1,
                    payload={"prescriber_ref": PRESCRIBER},
                )
            )
        )
    )
    receipts.append(
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.VALIDATE_CLINICAL,
                    idempotency_key="SYN-W04-IDEM-0003",
                    expected_version=2,
                    payload={"policy_context": "synthetic"},
                )
            )
        )
    )
    receipts.append(
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.LINK_PATIENT,
                    idempotency_key="SYN-W04-IDEM-0004",
                    expected_version=3,
                    patient_ref=PATIENT,
                    payload={"linkage_ref": "SYN-W04-LINK-0001"},
                )
            )
        )
    )
    receipts.append(
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.VERIFY_PHARMACY,
                    idempotency_key="SYN-W04-IDEM-0005",
                    expected_version=4,
                    payload={"pharmacy_ref": PHARMACY_REF},
                )
            )
        )
    )
    rx_id = receipts[0].canonical_entity_id
    assert rx_id is not None
    receipts.append(
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.VERIFY_PRESCRIPTION,
                    idempotency_key="SYN-W04-IDEM-0006",
                    expected_version=5,
                    payload={"prescription_id": rx_id},
                )
            )
        )
    )
    receipts.append(
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.DISPENSE_FULL,
                    idempotency_key="SYN-W04-IDEM-0007",
                    expected_version=6,
                    patient_ref=PATIENT,
                    quantity=5,
                    batch_id=BATCH_ID,
                    drug_catalog_id=DRUG_ID,
                    verifier_ref=VERIFIER,
                )
            )
        )
    )

    assert [receipt.state_after for receipt in receipts] == [
        LifecycleState.PRESCRIPTION_CREATED,
        LifecycleState.PRESCRIBER_VERIFIED,
        LifecycleState.CLINICALLY_VALIDATED,
        LifecycleState.PATIENT_LINKED,
        LifecycleState.PHARMACY_VERIFIED,
        LifecycleState.PRESCRIPTION_VERIFIED,
        LifecycleState.DISPENSED,
    ]
    assert [receipt.version_after for receipt in receipts] == list(range(1, 8))
    rx = harness.session.query(Prescription).filter(Prescription.id == rx_id).first()
    assert rx is not None
    assert rx.status is PrescriptionStatus.COMPLETED
    assert len(harness.session.of_type(DispenseRecord)) == 1
    assert harness.state() is LifecycleState.DISPENSED
    assert harness.record().dispensed_quantity == 5
    assert harness.session.commit_count == 8  # one seed commit plus seven transitions


def test_behavior_8_partial_dispensing(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    receipt = run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.DISPENSE_PARTIAL,
                idempotency_key="SYN-W04-IDEM-PARTIAL",
                expected_version=6,
                patient_ref=PATIENT,
                quantity=2,
                batch_id=BATCH_ID,
                drug_catalog_id=DRUG_ID,
                verifier_ref=VERIFIER,
            )
        )
    )
    assert receipt.state_after is LifecycleState.PARTIALLY_DISPENSED
    assert harness.record().dispensed_quantity == 2
    assert len(harness.session.of_type(DispenseRecord)) == 1


def test_behavior_9_cancellation(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    receipt = run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.CANCEL_PRESCRIPTION,
                idempotency_key="SYN-W04-IDEM-CANCEL",
                expected_version=6,
                payload={"reason": "synthetic only"},
            )
        )
    )
    assert receipt.state_after is LifecycleState.CANCELLED
    rx = harness.session.query(Prescription).first()
    assert rx is not None and rx.status is PrescriptionStatus.CANCELLED


def test_behavior_10_duplicate_prescription_and_idempotency(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    _create(harness)
    with pytest.raises(IdempotencyConflict):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.PREVENT_DUPLICATE,
                    idempotency_key="SYN-W04-IDEM-0001",
                    expected_version=1,
                    payload={"candidate_number": "SYN-W04-RX-IDEM-CONFLICT"},
                )
            )
        )
    assert harness.record().version == 1
    assert len(harness.session.of_type(OutboxEvent)) == 1
    with pytest.raises(InvalidLifecycleCommand, match="duplicate prescription number"):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.PREVENT_DUPLICATE,
                    idempotency_key="SYN-W04-IDEM-DUP",
                    expected_version=1,
                    payload={"candidate_number": RX_NUMBER},
                )
            )
        )
    receipt = run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.PREVENT_DUPLICATE,
                idempotency_key="SYN-W04-IDEM-DUP-OK",
                expected_version=1,
                payload={"candidate_number": "SYN-W04-RX-NEW"},
            )
        )
    )
    assert receipt.state_after is LifecycleState.PRESCRIPTION_CREATED


def test_behavior_11_renewal_creates_distinct_canonical_prescription(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    dispense = run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.DISPENSE_FULL,
                idempotency_key="SYN-W04-IDEM-RENEW-DISP",
                expected_version=6,
                patient_ref=PATIENT,
                quantity=1,
                batch_id=BATCH_ID,
                drug_catalog_id=DRUG_ID,
                verifier_ref=VERIFIER,
            )
        )
    )
    original = harness.record().prescription_id
    assert original is not None
    assert dispense.canonical_entity_id != original
    renewal = run(
        harness.lifecycle.transition(
            command(
                Wave04Operation.RENEW_PRESCRIPTION,
                idempotency_key="SYN-W04-IDEM-RENEW",
                expected_version=7,
                payload={"source_prescription_id": original},
            )
        )
    )
    assert renewal.state_after is LifecycleState.RENEWED
    assert renewal.canonical_entity_id != original
    assert len(harness.session.of_type(Prescription)) == 2
    assert harness.record().related_aggregate_id == renewal.canonical_entity_id


def test_unauthorized_transition_changes_nothing(monkeypatch) -> None:
    harness = build_harness(monkeypatch, permissions=())
    with pytest.raises(UnauthorizedTransition):
        _create(harness)
    assert harness.state() is LifecycleState.NEW
    assert harness.session.commit_count == 1  # seed-only commit
    assert_no_outbox(harness)
    assert harness.audit.entries == []
    assert all(allowed is False for allowed in harness.authorization.allowed())


def test_missing_idempotency_key_and_unknown_properties_are_rejected() -> None:
    with pytest.raises(InvalidLifecycleCommand):
        command(Wave04Operation.CREATE_PRESCRIPTION, idempotency_key="")
    with pytest.raises(InvalidLifecycleCommand, match="unknown command properties"):
        command(Wave04Operation.CREATE_PRESCRIPTION, idempotency_key="SYN-W04-K").from_mapping(
            {
                "operation": "create_prescription",
                "tenant_id": "SYN-W04-TENANT-0001",
                "aggregate_id": "SYN-W04-RX-0001",
                "idempotency_key": "SYN-W04-K",
                "expected_version": 0,
                "actor": {},
                "evil_property": True,
            }
        )
    with pytest.raises(InvalidLifecycleCommand, match="unknown lifecycle operation"):
        command(Wave04Operation.CREATE_PRESCRIPTION, idempotency_key="SYN-W04-K").from_mapping(
            {"operation": "not_an_operation"}
        )


def test_unknown_state_and_illegal_transition_are_rejected(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    from dataclasses import replace

    record = replace(
        harness.repository.get(tenant_id="SYN-W04-TENANT-0001", aggregate_id="SYN-W04-RX-0001"),
        state="unknown",
    )
    harness.repository.put(record)
    with pytest.raises(InvalidTransition):
        _create(harness)
    harness.repository.restore(harness.repository.snapshot())
    harness.repository.put(replace(record, state=LifecycleState.DISPENSED, version=0))
    with pytest.raises(InvalidTransition, match="illegal transition"):
        _create(harness)
    assert_no_outbox(harness)


def test_wrong_expected_version_is_rejected(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    with pytest.raises(InvalidTransition):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.CREATE_PRESCRIPTION,
                    idempotency_key="SYN-W04-IDEM-VERSION",
                    expected_version=9,
                    patient_ref=PATIENT,
                    prescription_number=RX_NUMBER,
                )
            )
        )
    assert harness.state() is LifecycleState.NEW
    assert harness.session.rollback_count >= 1


def test_no_approved_policy_returns_blocked_not_approved(monkeypatch) -> None:
    harness = build_harness(monkeypatch, policy=build_policy(approved=False))
    with pytest.raises(PolicyBlocked, match=BLOCKED_NOT_APPROVED):
        _create(harness)
    assert harness.audit.entries == []
    assert_no_outbox(harness)


def test_blank_default_policy_fails_closed(monkeypatch) -> None:
    harness = build_harness(monkeypatch, policy=SyntheticPolicy.blank())
    with pytest.raises(PolicyBlocked, match=BLOCKED_NOT_APPROVED):
        _create(harness)
    assert harness.audit.entries == []
    assert_no_outbox(harness)


@pytest.mark.parametrize(
    "domain,operation",
    [
        ("privilege", "VERIFY_PRESCRIBER"),
        ("official_id", "VERIFY_PRESCRIBER"),
        ("clinical", "VALIDATE_CLINICAL"),
        ("legal_schedule", "VERIFY_PRESCRIPTION"),
    ],
)
def test_unapproved_rule_domains_are_blocked(monkeypatch, domain: str, operation: str) -> None:
    harness = build_harness(monkeypatch)
    if operation in {"VERIFY_PRESCRIBER", "VALIDATE_CLINICAL"}:
        _create(harness)
    if operation == "VALIDATE_CLINICAL":
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.VERIFY_PRESCRIBER,
                    idempotency_key="SYN-W04-IDEM-CLIN-PRESCRIBER",
                    expected_version=1,
                    payload={"prescriber_ref": PRESCRIBER},
                )
            )
        )
    elif operation == "VERIFY_PRESCRIPTION":
        _through_pharmacy_verified(harness)

    if operation == "VERIFY_PRESCRIBER":
        expected_state = LifecycleState.PRESCRIPTION_CREATED
        expected_version = 1
        payload = {"prescriber_ref": PRESCRIBER}
        key = "SYN-W04-IDEM-BLOCK-PRESCRIBER"
    elif operation == "VALIDATE_CLINICAL":
        expected_state = LifecycleState.PRESCRIBER_VERIFIED
        expected_version = 2
        payload = {}
        key = "SYN-W04-IDEM-CLIN"
    else:
        expected_state = LifecycleState.PHARMACY_VERIFIED
        expected_version = 5
        rx_id = harness.record().prescription_id
        payload = {"prescription_id": rx_id}
        key = "SYN-W04-IDEM-LEGAL"

    harness.lifecycle.policy = build_policy(blocked_domains=[domain])
    events_before = len(harness.events())
    audit_before = len(harness.audit.entries)
    with pytest.raises(PolicyBlocked, match=BLOCKED_NOT_APPROVED):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation[operation],
                    idempotency_key=key,
                    expected_version=expected_version,
                    payload=payload,
                )
            )
        )
    assert harness.state() is expected_state
    assert len(harness.events()) == events_before
    assert len(harness.audit.entries) == audit_before


def test_rule_boundary_decision_schema_rejects_unknown_outcome() -> None:
    from app.pharmacy.wave04_lifecycle import RuleDecision

    assert (
        RuleDecision.from_mapping(
            {"outcome": "APPROVED", "rule_id": "SYN-RULE", "version": "1"}
        ).outcome
        is RuleOutcome.APPROVED
    )
    with pytest.raises(InvalidLifecycleCommand):
        RuleDecision.from_mapping({"outcome": "APPROVED", "malicious": True})


def test_tenant_isolation_denies_foreign_actor(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    with pytest.raises(UnauthorizedTransition, match="CROSS_TENANT_DENIED"):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.CREATE_PRESCRIPTION,
                    idempotency_key="SYN-W04-IDEM-FOREIGN",
                    tenant_id=FOREIGN_TENANT,
                    actor_context=actor(tenant_id=FOREIGN_TENANT),
                    patient_ref=PATIENT,
                    prescription_number="SYN-W04-RX-FOREIGN",
                )
            )
        )
    assert (
        harness.repository.get(tenant_id=FOREIGN_TENANT, aggregate_id="SYN-W04-RX-0001").version
        == 0
    )
    assert_no_outbox(harness)


def test_failed_write_rolls_back_all_side_effects(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    stock = harness.session.of_type(
        __import__("app.pharmacy.models", fromlist=["StockLevel"]).StockLevel
    )[0]
    before = stock.available_quantity
    with pytest.raises(Exception, match="synthetic failure injected"):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.DISPENSE_FULL,
                    idempotency_key="SYN-W04-IDEM-FAIL",
                    expected_version=6,
                    patient_ref=PATIENT,
                    quantity=3,
                    batch_id=BATCH_ID,
                    drug_catalog_id=DRUG_ID,
                    verifier_ref=VERIFIER,
                    failure_point="after_write",
                )
            )
        )
    assert harness.session.rollback_count >= 1
    assert stock.available_quantity == before
    assert harness.session.of_type(DispenseRecord) == []
    assert_no_outbox(harness)
    assert harness.audit.entries == []
    assert harness.state() is LifecycleState.PRESCRIPTION_VERIFIED


def test_audit_and_domain_events_are_written_by_transitions(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    receipt = _create(harness)
    assert receipt.outbox_id is not None
    assert harness.event_types() == ("pharmacy.wave04.create_prescription",)
    event = harness.events()[0]
    payload = json.loads(event.payload)
    assert payload["event_type"] == "pharmacy.wave04.create_prescription"
    assert payload["aggregate_id"] == "SYN-W04-RX-0001"
    assert payload["user_id"] == harness.audit.entries[0].actor_id
    assert payload["org_id"] == "SYN-W04-ORG-0001"
    assert harness.audit.verify_chain() is True
    assert len(harness.audit.entries) == 1
    assert harness.audit.entries[0].details["idempotency_key"] == "SYN-W04-IDEM-0001"
    assert "pharmacy.rx.create" in harness.canonical_audit.actions


def test_canonical_audit_adapter_delegates_to_canonical_writer(monkeypatch) -> None:
    import app.pharmacy.wave04_lifecycle as wave04_lifecycle

    calls: list[tuple[object, dict[str, object]]] = []

    def _fake_log_action(db: object, **kwargs: object) -> None:
        calls.append((db, kwargs))

    monkeypatch.setattr(wave04_lifecycle, "log_action", _fake_log_action)
    db = object()
    reference = CanonicalAuditAdapter(db).record(
        action="wave04.canonical_audit",
        actor=actor(),
        tenant_id=TENANT,
        resource_type="pharmacy_lifecycle",
        resource_id="SYN-W04-RX-0009",
        details={"operation": "create_prescription"},
    )
    assert reference.startswith("AUDIT:")
    assert len(calls) == 1
    assert calls[0][0] is db
    assert calls[0][1]["action"] == "wave04.canonical_audit"
    assert calls[0][1]["resource_id"] is None
    assert calls[0][1]["details"]["tenant_id"] == TENANT


def test_distinct_verifier_is_required(monkeypatch) -> None:
    harness = build_harness(monkeypatch)
    seed_prescription(harness)
    with pytest.raises(VerificationBlocked, match="distinct verifier"):
        run(
            harness.lifecycle.transition(
                command(
                    Wave04Operation.DISPENSE_PARTIAL,
                    idempotency_key="SYN-W04-IDEM-SELFVERIFY",
                    expected_version=6,
                    patient_ref=PATIENT,
                    quantity=1,
                    batch_id=BATCH_ID,
                    drug_catalog_id=DRUG_ID,
                    verifier_ref="SYN-W04-PHARM-0001",
                )
            )
        )
    assert harness.session.of_type(DispenseRecord) == []
