"""Wave 04 declaration boundary and negative tests."""

from __future__ import annotations

import pytest
from app.public_health.application.wave04_workflow import (
    Wave04ActorContext,
    Wave04BlockedError,
    Wave04LegalAuthorityApproval,
    Wave04Policy,
    Wave04PublicHealthWorkflowService,
    Wave04UnauthorizedError,
    Wave04ValidationError,
)

from tests.wave04_public_health.support import FakeAuthorizationChecker


def _policy(kind: str = "event") -> Wave04Policy:
    return Wave04Policy(
        policy_id="POL-NEG-001",
        policy_version="1.0",
        source_system="synthetic-policy-store",
        source_event_id="EVT-POL-NEG-001",
        observed_at="2026-11-29T05:00:00+00:00",
        received_at="2026-11-29T05:00:01+00:00",
        kind=kind,
        thresholds={"x": 1},
        baseline={"y": 2},
    )


def test_negative_unknown_field_rejected(in_memory_session, wave04_audit_writer):
    checker = FakeAuthorizationChecker()
    service = Wave04PublicHealthWorkflowService(
        in_memory_session, authorization_checker=checker, audit_writer=wave04_audit_writer
    )
    actor = Wave04ActorContext(actor_id="201", role="ph_officer", tenant_id="tenant-a", lab_id=7)
    with pytest.raises(Wave04ValidationError):
        service.ingest_signal(
            actor=actor,
            data={
                "disease": "d",
                "region": "r",
                "source_type": "event",
                "fingerprint_seed": "s1",
                "unexpected_field": "bad",
            },
            policy=_policy(),
        )
    assert [r.action for r in wave04_audit_writer.records] == []


def test_negative_unknown_transition_rejected(in_memory_session, wave04_audit_writer):
    checker = FakeAuthorizationChecker()
    service = Wave04PublicHealthWorkflowService(
        in_memory_session, authorization_checker=checker, audit_writer=wave04_audit_writer
    )
    actor = Wave04ActorContext(actor_id="202", role="ph_officer", tenant_id="tenant-a", lab_id=7)
    rec = service.ingest_signal(
        actor=actor,
        data={"disease": "d", "region": "r", "source_type": "event", "fingerprint_seed": "s2"},
        policy=_policy(),
    )
    # Cannot jump from signal_received to closed
    with pytest.raises(Wave04ValidationError):
        service.close_workflow(actor=actor, workflow_id=rec.workflow_id, reason="bad jump")
    assert [r.action for r in wave04_audit_writer.records] == ["public_health.wave04.signal.ingest"]


def test_negative_unknown_status_rejected_via_internal_transition(
    in_memory_session, wave04_audit_writer
):
    checker = FakeAuthorizationChecker()
    service = Wave04PublicHealthWorkflowService(
        in_memory_session, authorization_checker=checker, audit_writer=wave04_audit_writer
    )
    actor = Wave04ActorContext(actor_id="203", role="ph_officer", tenant_id="tenant-a", lab_id=7)
    rec = service.ingest_signal(
        actor=actor,
        data={"disease": "d", "region": "r", "source_type": "event", "fingerprint_seed": "s3"},
        policy=_policy(),
    )
    with pytest.raises(Wave04ValidationError):
        service._transition(rec, "not_a_real_status")
    assert [r.action for r in wave04_audit_writer.records] == ["public_health.wave04.signal.ingest"]


def test_negative_unauthorized_actor(in_memory_session, wave04_audit_writer):
    checker = FakeAuthorizationChecker(denied_actors={"204"})
    service = Wave04PublicHealthWorkflowService(
        in_memory_session, authorization_checker=checker, audit_writer=wave04_audit_writer
    )
    actor = Wave04ActorContext(actor_id="204", role="ph_officer", tenant_id="tenant-a", lab_id=7)
    with pytest.raises(Wave04UnauthorizedError):
        service.ingest_signal(
            actor=actor,
            data={"disease": "d", "region": "r", "source_type": "event", "fingerprint_seed": "s4"},
            policy=_policy(),
        )
    assert [r.action for r in wave04_audit_writer.records] == []


def test_negative_cross_tenant_access(in_memory_session, wave04_audit_writer):
    checker = FakeAuthorizationChecker()
    service = Wave04PublicHealthWorkflowService(
        in_memory_session, authorization_checker=checker, audit_writer=wave04_audit_writer
    )
    actor_a = Wave04ActorContext(actor_id="205", role="ph_officer", tenant_id="tenant-a", lab_id=7)
    rec = service.ingest_signal(
        actor=actor_a,
        data={"disease": "d", "region": "r", "source_type": "event", "fingerprint_seed": "s5"},
        policy=_policy(),
    )
    actor_b = Wave04ActorContext(actor_id="206", role="ph_officer", tenant_id="tenant-b", lab_id=7)
    with pytest.raises(Wave04UnauthorizedError):
        service.validate_signal(actor=actor_b, workflow_id=rec.workflow_id)
    assert [r.action for r in wave04_audit_writer.records] == ["public_health.wave04.signal.ingest"]


def test_negative_missing_policy_blocks(in_memory_session, wave04_audit_writer):
    checker = FakeAuthorizationChecker()
    service = Wave04PublicHealthWorkflowService(
        in_memory_session, authorization_checker=checker, audit_writer=wave04_audit_writer
    )
    actor = Wave04ActorContext(actor_id="207", role="ph_officer", tenant_id="tenant-a", lab_id=7)
    with pytest.raises(Wave04BlockedError):
        service.ingest_signal(
            actor=actor,
            data={"disease": "d", "region": "r", "source_type": "event", "fingerprint_seed": "s6"},
            policy=None,
        )
    assert [r.action for r in wave04_audit_writer.records] == []


def test_negative_automation_declaration_attempt_blocked(in_memory_session, wave04_audit_writer):
    checker = FakeAuthorizationChecker()
    service = Wave04PublicHealthWorkflowService(
        in_memory_session, authorization_checker=checker, audit_writer=wave04_audit_writer
    )
    actor = Wave04ActorContext(actor_id="208", role="system_admin", tenant_id="tenant-a", lab_id=7)
    rec = service.ingest_signal(
        actor=actor,
        data={"disease": "d", "region": "r", "source_type": "event", "fingerprint_seed": "s7"},
        policy=_policy(),
    )
    rec = service.validate_signal(actor=actor, workflow_id=rec.workflow_id)
    rec = service.classify_signal(actor=actor, workflow_id=rec.workflow_id)
    rec = service.start_investigation(actor=actor, workflow_id=rec.workflow_id)
    rec = service.escalate(actor=actor, workflow_id=rec.workflow_id, reason="r")
    with pytest.raises(Wave04BlockedError):
        service.reach_decision_boundary(actor=actor, workflow_id=rec.workflow_id)
    # Still no legal declaration created
    rec2 = service._get_record(rec.workflow_id)
    assert rec2.legal_declaration_created is False
    assert [r.action for r in wave04_audit_writer.records] == [
        "public_health.wave04.signal.ingest",
        "public_health.wave04.signal.validate",
        "public_health.wave04.signal.classify",
        "public_health.wave04.investigation.start",
        "public_health.wave04.escalate",
        "public_health.wave04.decision.boundary.reached",
    ]


def test_declared_over_not_a_declaration_and_no_external_submission(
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
    actor = Wave04ActorContext(actor_id="209", role="ph_manager", tenant_id="tenant-a", lab_id=7)
    rec = service.ingest_signal(
        actor=actor,
        data={"disease": "d", "region": "r", "source_type": "event", "fingerprint_seed": "s8"},
        policy=_policy(),
    )
    rec = service.validate_signal(actor=actor, workflow_id=rec.workflow_id)
    rec = service.classify_signal(actor=actor, workflow_id=rec.workflow_id)
    rec = service.start_investigation(actor=actor, workflow_id=rec.workflow_id)
    rec = service.escalate(actor=actor, workflow_id=rec.workflow_id, reason="r")
    service.legal_authority_approval = Wave04LegalAuthorityApproval(
        approval_id="APP-1",
        legal_authority_name="Synthetic Authority",
        approver_identity="SYN-1",
        approved_at="2026-11-29T12:00:00+00:00",
        scope="boundary-only",
    )
    rec = service.reach_decision_boundary(actor=actor, workflow_id=rec.workflow_id)
    rec = service.notify(
        actor=actor,
        workflow_id=rec.workflow_id,
        notification_payload={
            "recipient": "r",
            "channel": "ntfy",
            "message": "m",
            "dedupe_key": "k1",
        },
    )
    rec = service.close_workflow(actor=actor, workflow_id=rec.workflow_id, reason="closed")
    assert rec.status == "closed"
    # declared_over-like closure is not legal declaration
    assert rec.legal_declaration_created is False
    assert rec.declared_boundary_reached is True
    assert not hasattr(rec, "declared_by")
    assert not hasattr(rec, "external_submission")
    assert [c["event_type"] for c in outbox_calls] == [
        "public_health.wave04.signal.ingested",
        "public_health.wave04.signal.validated",
        "public_health.wave04.signal.classified",
        "public_health.wave04.investigation.started",
        "public_health.wave04.escalated",
        "public_health.wave04.decision.boundary.reached",
        "public_health.wave04.notification.dispatch_requested",
        "public_health.wave04.notification.requested",
        "public_health.wave04.closed",
    ]
    assert not any(
        "declaration" in c["event_type"] or "external" in c["event_type"] for c in outbox_calls
    )
    assert not any("declared_by" in c["payload"] for c in outbox_calls)
    assert not any(c["payload"].get("external_submission") is True for c in outbox_calls)
    assert not any(c["payload"].get("legal_declaration_created") is True for c in outbox_calls)
    assert [r.action for r in wave04_audit_writer.records] == [
        "public_health.wave04.signal.ingest",
        "public_health.wave04.signal.validate",
        "public_health.wave04.signal.classify",
        "public_health.wave04.investigation.start",
        "public_health.wave04.escalate",
        "public_health.wave04.decision.boundary.reached",
        "public_health.wave04.notify",
        "public_health.wave04.close",
    ]
