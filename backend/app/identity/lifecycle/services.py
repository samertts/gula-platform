from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Protocol

from sqlalchemy.orm import Session

from app._compat import UTC
from app.identity.lifecycle.models import (
    CitizenLifecycle,
    ConsentRecord,
    EnterpriseRegistration,
    EnterpriseRegistrationStep,
    FamilyLink,
    GovernmentAppointment,
    GuardianAccount,
    WorkforceRequest,
)


class EnterpriseRegistrationService:
    def start_registration(
        self, db: Session, org_id: str, submitted_by: str
    ) -> EnterpriseRegistration:
        reg = EnterpriseRegistration(
            uuid=org_id,
            reg_id=org_id,
            organization_id=org_id,
            status="draft",
            submitted_by=submitted_by,
            submitted_at=datetime.now(UTC),
            current_step="license_validation",
            is_active=True,
        )
        db.add(reg)
        self._add_step(db, reg.id, "license_validation", performed_by=submitted_by)
        db.flush()
        return reg

    def validate_license(
        self, db: Session, reg_id: str, license_document: str, validated_by: str
    ) -> EnterpriseRegistration:
        reg = self._get_registration(db, reg_id)
        reg.license_document = license_document
        reg.license_validated_at = datetime.now(UTC)
        reg.license_validated_by = validated_by
        reg.status = "license_validated"
        reg.current_step = "inspection"
        reg.is_active = True
        self._complete_step(db, reg.id, "license_validation", performed_by=validated_by)
        self._add_step(db, reg.id, "inspection", performed_by=validated_by)
        db.flush()
        return reg

    def submit_inspection(
        self, db: Session, reg_id: str, inspection_report: dict[str, Any], inspected_by: str
    ) -> EnterpriseRegistration:
        reg = self._get_registration(db, reg_id)
        reg.inspection_report = inspection_report
        reg.inspected_at = datetime.now(UTC)
        reg.inspected_by = inspected_by
        reg.status = "inspected"
        reg.current_step = "risk_assessment"
        reg.is_active = True
        self._complete_step(db, reg.id, "inspection", performed_by=inspected_by)
        self._add_step(db, reg.id, "risk_assessment", performed_by=inspected_by)
        db.flush()
        return reg

    def assess_risk(
        self, db: Session, reg_id: str, risk_assessment: dict[str, Any], risk_score: int
    ) -> EnterpriseRegistration:
        reg = self._get_registration(db, reg_id)
        reg.risk_assessment = risk_assessment
        reg.risk_score = risk_score
        reg.risk_assessed_at = datetime.now(UTC)
        reg.status = "risk_assessed"
        reg.current_step = "approval"
        reg.is_active = True
        self._complete_step(
            db, reg.id, "risk_assessment", performed_by=risk_assessment.get("assessed_by")
        )
        self._add_step(db, reg.id, "approval")
        db.flush()
        return reg

    def approve_registration(
        self, db: Session, reg_id: str, approved_by: str
    ) -> EnterpriseRegistration:
        reg = self._get_registration(db, reg_id)
        reg.approved_by = approved_by
        reg.approved_at = datetime.now(UTC)
        reg.certificate_id = f"CERT-{reg.reg_id}-{int(datetime.now(UTC).timestamp())}"
        reg.status = "approved"
        reg.current_step = "certificate_issued"
        reg.is_active = True
        self._complete_step(db, reg.id, "approval", performed_by=approved_by)
        self._add_step(
            db,
            reg.id,
            "certificate_issued",
            performed_by=approved_by,
            output={"certificate_id": reg.certificate_id},
        )
        db.flush()
        return reg

    def reject_registration(self, db: Session, reg_id: str, reason: str) -> EnterpriseRegistration:
        reg = self._get_registration(db, reg_id)
        reg.rejection_reason = reason
        reg.status = "rejected"
        reg.is_active = False
        self._complete_step(db, reg.id, reg.current_step or "rejected", output={"reason": reason})
        db.flush()
        return reg

    def get_registration_status(self, db: Session, org_id: str) -> EnterpriseRegistration | None:
        return (
            db.query(EnterpriseRegistration)
            .filter(
                EnterpriseRegistration.organization_id == org_id,
                EnterpriseRegistration.is_active,
            )
            .order_by(EnterpriseRegistration.created_at.desc())
            .first()
        )

    def _get_registration(self, db: Session, reg_id: str) -> EnterpriseRegistration:
        reg = (
            db.query(EnterpriseRegistration)
            .filter(
                EnterpriseRegistration.reg_id == reg_id,
            )
            .first()
        )
        if not reg:
            raise ValueError(f"EnterpriseRegistration not found: reg_id={reg_id}")
        return reg

    def _add_step(
        self,
        db: Session,
        reg_pk: str,
        step_name: str,
        performed_by: str | None = None,
        output: dict[str, Any] | None = None,
    ) -> EnterpriseRegistrationStep:
        step = EnterpriseRegistrationStep(
            uuid=step_name,
            step_id=f"{reg_pk}-{step_name}",
            reg_id=reg_pk,
            step_name=step_name,
            status="in_progress",
            started_at=datetime.now(UTC),
            performed_by=performed_by,
            output=output,
            is_active=True,
        )
        db.add(step)
        return step

    def _complete_step(
        self,
        db: Session,
        reg_pk: str,
        step_name: str,
        performed_by: str | None = None,
        output: dict[str, Any] | None = None,
    ) -> None:
        step = (
            db.query(EnterpriseRegistrationStep)
            .filter(
                EnterpriseRegistrationStep.reg_id == reg_pk,
                EnterpriseRegistrationStep.step_name == step_name,
            )
            .order_by(EnterpriseRegistrationStep.created_at.desc())
            .first()
        )
        if step:
            step.status = "completed"
            step.completed_at = datetime.now(UTC)
            step.performed_by = performed_by or step.performed_by
            if output:
                step.output = output


class WorkforceService:
    def request_employee(
        self,
        db: Session,
        request_id: str,
        request_type: str,
        requesting_org_id: str,
        requested_by: str,
        person_id: str | None = None,
    ) -> WorkforceRequest:
        req = WorkforceRequest(
            uuid=request_id,
            request_id=request_id,
            request_type=request_type,
            requesting_org_id=requesting_org_id,
            requested_by=requested_by,
            person_id=person_id,
            status="draft",
            is_active=True,
        )
        db.add(req)
        db.flush()
        return req

    def validate_national_id(
        self, db: Session, request_id: str, national_id_hash: str
    ) -> WorkforceRequest:
        req = self._get_request(db, request_id)
        req.national_id_hash = national_id_hash
        req.status = "national_id_validated"
        db.flush()
        return req

    def validate_license(
        self, db: Session, request_id: str, license_number: str
    ) -> WorkforceRequest:
        req = self._get_request(db, request_id)
        req.license_number = license_number
        req.status = "license_validated"
        db.flush()
        return req

    def check_conflicts(
        self, db: Session, request_id: str, conflict_report: dict[str, Any] | None = None
    ) -> WorkforceRequest:
        req = self._get_request(db, request_id)
        req.conflict_report = conflict_report or {}
        req.status = "conflict_checked"
        db.flush()
        return req

    def approve_request(self, db: Session, request_id: str, approved_by: str) -> WorkforceRequest:
        req = self._get_request(db, request_id)
        req.approved_by = approved_by
        req.approved_at = datetime.now(UTC)
        req.status = "approved"
        db.flush()
        return req

    def activate_account(self, db: Session, request_id: str) -> WorkforceRequest:
        req = self._get_request(db, request_id)
        req.activated_at = datetime.now(UTC)
        req.status = "activated"
        db.flush()
        return req

    def terminate_employment(self, db: Session, request_id: str, reason: str) -> WorkforceRequest:
        req = self._get_request(db, request_id)
        req.termination_reason = reason
        req.status = "terminated"
        req.is_active = False
        db.flush()
        return req

    def get_request_status(self, db: Session, request_id: str) -> WorkforceRequest | None:
        return (
            db.query(WorkforceRequest)
            .filter(
                WorkforceRequest.request_id == request_id,
            )
            .first()
        )

    def preserve_history(self, db: Session, person_id: str) -> list[WorkforceRequest]:
        requests = (
            db.query(WorkforceRequest)
            .filter(
                WorkforceRequest.person_id == person_id,
            )
            .all()
        )
        for req in requests:
            req.historical_preserved = True
        db.flush()
        return requests

    def _get_request(self, db: Session, request_id: str) -> WorkforceRequest:
        req = (
            db.query(WorkforceRequest)
            .filter(
                WorkforceRequest.request_id == request_id,
            )
            .first()
        )
        if not req:
            raise ValueError(f"WorkforceRequest not found: request_id={request_id}")
        return req


class GovernmentHRService:
    def create_appointment(
        self,
        db: Session,
        appointment_id: str,
        person_id: str,
        organization_id: str,
        hr_reference: str,
        appointment_type: str,
        position: str | None = None,
        grade: str | None = None,
        salary_scale: str | None = None,
        department: str | None = None,
        start_date: datetime | None = None,
    ) -> GovernmentAppointment:
        existing = (
            db.query(GovernmentAppointment)
            .filter(
                GovernmentAppointment.hr_reference == hr_reference,
            )
            .first()
        )
        if existing:
            raise ValueError(
                f"GovernmentAppointment with hr_reference={hr_reference} already exists"
            )

        appt = GovernmentAppointment(
            uuid=appointment_id,
            appointment_id=appointment_id,
            person_id=person_id,
            organization_id=organization_id,
            hr_reference=hr_reference,
            appointment_type=appointment_type,
            position=position,
            grade=grade,
            salary_scale=salary_scale,
            department=department,
            start_date=start_date,
            status="draft",
            is_active=True,
        )
        db.add(appt)
        db.flush()
        return appt

    def approve_appointment(
        self, db: Session, appointment_id: str, approved_by: str
    ) -> GovernmentAppointment:
        appt = self._get_appointment(db, appointment_id)
        appt.hr_approved_by = approved_by
        appt.hr_approved_at = datetime.now(UTC)
        appt.status = "hr_approved"
        db.flush()
        return appt

    def create_identity(self, db: Session, appointment_id: str) -> GovernmentAppointment:
        appt = self._get_appointment(db, appointment_id)
        if appt.status not in ("hr_approved", "identity_created"):
            raise ValueError(
                f"Cannot create identity: status is {appt.status}, expected hr_approved"
            )
        appt.identity_created = True
        appt.status = "identity_created"
        db.flush()
        return appt

    def issue_credential(self, db: Session, appointment_id: str) -> GovernmentAppointment:
        appt = self._get_appointment(db, appointment_id)
        if not appt.identity_created:
            raise ValueError("Cannot issue credential before identity is created")
        appt.credential_issued = True
        appt.status = "credential_issued"
        db.flush()
        return appt

    def activate_account(self, db: Session, appointment_id: str) -> GovernmentAppointment:
        appt = self._get_appointment(db, appointment_id)
        if not appt.credential_issued:
            raise ValueError("Cannot activate account before credential is issued")
        appt.account_activated = True
        appt.status = "activated"
        db.flush()
        return appt

    def assign_permissions(
        self, db: Session, appointment_id: str, permissions: dict[str, Any] | None = None
    ) -> GovernmentAppointment:
        appt = self._get_appointment(db, appointment_id)
        if not appt.account_activated:
            raise ValueError("Cannot assign permissions before account is activated")
        appt.permissions_assigned = True
        appt.status = "active"
        db.flush()
        return appt

    def promote(
        self,
        db: Session,
        appointment_id: str,
        new_position: str,
        new_grade: str,
        promoted_by: str | None = None,
    ) -> GovernmentAppointment:
        appt = self._get_appointment(db, appointment_id)
        history = appt.promotion_history or []
        history.append(
            {
                "from_position": appt.position,
                "from_grade": appt.grade,
                "to_position": new_position,
                "to_grade": new_grade,
                "promoted_by": promoted_by,
                "promoted_at": datetime.now(UTC).isoformat(),
            }
        )
        appt.promotion_history = history
        appt.position = new_position
        appt.grade = new_grade
        appt.status = "promoted"
        db.flush()
        return appt

    def transfer(
        self,
        db: Session,
        appointment_id: str,
        new_org_id: str | None = None,
        new_dept: str | None = None,
        transferred_by: str | None = None,
    ) -> GovernmentAppointment:
        appt = self._get_appointment(db, appointment_id)
        history = appt.transfer_history or []
        history.append(
            {
                "from_org": appt.organization_id,
                "from_dept": appt.department,
                "to_org": new_org_id,
                "to_dept": new_dept,
                "transferred_by": transferred_by,
                "transferred_at": datetime.now(UTC).isoformat(),
            }
        )
        appt.transfer_history = history
        if new_org_id:
            appt.organization_id = new_org_id
        if new_dept:
            appt.department = new_dept
        appt.status = "transferred"
        db.flush()
        return appt

    def retire(
        self, db: Session, appointment_id: str, retirement_date: datetime
    ) -> GovernmentAppointment:
        appt = self._get_appointment(db, appointment_id)
        appt.end_date = retirement_date
        appt.status = "retired"
        appt.is_active = False
        db.flush()
        return appt

    def _get_appointment(self, db: Session, appointment_id: str) -> GovernmentAppointment:
        appt = (
            db.query(GovernmentAppointment)
            .filter(
                GovernmentAppointment.appointment_id == appointment_id,
            )
            .first()
        )
        if not appt:
            raise ValueError(f"GovernmentAppointment not found: appointment_id={appointment_id}")
        return appt


class ChallengeStore(Protocol):
    """Minimal surface shared by the canonical security store and test fakes."""

    def set(self, key: str, value: str, ex: int | None = None) -> None: ...

    def get(self, key: str) -> str | None: ...

    def set_if_absent(self, key: str, value: str, ex: int | None = None) -> bool: ...

    def incr(self, key: str) -> int: ...

    def expire(self, key: str, seconds: int) -> None: ...

    def delete(self, key: str) -> None: ...


class OtpError(ValueError):
    """Base class for fail-closed OTP failures."""


class OtpChallengeError(OtpError):
    """Invalid, expired, replayed or rate-limited challenge."""


class OtpAuthorizationError(OtpError):
    """Missing or mismatched actor/tenant scope."""


@dataclass(frozen=True)
class CitizenOtpChallenge:
    challenge_id: str
    citizen_id: str
    actor_id: str
    tenant_id: str
    code_hash: str
    salt: str
    expires_at: str
    purpose: str


@dataclass(frozen=True)
class OtpSendResult:
    citizen: CitizenLifecycle
    challenge_id: str


_OTP_PURPOSE = "citizen_lifecycle_otp"
_OTP_CODE_LENGTH = 6
_OTP_TTL_SECONDS = 300
_OTP_MAX_ATTEMPTS = 5
_OTP_SEND_LIMIT = 3
_OTP_SEND_WINDOW_SECONDS = 900
_OTP_CODE_RE = re.compile(r"^\d{6}$")


def _otp_namespace(*parts: str) -> str:
    # Hashing the tuple avoids delimiter injection through identifiers.
    raw = json.dumps(parts, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def _otp_key(citizen_id: str, actor_id: str, tenant_id: str) -> str:
    return "otp:lifecycle:" + _otp_namespace(tenant_id, actor_id, citizen_id)


def _otp_code_hash(salt: str, code: str) -> str:
    return hashlib.sha256(f"{salt}:{code}".encode("ascii")).hexdigest()


def _require_otp_scope(actor_id: str | None, tenant_id: str | None) -> tuple[str, str]:
    if not isinstance(actor_id, str) or not actor_id:
        raise OtpAuthorizationError("OTP requires an authenticated actor scope")
    if not isinstance(tenant_id, str) or not tenant_id:
        raise OtpAuthorizationError("OTP requires a tenant scope")
    return actor_id, tenant_id


class CitizenService:
    def __init__(
        self,
        challenge_store: ChallengeStore | None = None,
        *,
        clock: Any = None,
        otp_ttl_seconds: int = _OTP_TTL_SECONDS,
        max_otp_attempts: int = _OTP_MAX_ATTEMPTS,
        otp_send_limit: int = _OTP_SEND_LIMIT,
    ) -> None:
        self._challenge_store = challenge_store
        self._clock = clock or (lambda: datetime.now(UTC))
        self._otp_ttl_seconds = otp_ttl_seconds
        self._max_otp_attempts = max_otp_attempts
        self._otp_send_limit = otp_send_limit

    def _store(self) -> ChallengeStore:
        if self._challenge_store is None:
            # Canonical, fail-closed security state. Import is lazy so unit
            # tests can inject a deterministic store without touching Redis.
            from app.security.redis_client import security_store

            self._challenge_store = security_store("citizen lifecycle OTP")
        return self._challenge_store

    def _audit_otp(
        self,
        db: Session,
        citizen: CitizenLifecycle,
        *,
        actor_id: str,
        tenant_id: str,
        challenge_id: str,
        outcome: str,
        reason: str = "",
    ) -> None:
        from app.services.audit_service import log_action

        log_action(
            db,
            action="niam.citizen.otp",
            resource_type="niam_citizen_otp",
            resource_id=getattr(citizen, "id", None),
            user_role="niam_control_plane",
            details={
                "outcome": outcome,
                "reason": reason,
                "actor_id": actor_id,
                "tenant_id": tenant_id,
                "challenge_id": challenge_id,
                "citizen_id": citizen.citizen_id,
            },
        )

    async def register_citizen(
        self, db: Session, person_id: str, citizen_id: str | None = None
    ) -> CitizenLifecycle:
        cid = citizen_id or person_id
        citizen = CitizenLifecycle(
            uuid=cid,
            citizen_id=cid,
            person_id=person_id,
            status="registered",
            registration_date=datetime.now(UTC),
            is_active=True,
        )
        db.add(citizen)
        db.flush()
        return citizen

    async def send_otp(
        self,
        db: Session,
        citizen_id: str,
        *,
        actor_id: str | None = None,
        tenant_id: str | None = None,
    ) -> OtpSendResult:
        """Issue a single-use, actor/tenant-bound OTP challenge.

        The code itself is never logged, stored in the lifecycle row, or
        returned to the caller. Only its salted digest lives in the canonical
        challenge store, which is shared across workers.
        """
        actor_id, tenant_id = _require_otp_scope(actor_id, tenant_id)
        citizen = self._get_citizen(db, citizen_id)
        if not citizen.is_active or citizen.status in {"deactivated", "deceased"}:
            raise OtpAuthorizationError("OTP cannot be issued for an inactive citizen")

        store = self._store()
        key = _otp_key(citizen_id, actor_id, tenant_id)
        send_key = f"{key}:send_count"
        sends = store.incr(send_key)
        store.expire(send_key, _OTP_SEND_WINDOW_SECONDS)
        if sends > self._otp_send_limit:
            self._audit_otp(
                db,
                citizen,
                actor_id=actor_id,
                tenant_id=tenant_id,
                challenge_id="",
                outcome="denied",
                reason="send_rate_limit",
            )
            raise OtpChallengeError("OTP send rate limit exceeded")

        now = self._clock()
        code = f"{secrets.randbelow(10**_OTP_CODE_LENGTH):0{_OTP_CODE_LENGTH}d}"
        salt = secrets.token_hex(16)
        challenge = CitizenOtpChallenge(
            challenge_id=str(uuid.uuid4()),
            citizen_id=citizen_id,
            actor_id=actor_id,
            tenant_id=tenant_id,
            code_hash=_otp_code_hash(salt, code),
            salt=salt,
            expires_at=(now + timedelta(seconds=self._otp_ttl_seconds)).isoformat(),
            purpose=_OTP_PURPOSE,
        )
        store.set(key, json.dumps(challenge.__dict__, sort_keys=True), ex=self._otp_ttl_seconds)
        # A new ceremony invalidates any prior claim for this scope.
        store.delete(f"{key}:consumed")
        store.delete(f"{key}:attempts")

        citizen.otp_sent_at = now
        citizen.status = "otp_sent"
        db.flush()
        self._audit_otp(
            db,
            citizen,
            actor_id=actor_id,
            tenant_id=tenant_id,
            challenge_id=challenge.challenge_id,
            outcome="sent",
        )
        return OtpSendResult(citizen=citizen, challenge_id=challenge.challenge_id)

    async def verify_otp(
        self,
        db: Session,
        citizen_id: str,
        *,
        code: str,
        challenge_id: str,
        actor_id: str | None = None,
        tenant_id: str | None = None,
    ) -> CitizenLifecycle:
        """Verify possession of a server-issued OTP, consuming it exactly once."""
        actor_id, tenant_id = _require_otp_scope(actor_id, tenant_id)
        if not isinstance(code, str) or not _OTP_CODE_RE.fullmatch(code):
            raise OtpChallengeError("Invalid OTP code format")
        if not isinstance(challenge_id, str) or not challenge_id:
            raise OtpChallengeError("Invalid OTP challenge identifier")

        citizen = self._get_citizen(db, citizen_id)
        if not citizen.is_active or citizen.status in {"deactivated", "deceased"}:
            raise OtpAuthorizationError("OTP cannot be verified for an inactive citizen")

        store = self._store()
        key = _otp_key(citizen_id, actor_id, tenant_id)
        # A consumed challenge is replay even though its live key was deleted.
        if store.get(f"{key}:consumed") == "1":
            raise OtpChallengeError("OTP challenge has already been used")
        raw = store.get(key)
        if not raw:
            raise OtpChallengeError("OTP challenge is missing or expired")
        try:
            data = json.loads(raw)
            challenge = CitizenOtpChallenge(**data)
        except (TypeError, ValueError):
            store.delete(key)
            raise OtpChallengeError("OTP challenge is malformed") from None

        now = self._clock()
        if challenge.purpose != _OTP_PURPOSE:
            raise OtpChallengeError("OTP challenge purpose mismatch")
        if not hmac.compare_digest(challenge.citizen_id, citizen_id):
            raise OtpChallengeError("OTP challenge citizen mismatch")
        if not hmac.compare_digest(challenge.actor_id, actor_id):
            raise OtpAuthorizationError("OTP challenge actor mismatch")
        if not hmac.compare_digest(challenge.tenant_id, tenant_id):
            raise OtpAuthorizationError("OTP challenge tenant mismatch")
        if not hmac.compare_digest(challenge.challenge_id, challenge_id):
            raise OtpChallengeError("OTP challenge identifier mismatch")
        try:
            expires_at = datetime.fromisoformat(challenge.expires_at)
        except ValueError:
            store.delete(key)
            raise OtpChallengeError("OTP challenge expiry is malformed") from None
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if now >= expires_at:
            store.delete(key)
            raise OtpChallengeError("OTP challenge expired")

        attempts_key = f"{key}:attempts"
        attempts = store.incr(attempts_key)
        store.expire(attempts_key, self._otp_ttl_seconds)
        if attempts > self._max_otp_attempts:
            store.delete(key)
            self._audit_otp(
                db,
                citizen,
                actor_id=actor_id,
                tenant_id=tenant_id,
                challenge_id=challenge_id,
                outcome="denied",
                reason="attempt_limit",
            )
            raise OtpChallengeError("OTP attempt limit exceeded")

        computed = _otp_code_hash(challenge.salt, code)
        if not hmac.compare_digest(computed, challenge.code_hash):
            self._audit_otp(
                db,
                citizen,
                actor_id=actor_id,
                tenant_id=tenant_id,
                challenge_id=challenge_id,
                outcome="denied",
                reason="invalid_code",
            )
            raise OtpChallengeError("Invalid OTP code")

        if not store.set_if_absent(
            f"{key}:consumed",
            "1",
            ex=self._otp_ttl_seconds,
        ):
            self._audit_otp(
                db,
                citizen,
                actor_id=actor_id,
                tenant_id=tenant_id,
                challenge_id=challenge_id,
                outcome="denied",
                reason="replay",
            )
            raise OtpChallengeError("OTP challenge has already been used")

        store.delete(key)
        store.delete(attempts_key)
        citizen.otp_verified_at = now
        citizen.status = "otp_verified"
        db.flush()
        self._audit_otp(
            db,
            citizen,
            actor_id=actor_id,
            tenant_id=tenant_id,
            challenge_id=challenge_id,
            outcome="verified",
        )
        return citizen

    async def verify_identity(
        self, db: Session, citizen_id: str, verified_by: str
    ) -> CitizenLifecycle:
        citizen = self._get_citizen(db, citizen_id)
        citizen.identity_verified_at = datetime.now(UTC)
        citizen.document_verification = citizen.document_verification or {}
        citizen.document_verification["verified_by"] = verified_by
        citizen.document_verification["verified_at"] = datetime.now(UTC).isoformat()
        citizen.status = "identity_verified"
        db.flush()
        return citizen

    async def issue_health_id(
        self, db: Session, citizen_id: str, health_id: str
    ) -> CitizenLifecycle:
        citizen = self._get_citizen(db, citizen_id)
        citizen.health_id = health_id
        citizen.status = "health_id_issued"
        db.flush()
        return citizen

    async def link_guardian(
        self,
        db: Session,
        citizen_id: str,
        guardian_person_id: str,
        relationship: str,
    ) -> GuardianAccount:
        citizen = self._get_citizen(db, citizen_id)
        guardian = GuardianAccount(
            uuid=f"{citizen_id}-guardian-{guardian_person_id}",
            guardian_id=f"{citizen_id}-guardian-{guardian_person_id}",
            guardian_person_id=guardian_person_id,
            dependent_person_id=citizen.person_id,
            relationship=relationship,
            guardian_type=relationship,
            start_date=datetime.now(UTC),
            status="active",
            is_active=True,
        )
        citizen.guardian_person_id = guardian_person_id
        citizen.status = "guardian_linked"
        db.add(guardian)
        db.flush()
        return guardian

    async def link_family_member(
        self,
        db: Session,
        citizen_id: str,
        relative_id: str,
        relationship: str,
    ) -> FamilyLink:
        citizen = self._get_citizen(db, citizen_id)
        link = FamilyLink(
            uuid=f"{citizen_id}-fam-{relative_id}",
            link_id=f"{citizen_id}-fam-{relative_id}",
            person_id=citizen.person_id,
            relative_person_id=relative_id,
            relationship=relationship,
            emergency_contact=False,
            consent_sharing=False,
            is_active=True,
        )
        citizen.status = "family_linked"
        db.add(link)
        db.flush()
        return link

    async def record_consent(
        self,
        db: Session,
        citizen_id: str,
        consent_type: str,
        granted_to: str | None = None,
        scope: dict[str, Any] | None = None,
    ) -> ConsentRecord:
        citizen = self._get_citizen(db, citizen_id)
        consent = ConsentRecord(
            uuid=f"{citizen_id}-consent-{consent_type}",
            consent_id=f"{citizen_id}-consent-{consent_type}",
            person_id=citizen.person_id,
            consent_type=consent_type,
            granted_to=granted_to,
            granted_at=datetime.now(UTC),
            scope=scope,
            status="active",
            is_active=True,
        )
        db.add(consent)
        db.flush()
        return consent

    async def deactivate(self, db: Session, citizen_id: str, reason: str) -> CitizenLifecycle:
        citizen = self._get_citizen(db, citizen_id)
        citizen.deactivated_at = datetime.now(UTC)
        citizen.deactivation_reason = reason
        citizen.status = "deactivated"
        citizen.is_active = False
        db.flush()
        return citizen

    async def record_death(
        self,
        db: Session,
        citizen_id: str,
        death_date: datetime,
        death_certificate_id: str,
    ) -> CitizenLifecycle:
        citizen = self._get_citizen(db, citizen_id)
        citizen.deceased_at = death_date
        citizen.death_certificate_id = death_certificate_id
        citizen.status = "deceased"
        citizen.is_active = False
        db.flush()
        return citizen

    async def get_citizen_status(self, db: Session, person_id: str) -> CitizenLifecycle | None:
        return (
            db.query(CitizenLifecycle)
            .filter(
                CitizenLifecycle.person_id == person_id,
            )
            .order_by(CitizenLifecycle.created_at.desc())
            .first()
        )

    def _get_citizen(self, db: Session, citizen_id: str) -> CitizenLifecycle:
        citizen = (
            db.query(CitizenLifecycle)
            .filter(
                CitizenLifecycle.citizen_id == citizen_id,
            )
            .first()
        )
        if not citizen:
            raise ValueError(f"CitizenLifecycle not found: citizen_id={citizen_id}")
        return citizen


class GuardianService:
    def create_guardianship(
        self,
        db: Session,
        guardian_id: str,
        guardian_person_id: str,
        dependent_person_id: str,
        relationship: str,
        guardian_type: str,
    ) -> GuardianAccount:
        guardian = GuardianAccount(
            uuid=guardian_id,
            guardian_id=guardian_id,
            guardian_person_id=guardian_person_id,
            dependent_person_id=dependent_person_id,
            relationship=relationship,
            guardian_type=guardian_type,
            start_date=datetime.now(UTC),
            status="active",
            is_active=True,
        )
        db.add(guardian)
        db.flush()
        return guardian

    def terminate_guardianship(self, db: Session, guardian_id: str, reason: str) -> GuardianAccount:
        guardian = self._get_guardian(db, guardian_id)
        guardian.end_date = datetime.now(UTC)
        guardian.status = "terminated"
        guardian.is_active = False
        db.flush()
        return guardian

    def get_dependents(self, db: Session, guardian_person_id: str) -> list[GuardianAccount]:
        return (
            db.query(GuardianAccount)
            .filter(
                GuardianAccount.guardian_person_id == guardian_person_id,
                GuardianAccount.is_active,
            )
            .all()
        )

    def get_guardians(self, db: Session, dependent_person_id: str) -> list[GuardianAccount]:
        return (
            db.query(GuardianAccount)
            .filter(
                GuardianAccount.dependent_person_id == dependent_person_id,
                GuardianAccount.is_active,
            )
            .all()
        )

    def delegate_access(
        self,
        db: Session,
        guardian_id: str,
        access_permissions: dict[str, Any],
    ) -> GuardianAccount:
        guardian = self._get_guardian(db, guardian_id)
        guardian.delegated_access = access_permissions
        db.flush()
        return guardian

    def verify_guardianship(
        self, db: Session, guardian_id: str, verified_by: str
    ) -> GuardianAccount:
        guardian = self._get_guardian(db, guardian_id)
        guardian.verified_by = verified_by
        guardian.verified_at = datetime.now(UTC)
        db.flush()
        return guardian

    def _get_guardian(self, db: Session, guardian_id: str) -> GuardianAccount:
        guardian = (
            db.query(GuardianAccount)
            .filter(
                GuardianAccount.guardian_id == guardian_id,
            )
            .first()
        )
        if not guardian:
            raise ValueError(f"GuardianAccount not found: guardian_id={guardian_id}")
        return guardian
