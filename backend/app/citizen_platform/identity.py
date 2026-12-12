from __future__ import annotations

import hashlib
import hmac
import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app._compat import UTC
from app.national.services.citizen_service import CitizenService as NationalCitizenService
from shared.security.encryption import decrypt_national_id, encrypt_national_id
from shared.security.hmac import hmac_sign, hmac_verify

logger = logging.getLogger("gula.citizen.identity")


@dataclass
class IdentityDocument:
    id: str = ""
    citizen_id: str = ""
    document_type: str = ""
    document_number: str = ""
    issuer: str = ""
    issued_at: str = ""
    expires_at: str = ""
    verified: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


_QR_PURPOSE = "emergency_qr_v1"


@dataclass
class EmergencyQR:
    qr_id: str = ""
    citizen_id: str = ""
    token: str = ""
    created_at: str = ""
    expires_at: str = ""
    active: bool = True
    purpose: str = _QR_PURPOSE


@dataclass
class IdentityRecoveryRequest:
    id: str = ""
    citizen_id: str = ""
    method: str = ""
    status: str = "pending"
    verification_token: str = ""
    created_at: str = ""
    resolved_at: str | None = None


class HealthIdentityService:
    def __init__(
        self,
        citizen_service: NationalCitizenService,
        encryption_key: str,
        hmac_key: str,
    ) -> None:
        self._citizen_service = citizen_service
        self._encryption_key = encryption_key
        self._hmac_key = hmac_key

    async def verify_identity(
        self,
        citizen_id: str,
        national_id: str,
    ) -> dict[str, Any]:
        citizen = await self._citizen_service.get_citizen(citizen_id)
        stored_encrypted = citizen.national_id_hash
        if not stored_encrypted:
            return {"verified": False, "reason": "no_national_id_on_file"}
        decrypted = decrypt_national_id(
            stored_encrypted,
            self._encryption_key,
            self._hmac_key,
        )
        if decrypted is None:
            return {"verified": False, "reason": "decryption_failed"}
        return {"verified": decrypted == national_id, "citizen_id": citizen.id}

    async def encrypt_and_store_national_id(
        self,
        citizen_id: str,
        national_id: str,
    ) -> str:
        await self._citizen_service.get_citizen(citizen_id)
        secure_token = encrypt_national_id(
            national_id,
            self._encryption_key,
            self._hmac_key,
        )
        await self._citizen_service.update_citizen(
            citizen_id,
            {"national_id_hash": secure_token},
        )
        return secure_token


class EmergencyQRService:
    def __init__(
        self,
        hmac_key: str,
        qr_expiry_hours: int = 24,
        consumption_store: Any = None,
        clock: Any = None,
    ) -> None:
        if not isinstance(qr_expiry_hours, int) or qr_expiry_hours <= 0:
            raise ValueError("qr_expiry_hours must be a positive integer")
        self._hmac_key = hmac_key
        self._qr_expiry_hours = qr_expiry_hours
        self._consumption_store = consumption_store
        self._clock = clock or (lambda: datetime.now(UTC))
        self._qrs: dict[str, EmergencyQR] = {}

    def _now(self) -> datetime:
        now = self._clock()
        if now.tzinfo is None:
            now = now.replace(tzinfo=UTC)
        return now

    def _store(self) -> Any:
        if self._consumption_store is None:
            # Canonical fail-closed store; injected in tests for determinism.
            from app.security.redis_client import security_store

            self._consumption_store = security_store("emergency QR consumption")
        return self._consumption_store

    @staticmethod
    def _binding_payload(
        qr_id: str,
        citizen_id: str,
        created_at: str,
        expires_at: str,
    ) -> str:
        # The signed payload binds purpose, QR id, citizen and both timestamps.
        # A token issued for one citizen can never be replayed for another.
        return json.dumps(
            {
                "purpose": _QR_PURPOSE,
                "qr_id": qr_id,
                "citizen_id": citizen_id,
                "created_at": created_at,
                "expires_at": expires_at,
            },
            sort_keys=True,
            separators=(",", ":"),
        )

    def generate_qr(self, citizen_id: str) -> EmergencyQR:
        qr_id = str(uuid.uuid4())
        created = self._now()
        # timedelta is mandatory: replace(hour=hour + 24) always raises and
        # silently broke every issuance as hour approached/exceeded midnight.
        expires = created + timedelta(hours=self._qr_expiry_hours)
        created_at = created.isoformat()
        expires_at = expires.isoformat()
        raw = self._binding_payload(qr_id, citizen_id, created_at, expires_at)
        token = hmac_sign(raw, self._hmac_key)
        qr = EmergencyQR(
            qr_id=qr_id,
            citizen_id=citizen_id,
            token=token,
            created_at=created_at,
            expires_at=expires_at,
        )
        self._qrs[qr_id] = qr
        return qr

    def verify_qr_token(
        self,
        qr_id: str,
        token: str,
        *,
        expected_citizen_id: str | None = None,
    ) -> dict[str, Any]:
        """Verify an emergency QR and consume it exactly once (fail closed)."""
        try:
            qr = self._qrs.get(qr_id)
            if not qr:
                return {"valid": False, "reason": "qr_not_found"}
            if expected_citizen_id is not None and not hmac.compare_digest(
                qr.citizen_id,
                expected_citizen_id,
            ):
                return {"valid": False, "reason": "citizen_mismatch"}
            if not isinstance(token, str) or "." not in token:
                return {"valid": False, "reason": "signature_mismatch"}
            data, sig = token.rsplit(".", 1)
            if qr.purpose != _QR_PURPOSE:
                return {"valid": False, "reason": "purpose_mismatch"}
            expected_data = self._binding_payload(
                qr.qr_id,
                qr.citizen_id,
                qr.created_at,
                qr.expires_at,
            )
            if not hmac.compare_digest(data, expected_data):
                return {"valid": False, "reason": "binding_mismatch"}
            if not hmac_verify(data, sig, self._hmac_key):
                return {"valid": False, "reason": "signature_mismatch"}

            key = "emergency-qr:consumed:" + hashlib.sha256(qr_id.encode()).hexdigest()
            if not qr.active:
                # A previously consumed QR is a replay, not a generic deactivation.
                if self._store().get(key) == "1":
                    return {"valid": False, "reason": "qr_replay"}
                return {"valid": False, "reason": "qr_deactivated"}

            expires_at = datetime.fromisoformat(qr.expires_at)
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            if self._now() >= expires_at:
                return {"valid": False, "reason": "qr_expired"}

            ttl = max(1, int((expires_at - self._now()).total_seconds()))
            if not self._store().set_if_absent(key, "1", ex=ttl):
                return {"valid": False, "reason": "qr_replay"}
            # Consumption is authoritative and is reachable from this exact
            # verification path; deactivation alone is no longer sufficient.
            qr.active = False
            return {"valid": True, "citizen_id": qr.citizen_id}
        except Exception:
            logger.warning("Emergency QR verification failed closed")
            return {"valid": False, "reason": "invalid"}

    def deactivate_qr(self, qr_id: str) -> bool:
        qr = self._qrs.get(qr_id)
        if not qr:
            return False
        qr.active = False
        return True


class IdentityRecoveryService:
    def __init__(self) -> None:
        self._requests: dict[str, IdentityRecoveryRequest] = {}

    def create_recovery_request(
        self,
        citizen_id: str,
        method: str,
    ) -> IdentityRecoveryRequest:
        req_id = str(uuid.uuid4())
        token = str(uuid.uuid4()).replace("-", "")
        req = IdentityRecoveryRequest(
            id=req_id,
            citizen_id=citizen_id,
            method=method,
            verification_token=token,
            created_at=datetime.now(UTC).isoformat(),
        )
        self._requests[req_id] = req
        return req

    def verify_recovery_token(self, request_id: str, token: str) -> bool:
        req = self._requests.get(request_id)
        if not req:
            return False
        if req.status != "pending":
            return False
        if req.verification_token == token:
            req.status = "verified"
            req.resolved_at = datetime.now(UTC).isoformat()
            return True
        return False

    def get_recovery_status(self, request_id: str) -> dict[str, Any] | None:
        req = self._requests.get(request_id)
        if not req:
            return None
        return {
            "id": req.id,
            "citizen_id": req.citizen_id,
            "method": req.method,
            "status": req.status,
            "created_at": req.created_at,
            "resolved_at": req.resolved_at,
        }
