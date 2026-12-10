"""Wave 04 Public Health workflow tests (positive + core negatives)."""

from __future__ import annotations

import pytest
from app.public_health.application.wave04_lab_contract import LAB_RESULT_REFERENCE_VERSION
from app.public_health.application.wave04_workflow import (
    Wave04ActorContext,
    Wave04BlockedError,
    Wave04DuplicateSignalError,
    Wave04LegalAuthorityApproval,
    Wave04Policy,
    Wave04PublicHealthWorkflowService,
    Wave04ValidationError,
)

from tests.wave04_public_health.support import FakeAuthorizationChecker


def test_full_positive_workflow_event_based_with_lab_notification_dedupe_suppression_and_closure(
    in_memory_session, wave04_audit_writer
):
    checker = FakeAuthorizationChecker()
    outbox_calls = []

    def fake_outbox(db, event_type, aggregate_type=None, aggregate_id=None, payload=None):
        outbox_calls.append(
            {"event_type": event_type, "aggregate_type": aggregate_type, "payload": payload or {}}
        )

    service = Wave04PublicHealthWorkflowService(
        in_memory_session,
        authorization_checker=checker,
        audit_writer=wave04_audit_writer,
        outbox_writer=fake_outbox,
    )

    actor = Wave04ActorContext(actor_id="101", role="ph_officer", tenant_id="tenant-a", lab_id=7)
    policy = Wave04Policy(
        policy_id="POL-W04-001",
        policy_version="1.0",
        source_system="synthetic-policy-store",
        source_event_id="EVT-POL-001",
        observed_at="2026-11-29T10:00:00+00:00",
        received_at="2026-11-29T10:00:01+00:00",
        kind="event",
        thresholds={"z": 2.5},
        baseline={"expected_daily": 1},
    )

    rec = service.ingest_signal(
        actor=actor,
        data={
            "disease": "synthetic-disease",
            "region": "SYN-REG-1",
            "source_type": "event",
            "fingerprint_seed": "seed-001",
        },
        policy=policy,
    )
    assert rec.status == "signal_received"

    rec = service.validate_signal(
        actor=actor, workflow_id=rec.workflow_id, notes="synthetic validation"
    )
    assert rec.status == "validated"

    rec = service.classify_signal(
        actor=actor, workflow_id=rec.workflow_id, classification={"level": "watch"}
    )
    assert rec.status == "classified"

    rec = service.start_investigation(
        actor=actor, workflow_id=rec.workflow_id, notes="synthetic investigation"
    )
    assert rec.status == "investigating"

    rec = service.escalate(actor=actor, workflow_id=rec.workflow_id, reason="synthetic escalation")
    assert rec.status == "escalated"

    service.legal_authority_approval = Wave04LegalAuthorityApproval(
        approval_id="APPROVAL-W04-001",
        legal_authority_name="Synthetic National Authority",
        approver_identity="SYN-APPROVER-001",
        approved_at="2026-11-29T11:00:00+00:00",
        scope="decision-boundary-only",
        notes="synthetic approval object",
    )
    rec = service.reach_decision_boundary(actor=actor, workflow_id=rec.workflow_id)
    assert rec.status == "decision_boundary"
    assert rec.legal_declaration_created is False

    # Notification: first call emits one outbox dispatch
    rec = service.notify(
        actor=actor,
        workflow_id=rec.workflow_id,
        notification_payload={
            "recipient": "synthetic-recipient",
            "channel": "ntfy",
            "message": "synthetic notification",
            "dedupe_key": "dedupe-key-001",
        },
    )
    assert rec.status == "notified"
    assert rec.payload.get("last_notification_dedupe_key") == "dedupe-key-001"
    dispatch_events = [
        c
        for c in outbox_calls
        if c["event_type"] == "public_health.wave04.notification.dispatch_requested"
    ]
    assert len(dispatch_events) == 1
    assert dispatch_events[0]["payload"].get("attempt") == 1
    assert dispatch_events[0]["payload"].get("dedupe_key") == "dedupe-key-001"

    # Duplicate notify with same dedupe_key: suppress second dispatch and account for the attempt
    rec = service.notify(
        actor=actor,
        workflow_id=rec.workflow_id,
        notification_payload={
            "recipient": "synthetic-recipient",
            "channel": "ntfy",
            "message": "synthetic notification retry",
            "dedupe_key": "dedupe-key-001",
        },
    )
    dispatch_events2 = [
        c
        for c in outbox_calls
        if c["event_type"] == "public_health.wave04.notification.dispatch_requested"
    ]
    assert len(dispatch_events2) == 1
    assert rec.payload["notification_log"]["dedupe-key-001"]["attempts"] == 2
    assert (
        rec.payload["notification_log"]["dedupe-key-001"]["suppressed_duplicate_dispatch"] is True
    )

    rec = service.close_workflow(
        actor=actor, workflow_id=rec.workflow_id, reason="synthetic closure"
    )
    assert rec.status == "closed"
    assert rec.closure_reason == "synthetic closure"
    assert rec.closure_actor == actor.actor_id

    actions = [r.action for r in wave04_audit_writer.records]
    # Exact modeled transitions audited in this scenario (in order):
    expected = [
        "public_health.wave04.signal.ingest",
        "public_health.wave04.signal.validate",
        "public_health.wave04.signal.classify",
        "public_health.wave04.investigation.start",
        "public_health.wave04.escalate",
        "public_health.wave04.decision.boundary.reached",
        "public_health.wave04.notify",
        "public_health.wave04.notify.dedupe_suppressed",
        "public_health.wave04.close",
    ]
    assert actions == expected


def test_indicator_based_signal_threshold_gate_positive_and_negative(
    in_memory_session, wave04_audit_writer
):
    checker = FakeAuthorizationChecker()
    service = Wave04PublicHealthWorkflowService(
        in_memory_session, authorization_checker=checker, audit_writer=wave04_audit_writer
    )
    actor = Wave04ActorContext(actor_id="102", role="ph_analyst", tenant_id="tenant-a", lab_id=7)

    policy = Wave04Policy(
        policy_id="POL-IND-001",
        policy_version="2.0",
        source_system="synthetic-indicator-service",
        source_event_id="EVT-IND-001",
        observed_at="2026-11-29T09:00:00+00:00",
        received_at="2026-11-29T09:00:01+00:00",
        kind="indicator",
        thresholds={"alert": 10},
        baseline={"expected_weekly": 3},
    )
    rec = service.ingest_signal(
        actor=actor,
        data={
            "disease": "synthetic-indicator-disease",
            "region": "SYN-REG-2",
            "source_type": "indicator",
            "fingerprint_seed": "ind-seed-001",
        },
        policy=policy,
    )
    rec = service.validate_signal(actor=actor, workflow_id=rec.workflow_id)
    rec = service.classify_signal(actor=actor, workflow_id=rec.workflow_id)

    # Below threshold
    res_ok = service.run_indicator_analysis(
        actor=actor, workflow_id=rec.workflow_id, observed_value=5
    )
    assert res_ok["decision"] == "WITHIN_BASELINE"
    # Exceed threshold
    res_bad = service.run_indicator_analysis(
        actor=actor, workflow_id=rec.workflow_id, observed_value=11
    )
    assert res_bad["decision"] == "THRESHOLD_EXCEEDED"

    assert [r.action for r in wave04_audit_writer.records] == [
        "public_health.wave04.signal.ingest",
        "public_health.wave04.signal.validate",
        "public_health.wave04.signal.classify",
        "public_health.wave04.indicator.analyze",
        "public_health.wave04.indicator.analyze",
    ]


def test_indicator_based_signal_missing_or_invalid_policy(in_memory_session, wave04_audit_writer):
    checker = FakeAuthorizationChecker()
    service = Wave04PublicHealthWorkflowService(
        in_memory_session, authorization_checker=checker, audit_writer=wave04_audit_writer
    )
    actor = Wave04ActorContext(actor_id="102b", role="ph_analyst", tenant_id="tenant-a", lab_id=7)

    # Missing baseline/thresholds fields => INVALID_BASELINE
    bad_policy = Wave04Policy(
        policy_id="POL-IND-BAD",
        policy_version="1.0",
        source_system="synthetic-indicator-service",
        source_event_id="EVT-IND-BAD",
        observed_at="2026-11-29T09:00:00+00:00",
        received_at="2026-11-29T09:00:01+00:00",
        kind="indicator",
        thresholds={},
        baseline={},
    )
    rec = service.ingest_signal(
        actor=actor,
        data={
            "disease": "d",
            "region": "r",
            "source_type": "indicator",
            "fingerprint_seed": "bad-seed-1",
        },
        policy=bad_policy,
    )
    rec = service.validate_signal(actor=actor, workflow_id=rec.workflow_id)
    rec = service.classify_signal(actor=actor, workflow_id=rec.workflow_id)
    with pytest.raises(Wave04ValidationError):
        service.run_indicator_analysis(actor=actor, workflow_id=rec.workflow_id, observed_value=1)
    assert [r.action for r in wave04_audit_writer.records] == [
        "public_health.wave04.signal.ingest",
        "public_health.wave04.signal.validate",
        "public_health.wave04.signal.classify",
    ]


def test_indicator_analysis_missing_policy_at_analysis_time(in_memory_session, wave04_audit_writer):
    checker = FakeAuthorizationChecker()
    service = Wave04PublicHealthWorkflowService(
        in_memory_session, authorization_checker=checker, audit_writer=wave04_audit_writer
    )
    actor = Wave04ActorContext(actor_id="102c", role="ph_analyst", tenant_id="tenant-a", lab_id=7)
    # Ingest with valid policy, then strip policy from provenance to simulate missing policy at analysis time.
    policy = Wave04Policy(
        policy_id="POL-IND-OK",
        policy_version="1.0",
        source_system="synthetic-indicator-service",
        source_event_id="EVT-IND-OK",
        observed_at="2026-11-29T09:00:00+00:00",
        received_at="2026-11-29T09:00:01+00:00",
        kind="indicator",
        thresholds={"alert": 10},
        baseline={"expected_weekly": 3},
    )
    rec = service.ingest_signal(
        actor=actor,
        data={
            "disease": "d2",
            "region": "r2",
            "source_type": "indicator",
            "fingerprint_seed": "ok-seed-1",
        },
        policy=policy,
    )
    rec = service.validate_signal(actor=actor, workflow_id=rec.workflow_id)
    rec = service.classify_signal(actor=actor, workflow_id=rec.workflow_id)
    rec.provenance.pop("policy", None)
    with pytest.raises(Wave04BlockedError):
        service.run_indicator_analysis(actor=actor, workflow_id=rec.workflow_id, observed_value=1)
    assert [r.action for r in wave04_audit_writer.records] == [
        "public_health.wave04.signal.ingest",
        "public_health.wave04.signal.validate",
        "public_health.wave04.signal.classify",
    ]


def test_lab_result_linkage_and_provenance(in_memory_session, wave04_audit_writer):
    checker = FakeAuthorizationChecker()
    service = Wave04PublicHealthWorkflowService(
        in_memory_session, authorization_checker=checker, audit_writer=wave04_audit_writer
    )
    actor = Wave04ActorContext(actor_id="103", role="ph_officer", tenant_id="tenant-a", lab_id=7)
    policy = Wave04Policy(
        policy_id="POL-LAB-001",
        policy_version="1.1",
        source_system="synthetic-policy-store",
        source_event_id="EVT-POL-002",
        observed_at="2026-11-29T08:00:00+00:00",
        received_at="2026-11-29T08:00:01+00:00",
        kind="event",
    )
    rec = service.ingest_signal(
        actor=actor,
        data={
            "disease": "d",
            "region": "r",
            "source_type": "event",
            "fingerprint_seed": "lab-seed-001",
        },
        policy=policy,
    )

    lab_ref = {
        "lab_result_id": "LAB-SYN-001",
        "source_event_id": "EVT-LAB-001",
        "source_system": "synthetic-lims",
        "source_version": "1.0",
        "observed_at": "2026-11-29T07:59:00+00:00",
        "received_at": "2026-11-29T08:00:00+00:00",
        "result_code": "SYN-CODE-1",
        "result_status": "validated",
        "region": "r",
    }
    rec = service.attach_lab_result_reference(
        actor=actor, workflow_id=rec.workflow_id, lab_result_ref=lab_ref
    )
    assert len(rec.lab_refs) == 1
    assert rec.lab_refs[0]["contract_version"] == LAB_RESULT_REFERENCE_VERSION
    assert rec.lab_refs[0]["source_event_id"] == "EVT-LAB-001"
    assert [r.action for r in wave04_audit_writer.records] == [
        "public_health.wave04.signal.ingest",
        "public_health.wave04.lab.attach",
    ]


def test_duplicate_signal_detection(in_memory_session, wave04_audit_writer):
    checker = FakeAuthorizationChecker()
    service = Wave04PublicHealthWorkflowService(
        in_memory_session, authorization_checker=checker, audit_writer=wave04_audit_writer
    )
    actor = Wave04ActorContext(actor_id="104", role="ph_officer", tenant_id="tenant-a", lab_id=7)
    policy = Wave04Policy(
        policy_id="POL-DUP-001",
        policy_version="1.0",
        source_system="synthetic-policy-store",
        source_event_id="EVT-POL-003",
        observed_at="2026-11-29T06:00:00+00:00",
        received_at="2026-11-29T06:00:01+00:00",
        kind="event",
    )
    data = {
        "disease": "d",
        "region": "r",
        "source_type": "event",
        "fingerprint_seed": "dup-seed-001",
    }
    service.ingest_signal(actor=actor, data=data, policy=policy)
    try:
        service.ingest_signal(actor=actor, data=data, policy=policy)
        raise AssertionError("expected duplicate error")
    except Wave04DuplicateSignalError:
        pass
    assert [r.action for r in wave04_audit_writer.records] == [
        "public_health.wave04.signal.ingest",
        "public_health.wave04.signal.duplicate",
    ]
