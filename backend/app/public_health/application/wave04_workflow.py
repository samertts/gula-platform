"""Wave 04 Public Health workflow service (canonical composition)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import uuid4

from app.national.events.base import NationalDomainEvent
from app.public_health.application.service import PublicHealthService
from app.public_health.application.wave04_lab_contract import build_lab_result_reference_v1
from app.services.audit_service import log_action
from app.services.outbox_service import emit_to_outbox


class Wave04BlockedError(RuntimeError):
    pass


class Wave04UnauthorizedError(PermissionError):
    pass


class Wave04ValidationError(ValueError):
    pass


class Wave04DuplicateSignalError(ValueError):
    pass


@dataclass(frozen=True)
class Wave04ActorContext:
    actor_id: str
    role: str
    tenant_id: str
    lab_id: int | None = None


@dataclass(frozen=True)
class Wave04Policy:
    policy_id: str
    policy_version: str
    source_system: str
    source_event_id: str
    observed_at: str
    received_at: str
    kind: str  # event | indicator
    thresholds: dict[str, Any] = field(default_factory=dict)
    baseline: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Wave04LegalAuthorityApproval:
    approval_id: str
    legal_authority_name: str
    approver_identity: str
    approved_at: str
    scope: str
    notes: str = ""


@dataclass
class Wave04WorkflowRecord:
    workflow_id: str
    tenant_id: str
    disease: str
    region: str
    source_type: str
    status: str
    payload: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=dict)
    lab_refs: list[dict[str, Any]] = field(default_factory=list)
    duplicate_of: str | None = None
    created_at: str = ""
    updated_at: str = ""
    closure_reason: str = ""
    closure_actor: str = ""
    declared_boundary_reached: bool = False
    legal_declaration_created: bool = False


class SignalSource(Protocol):
    def fetch(self, *, tenant_id: str, region: str | None = None) -> list[dict[str, Any]]: ...


class DuplicateSignalRepository(Protocol):
    def fingerprint_exists(self, tenant_id: str, fingerprint: str) -> bool: ...

    def record_fingerprint(self, tenant_id: str, fingerprint: str, workflow_id: str) -> None: ...


class InMemoryDuplicateSignalRepository:
    def __init__(self) -> None:
        self._seen: set[tuple[str, str]] = set()

    def fingerprint_exists(self, tenant_id: str, fingerprint: str) -> bool:
        return (tenant_id, fingerprint) in self._seen

    def record_fingerprint(self, tenant_id: str, fingerprint: str, workflow_id: str) -> None:
        self._seen.add((tenant_id, fingerprint))


ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "signal_received": {"validated", "rejected"},
    "validated": {"classified", "rejected"},
    "classified": {"investigating", "rejected"},
    "investigating": {"escalated", "closed"},
    "escalated": {"decision_boundary", "closed"},
    "decision_boundary": {"notified", "closed"},
    "notified": {"closed"},
    "closed": set(),
    "rejected": set(),
}

ALLOWED_ROLES = {"ph_officer", "ph_analyst", "ph_manager", "system_admin"}
ALLOWED_STATUSES = set(ALLOWED_TRANSITIONS.keys())
ALLOWED_SOURCE_TYPES = {"event", "indicator"}
ALLOWED_INPUT_FIELDS = {
    "disease",
    "region",
    "source_type",
    "notes",
    "case_count",
    "expected_daily",
    "synthetic_cases",
    "fingerprint_seed",
    "lab_result_ref",
    "policy",
    "signal_payload",
    "reason",
    "target_status",
    "notification_payload",
}


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _validate_no_unknown_fields(payload: dict[str, Any], allowed: set[str], label: str) -> None:
    unknown = sorted(set(payload.keys()) - allowed)
    if unknown:
        raise Wave04ValidationError(f"unknown fields in {label}: {', '.join(unknown)}")


class Wave04PublicHealthWorkflowService:
    def __init__(
        self,
        db_session: Any,
        *,
        public_health_service: PublicHealthService | None = None,
        duplicate_repo: DuplicateSignalRepository | None = None,
        signal_source: SignalSource | None = None,
        authorization_checker: Any | None = None,
        legal_authority_approval: Wave04LegalAuthorityApproval | None = None,
        audit_writer: Callable[..., Any] | None = None,
        outbox_writer: Callable[..., Any] | None = None,
    ) -> None:
        self.db = db_session
        self.ph_service = public_health_service or PublicHealthService(db_session, event_bus=None)
        self.duplicate_repo = duplicate_repo or InMemoryDuplicateSignalRepository()
        self.signal_source = signal_source
        self.authorization_checker = authorization_checker
        self.legal_authority_approval = legal_authority_approval
        self.audit_writer = audit_writer or log_action
        self.outbox_writer = outbox_writer or emit_to_outbox
        self._workflows: dict[str, Wave04WorkflowRecord] = {}

    def _require_actor(self, actor: Wave04ActorContext) -> None:
        if not actor.actor_id or not actor.tenant_id:
            raise Wave04ValidationError("actor_id and tenant_id are required")
        if actor.role not in ALLOWED_ROLES:
            raise Wave04UnauthorizedError(f"unauthorized role: {actor.role}")

    def _require_authorization(
        self, actor: Wave04ActorContext, permission: str, resource_id: str
    ) -> None:
        if self.authorization_checker is None:
            raise Wave04UnauthorizedError("authorization_checker is required")
        result = self.authorization_checker(actor, permission, resource_id)
        if result is not True:
            raise Wave04UnauthorizedError(f"authorization denied: {permission}")

    def _audit(
        self,
        *,
        actor: Wave04ActorContext,
        action: str,
        resource_type: str,
        resource_id: str,
        details: dict[str, Any],
    ) -> None:
        self.audit_writer(
            self.db,
            user_id=int(actor.actor_id) if str(actor.actor_id).isdigit() else 0,
            action=action,
            resource_type=resource_type,
            resource_id=int(resource_id) if str(resource_id).isdigit() else None,
            details=details,
        )

    def _emit_event(self, *, actor: Wave04ActorContext, event: NationalDomainEvent) -> None:
        payload = asdict(event)
        self.outbox_writer(
            self.db,
            event_type=event.event_type,
            aggregate_type=event.aggregate_type,
            aggregate_id=None,
            payload=payload,
        )
        if hasattr(self.ph_service, "_emit"):
            self.ph_service._emit(event)

    def _get_record(self, workflow_id: str) -> Wave04WorkflowRecord:
        rec = self._workflows.get(workflow_id)
        if not rec:
            raise Wave04ValidationError(f"workflow not found: {workflow_id}")
        return rec

    def _assert_tenant(self, actor: Wave04ActorContext, rec: Wave04WorkflowRecord) -> None:
        if rec.tenant_id != actor.tenant_id:
            raise Wave04UnauthorizedError("cross-tenant access denied")

    def _transition(self, rec: Wave04WorkflowRecord, next_status: str) -> None:
        if next_status not in ALLOWED_STATUSES:
            raise Wave04ValidationError(f"unknown status: {next_status}")
        allowed = ALLOWED_TRANSITIONS.get(rec.status, set())
        if next_status not in allowed:
            raise Wave04ValidationError(f"invalid transition: {rec.status} -> {next_status}")
        rec.status = next_status
        rec.updated_at = _now_iso()

    def ingest_signal(
        self, *, actor: Wave04ActorContext, data: dict[str, Any], policy: Wave04Policy | None = None
    ) -> Wave04WorkflowRecord:
        self._require_actor(actor)
        _validate_no_unknown_fields(data, ALLOWED_INPUT_FIELDS, "ingest_signal.data")
        self._require_authorization(actor, "public_health.wave04.signal.ingest", "wave04:signal")
        disease = data.get("disease")
        region = data.get("region")
        source_type = data.get("source_type")
        fingerprint_seed = data.get("fingerprint_seed")
        if not isinstance(disease, str) or not disease.strip():
            raise Wave04ValidationError("disease is required")
        if not isinstance(region, str) or not region.strip():
            raise Wave04ValidationError("region is required")
        if source_type not in ALLOWED_SOURCE_TYPES:
            raise Wave04ValidationError(f"invalid source_type: {source_type}")
        if policy is None:
            raise Wave04BlockedError(
                "BLOCKED/NOT APPROVED: missing injected provenance-bearing policy"
            )
        if not isinstance(fingerprint_seed, str) or not fingerprint_seed.strip():
            raise Wave04ValidationError(
                "fingerprint_seed is required for deterministic duplicate detection"
            )

        fingerprint = (
            f"{actor.tenant_id}:{source_type}:{disease}:{region}:{fingerprint_seed}".lower()
        )
        if self.duplicate_repo.fingerprint_exists(actor.tenant_id, fingerprint):
            wf_id = f"WF-DUP-{uuid4().hex[:10]}"
            rec = Wave04WorkflowRecord(
                workflow_id=wf_id,
                tenant_id=actor.tenant_id,
                disease=disease,
                region=region,
                source_type=source_type,
                status="rejected",
                payload={"reason": "duplicate_signal"},
                provenance={"policy": policy.to_dict(), "fingerprint": fingerprint},
                created_at=_now_iso(),
                updated_at=_now_iso(),
            )
            self._workflows[wf_id] = rec
            self._audit(
                actor=actor,
                action="public_health.wave04.signal.duplicate",
                resource_type="wave04_workflow",
                resource_id=wf_id,
                details={"fingerprint": fingerprint},
            )
            raise Wave04DuplicateSignalError("duplicate signal detected")

        wf_id = f"WF-{uuid4().hex[:12]}"
        rec = Wave04WorkflowRecord(
            workflow_id=wf_id,
            tenant_id=actor.tenant_id,
            disease=disease.strip(),
            region=region.strip(),
            source_type=source_type,
            status="signal_received",
            payload={"seed": fingerprint_seed.strip()},
            provenance={"policy": policy.to_dict(), "fingerprint": fingerprint},
            created_at=_now_iso(),
            updated_at=_now_iso(),
        )
        self._workflows[wf_id] = rec
        self.duplicate_repo.record_fingerprint(actor.tenant_id, fingerprint, wf_id)
        self._audit(
            actor=actor,
            action="public_health.wave04.signal.ingest",
            resource_type="wave04_workflow",
            resource_id=wf_id,
            details={"source_type": source_type, "policy_id": policy.policy_id},
        )
        event = NationalDomainEvent(
            event_type="public_health.wave04.signal.ingested",
            aggregate_id=wf_id,
            aggregate_type="wave04_workflow",
            payload={
                "workflow_id": wf_id,
                "disease": rec.disease,
                "region": rec.region,
                "source_type": source_type,
                "policy": policy.to_dict(),
            },
        )
        self._emit_event(actor=actor, event=event)
        return rec

    def validate_signal(
        self, *, actor: Wave04ActorContext, workflow_id: str, notes: str | None = None
    ) -> Wave04WorkflowRecord:
        self._require_actor(actor)
        self._require_authorization(actor, "public_health.wave04.signal.validate", workflow_id)
        rec = self._get_record(workflow_id)
        self._assert_tenant(actor, rec)
        self._transition(rec, "validated")
        rec.payload["validation_notes"] = notes or ""
        self._audit(
            actor=actor,
            action="public_health.wave04.signal.validate",
            resource_type="wave04_workflow",
            resource_id=workflow_id,
            details={"notes": notes or ""},
        )
        event = NationalDomainEvent(
            event_type="public_health.wave04.signal.validated",
            aggregate_id=workflow_id,
            aggregate_type="wave04_workflow",
            payload={"workflow_id": workflow_id},
        )
        self._emit_event(actor=actor, event=event)
        return rec

    def classify_signal(
        self,
        *,
        actor: Wave04ActorContext,
        workflow_id: str,
        classification: dict[str, Any] | None = None,
    ) -> Wave04WorkflowRecord:
        self._require_actor(actor)
        self._require_authorization(actor, "public_health.wave04.signal.classify", workflow_id)
        rec = self._get_record(workflow_id)
        self._assert_tenant(actor, rec)
        self._transition(rec, "classified")
        rec.payload["classification"] = classification or {"level": "routine"}
        self._audit(
            actor=actor,
            action="public_health.wave04.signal.classify",
            resource_type="wave04_workflow",
            resource_id=workflow_id,
            details={"classification": classification or {"level": "routine"}},
        )
        event = NationalDomainEvent(
            event_type="public_health.wave04.signal.classified",
            aggregate_id=workflow_id,
            aggregate_type="wave04_workflow",
            payload={"workflow_id": workflow_id},
        )
        self._emit_event(actor=actor, event=event)
        return rec

    def start_investigation(
        self, *, actor: Wave04ActorContext, workflow_id: str, notes: str | None = None
    ) -> Wave04WorkflowRecord:
        self._require_actor(actor)
        self._require_authorization(actor, "public_health.wave04.investigation.start", workflow_id)
        rec = self._get_record(workflow_id)
        self._assert_tenant(actor, rec)
        self._transition(rec, "investigating")
        rec.payload["investigation_notes"] = notes or ""
        self._audit(
            actor=actor,
            action="public_health.wave04.investigation.start",
            resource_type="wave04_workflow",
            resource_id=workflow_id,
            details={"notes": notes or ""},
        )
        event = NationalDomainEvent(
            event_type="public_health.wave04.investigation.started",
            aggregate_id=workflow_id,
            aggregate_type="wave04_workflow",
            payload={"workflow_id": workflow_id},
        )
        self._emit_event(actor=actor, event=event)
        return rec

    def escalate(
        self, *, actor: Wave04ActorContext, workflow_id: str, reason: str
    ) -> Wave04WorkflowRecord:
        self._require_actor(actor)
        self._require_authorization(actor, "public_health.wave04.escalate", workflow_id)
        rec = self._get_record(workflow_id)
        self._assert_tenant(actor, rec)
        if not reason or not reason.strip():
            raise Wave04ValidationError("reason is required for escalation")
        self._transition(rec, "escalated")
        rec.payload["escalation_reason"] = reason.strip()
        self._audit(
            actor=actor,
            action="public_health.wave04.escalate",
            resource_type="wave04_workflow",
            resource_id=workflow_id,
            details={"reason": reason.strip()},
        )
        event = NationalDomainEvent(
            event_type="public_health.wave04.escalated",
            aggregate_id=workflow_id,
            aggregate_type="wave04_workflow",
            payload={"workflow_id": workflow_id, "reason": reason.strip()},
        )
        self._emit_event(actor=actor, event=event)
        return rec

    def reach_decision_boundary(
        self, *, actor: Wave04ActorContext, workflow_id: str
    ) -> Wave04WorkflowRecord:
        self._require_actor(actor)
        self._require_authorization(actor, "public_health.wave04.decision.boundary", workflow_id)
        rec = self._get_record(workflow_id)
        self._assert_tenant(actor, rec)
        self._transition(rec, "decision_boundary")
        rec.declared_boundary_reached = True
        rec.legal_declaration_created = False
        if self.legal_authority_approval is None:
            self._audit(
                actor=actor,
                action="public_health.wave04.decision.boundary.reached",
                resource_type="wave04_workflow",
                resource_id=workflow_id,
                details={
                    "blocked": True,
                    "reason": "missing_named_legal_authority_approval_object",
                },
            )
            event = NationalDomainEvent(
                event_type="public_health.wave04.decision.boundary.blocked",
                aggregate_id=workflow_id,
                aggregate_type="wave04_workflow",
                payload={
                    "workflow_id": workflow_id,
                    "status": "BLOCKED/NOT APPROVED",
                    "legal_declaration_created": False,
                },
            )
            self._emit_event(actor=actor, event=event)
            raise Wave04BlockedError(
                "BLOCKED/NOT APPROVED: official declaration requires named legal-authority approval object; automation must not set declared_by"
            )
        self._audit(
            actor=actor,
            action="public_health.wave04.decision.boundary.reached",
            resource_type="wave04_workflow",
            resource_id=workflow_id,
            details={
                "approval_id": self.legal_authority_approval.approval_id,
                "legal_authority_name": self.legal_authority_approval.legal_authority_name,
                "legal_declaration_created": False,
                "external_submission": False,
            },
        )
        event = NationalDomainEvent(
            event_type="public_health.wave04.decision.boundary.reached",
            aggregate_id=workflow_id,
            aggregate_type="wave04_workflow",
            payload={
                "workflow_id": workflow_id,
                "approval_id": self.legal_authority_approval.approval_id,
                "legal_declaration_created": False,
                "external_submission": False,
            },
        )
        self._emit_event(actor=actor, event=event)
        return rec

    def notify(
        self, *, actor: Wave04ActorContext, workflow_id: str, notification_payload: dict[str, Any]
    ) -> Wave04WorkflowRecord:
        self._require_actor(actor)
        _validate_no_unknown_fields(
            notification_payload,
            {"recipient", "channel", "message", "dedupe_key"},
            "notification_payload",
        )
        self._require_authorization(actor, "public_health.wave04.notify", workflow_id)
        rec = self._get_record(workflow_id)
        self._assert_tenant(actor, rec)
        recipient = notification_payload.get("recipient")
        channel = notification_payload.get("channel")
        message = notification_payload.get("message")
        dedupe_key = notification_payload.get("dedupe_key")
        if not isinstance(recipient, str) or not recipient.strip():
            raise Wave04ValidationError("notification_payload.recipient is required")
        if not isinstance(channel, str) or not channel.strip():
            raise Wave04ValidationError("notification_payload.channel is required")
        if not isinstance(message, str) or not message.strip():
            raise Wave04ValidationError("notification_payload.message is required")
        if not isinstance(dedupe_key, str) or not dedupe_key.strip():
            raise Wave04ValidationError("notification_payload.dedupe_key is required")
        dedupe_key = dedupe_key.strip()
        notif_log = rec.payload.get("notification_log")
        if not isinstance(notif_log, dict):
            notif_log = {}
            rec.payload["notification_log"] = notif_log
        prior = notif_log.get(dedupe_key)
        if isinstance(prior, dict):
            prior_attempts = int(prior.get("attempts", 1))
            notif_log[dedupe_key] = {
                "attempts": prior_attempts + 1,
                "suppressed_duplicate_dispatch": True,
                "last_seen_at": _now_iso(),
                "recipient": recipient.strip(),
                "channel": channel.strip(),
            }
            rec.payload["last_notification_dedupe_key"] = dedupe_key
            self._audit(
                actor=actor,
                action="public_health.wave04.notify.dedupe_suppressed",
                resource_type="wave04_workflow",
                resource_id=workflow_id,
                details={
                    "dedupe_key": dedupe_key,
                    "channel": channel.strip(),
                    "attempts": prior_attempts + 1,
                },
            )
            if rec.status == "decision_boundary":
                self._transition(rec, "notified")
            elif rec.status != "notified":
                # allow idempotent behavior on later states
                pass
            return rec
        attempts = 1
        outbox_payload = {
            "workflow_id": workflow_id,
            "recipient": recipient.strip(),
            "channel": channel.strip(),
            "message": message.strip(),
            "dedupe_key": dedupe_key,
            "attempt": attempts,
            "attempt_policy": "at_least_once_via_outbox",
        }
        self.outbox_writer(
            self.db,
            event_type="public_health.wave04.notification.dispatch_requested",
            aggregate_type="wave04_workflow",
            aggregate_id=None,
            payload=outbox_payload,
        )
        notif_log[dedupe_key] = {
            "attempts": attempts,
            "suppressed_duplicate_dispatch": False,
            "last_seen_at": _now_iso(),
            "recipient": recipient.strip(),
            "channel": channel.strip(),
        }
        if rec.status == "decision_boundary":
            self._transition(rec, "notified")
        rec.payload["last_notification_dedupe_key"] = dedupe_key
        self._audit(
            actor=actor,
            action="public_health.wave04.notify",
            resource_type="wave04_workflow",
            resource_id=workflow_id,
            details={"dedupe_key": dedupe_key, "channel": channel.strip(), "attempt": attempts},
        )
        event = NationalDomainEvent(
            event_type="public_health.wave04.notification.requested",
            aggregate_id=workflow_id,
            aggregate_type="wave04_workflow",
            payload=outbox_payload,
        )
        self._emit_event(actor=actor, event=event)
        return rec

    def close_workflow(
        self, *, actor: Wave04ActorContext, workflow_id: str, reason: str
    ) -> Wave04WorkflowRecord:
        self._require_actor(actor)
        self._require_authorization(actor, "public_health.wave04.close", workflow_id)
        rec = self._get_record(workflow_id)
        self._assert_tenant(actor, rec)
        if not reason or not reason.strip():
            raise Wave04ValidationError("reason is required to close workflow")
        if rec.status not in {"escalated", "decision_boundary", "notified"}:
            raise Wave04ValidationError(f"cannot close from status: {rec.status}")
        self._transition(rec, "closed")
        rec.closure_reason = reason.strip()
        rec.closure_actor = actor.actor_id
        self._audit(
            actor=actor,
            action="public_health.wave04.close",
            resource_type="wave04_workflow",
            resource_id=workflow_id,
            details={"reason": reason.strip()},
        )
        event = NationalDomainEvent(
            event_type="public_health.wave04.closed",
            aggregate_id=workflow_id,
            aggregate_type="wave04_workflow",
            payload={
                "workflow_id": workflow_id,
                "closure_reason": reason.strip(),
                "declared_over_not_declaration": True,
            },
        )
        self._emit_event(actor=actor, event=event)
        return rec

    def attach_lab_result_reference(
        self, *, actor: Wave04ActorContext, workflow_id: str, lab_result_ref: dict[str, Any]
    ) -> Wave04WorkflowRecord:
        self._require_actor(actor)
        self._require_authorization(actor, "public_health.wave04.lab.attach", workflow_id)
        rec = self._get_record(workflow_id)
        self._assert_tenant(actor, rec)
        validated = build_lab_result_reference_v1(lab_result_ref)
        rec.lab_refs.append(validated)
        self._audit(
            actor=actor,
            action="public_health.wave04.lab.attach",
            resource_type="wave04_workflow",
            resource_id=workflow_id,
            details={
                "lab_result_id": validated.get("lab_result_id"),
                "contract_version": validated.get("contract_version"),
            },
        )
        event = NationalDomainEvent(
            event_type="public_health.wave04.lab.linked",
            aggregate_id=workflow_id,
            aggregate_type="wave04_workflow",
            payload={
                "workflow_id": workflow_id,
                "lab_result_id": validated.get("lab_result_id"),
                "source_event_id": validated.get("source_event_id"),
            },
        )
        self._emit_event(actor=actor, event=event)
        return rec

    def run_indicator_analysis(
        self, *, actor: Wave04ActorContext, workflow_id: str, observed_value: Any = None
    ) -> dict[str, Any]:
        """Run a deterministic indicator gate against injected provenance-bearing policy.

        Decision values:
        - WITHIN_BASELINE
        - THRESHOLD_EXCEEDED
        - INVALID_BASELINE
        """
        self._require_actor(actor)
        self._require_authorization(actor, "public_health.wave04.indicator.analyze", workflow_id)
        rec = self._get_record(workflow_id)
        self._assert_tenant(actor, rec)
        policy_dict = rec.provenance.get("policy")
        if not isinstance(policy_dict, dict):
            raise Wave04BlockedError("BLOCKED/NOT APPROVED: missing provenance-bearing policy")
        if policy_dict.get("kind") != "indicator":
            raise Wave04ValidationError("workflow is not indicator-based")
        baseline = policy_dict.get("baseline")
        thresholds = policy_dict.get("thresholds")
        if not isinstance(baseline, dict) or not isinstance(thresholds, dict):
            raise Wave04ValidationError("INVALID_BASELINE: baseline and thresholds must be objects")
        if (
            "expected_weekly" not in baseline
            and "expected_daily" not in baseline
            and "expected_count" not in baseline
        ):
            raise Wave04ValidationError("INVALID_BASELINE: missing expected baseline metric")
        if (
            "alert" not in thresholds
            and "threshold" not in thresholds
            and "max_allowed" not in thresholds
        ):
            raise Wave04ValidationError("INVALID_BASELINE: missing threshold metric")
        try:
            obs = (
                float(observed_value)
                if observed_value is not None
                else float(rec.payload.get("case_count", 0))
            )
        except (TypeError, ValueError) as exc:
            raise Wave04ValidationError("INVALID_BASELINE: observed_value must be numeric") from exc
        threshold_raw = thresholds.get(
            "alert", thresholds.get("threshold", thresholds.get("max_allowed"))
        )
        try:
            threshold_val = float(threshold_raw)
        except (TypeError, ValueError) as exc:
            raise Wave04ValidationError("INVALID_BASELINE: threshold must be numeric") from exc
        baseline_raw = baseline.get(
            "expected_weekly", baseline.get("expected_daily", baseline.get("expected_count", 0))
        )
        try:
            baseline_val = float(baseline_raw)
        except (TypeError, ValueError) as exc:
            raise Wave04ValidationError(
                "INVALID_BASELINE: baseline expected value must be numeric"
            ) from exc
        decision = "THRESHOLD_EXCEEDED" if obs > threshold_val else "WITHIN_BASELINE"
        result = {
            "workflow_id": workflow_id,
            "policy_id": policy_dict.get("policy_id"),
            "policy_version": policy_dict.get("policy_version"),
            "baseline": baseline,
            "thresholds": thresholds,
            "observed_value": obs,
            "baseline_expected_value": baseline_val,
            "threshold_value": threshold_val,
            "decision": decision,
            "analysis": "deterministic_threshold_gate",
        }
        rec.payload["indicator_decision"] = decision
        self._audit(
            actor=actor,
            action="public_health.wave04.indicator.analyze",
            resource_type="wave04_workflow",
            resource_id=workflow_id,
            details={"policy_id": policy_dict.get("policy_id"), "decision": decision},
        )
        event = NationalDomainEvent(
            event_type="public_health.wave04.indicator.analyzed",
            aggregate_id=workflow_id,
            aggregate_type="wave04_workflow",
            payload=result,
        )
        self._emit_event(actor=actor, event=event)
        return result
