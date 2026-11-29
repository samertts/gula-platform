"""Wave 04 Workstream B — synthetic, versioned KIMADIA adapter contract only.

This is NOT an integration.  It performs no network I/O, stores no credential,
uses no real identifier and makes no claim about a KIMADIA system or any external
contract.  It exists solely to freeze a synthetic v1 payload shape for review.

Approval status: ``BLOCKED / NOT APPROVED`` until a named external contract owner
and Legal, Privacy, Security and Architecture approvals are recorded.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field, fields
from enum import StrEnum
from typing import Any

KIMADIA_CONTRACT_VERSION = "v1-synthetic"
KIMADIA_APPROVAL_STATUS = "BLOCKED / NOT APPROVED"
KIMADIA_NO_TRANSPORT = "none"

__all__ = [
    "KIMADIA_APPROVAL_STATUS",
    "KIMADIA_CONTRACT_VERSION",
    "KIMADIA_NO_TRANSPORT",
    "KimadiaContractError",
    "KimadiaExternalDispense",
    "KimadiaExternalPrescription",
    "KimadiaPayload",
    "build_dispense_payload",
    "build_prescription_payload",
    "synthetic_external_reference",
]


class KimadiaContractError(ValueError):
    """Raised when a payload would leave the synthetic v1 allowlist."""


class KimadiaRecordStatus(StrEnum):
    SYNTHETIC = "synthetic"
    BLOCKED = "blocked"


@dataclass(frozen=True, slots=True)
class KimadiaPayload:
    """Transport-free envelope; every value is synthetic and reviewable."""

    contract_version: str = KIMADIA_CONTRACT_VERSION
    approval_status: str = KIMADIA_APPROVAL_STATUS
    transport: str = KIMADIA_NO_TRANSPORT
    network_calls: int = 0
    source_service: str = "wave04.synthetic"
    record_status: KimadiaRecordStatus = KimadiaRecordStatus.BLOCKED
    payload: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["record_status"] = self.record_status.value
        data["payload"] = dict(self.payload)
        return data


@dataclass(frozen=True, slots=True)
class KimadiaExternalPrescription:
    """Synthetic external representation of a prescription reference."""

    external_prescription_id: str
    external_facility_id: str
    contract_version: str = KIMADIA_CONTRACT_VERSION
    record_status: KimadiaRecordStatus = KimadiaRecordStatus.SYNTHETIC

    @classmethod
    def from_internal_ids(
        cls,
        *,
        prescription_id: str,
        facility_id: str,
    ) -> KimadiaExternalPrescription:
        return cls(
            external_prescription_id=synthetic_external_reference("prescription", prescription_id),
            external_facility_id=synthetic_external_reference("facility", facility_id),
        )


@dataclass(frozen=True, slots=True)
class KimadiaExternalDispense:
    """Synthetic external representation of a dispense reference."""

    external_dispense_id: str
    external_prescription_id: str
    quantity: int
    contract_version: str = KIMADIA_CONTRACT_VERSION
    record_status: KimadiaRecordStatus = KimadiaRecordStatus.SYNTHETIC

    @classmethod
    def from_internal_ids(
        cls,
        *,
        dispense_id: str,
        prescription_id: str,
        quantity: int,
    ) -> KimadiaExternalDispense:
        if quantity <= 0:
            raise KimadiaContractError("synthetic dispense quantity must be positive")
        return cls(
            external_dispense_id=synthetic_external_reference("dispense", dispense_id),
            external_prescription_id=synthetic_external_reference("prescription", prescription_id),
            quantity=quantity,
        )


def synthetic_external_reference(kind: str, internal_id: str) -> str:
    """Map an internal identifier to a non-reversible synthetic external token.

    The internal identifier is hashed locally; it is never copied into the
    external payload and no lookup or remote call is performed.
    """
    if not internal_id or not isinstance(internal_id, str):
        raise KimadiaContractError("internal identifier must be a non-empty string")
    if kind not in {"prescription", "facility", "dispense"}:
        raise KimadiaContractError("unknown synthetic reference kind")
    digest = hashlib.sha256(f"{kind}:{internal_id}".encode()).hexdigest()[:16]
    return f"SYN-KIMADIA-{kind.upper()}-{digest}"


def build_prescription_payload(
    *,
    prescription_id: str,
    facility_id: str,
    lifecycle_state: str,
    allowed_fields: Mapping[str, Any] | None = None,
) -> KimadiaPayload:
    """Return a versioned, synthetic prescription payload; never transmit it."""
    if not prescription_id or not facility_id:
        raise KimadiaContractError("prescription_id and facility_id are required")
    if not lifecycle_state:
        raise KimadiaContractError("lifecycle_state is required")
    external = KimadiaExternalPrescription.from_internal_ids(
        prescription_id=prescription_id,
        facility_id=facility_id,
    )
    extras = dict(allowed_fields or {})
    unknown = set(extras) - {"policy_status", "tenant_token"}
    if unknown:
        raise KimadiaContractError(f"unknown synthetic payload fields: {sorted(unknown)}")
    record = asdict(external)
    record["record_status"] = external.record_status.value
    record["lifecycle_state"] = lifecycle_state
    record.update(extras)
    return KimadiaPayload(payload=record)


def build_dispense_payload(
    *,
    dispense_id: str,
    prescription_id: str,
    quantity: int,
    lifecycle_state: str,
    allowed_fields: Mapping[str, Any] | None = None,
) -> KimadiaPayload:
    """Return a versioned, synthetic dispense payload; never transmit it."""
    external = KimadiaExternalDispense.from_internal_ids(
        dispense_id=dispense_id,
        prescription_id=prescription_id,
        quantity=quantity,
    )
    extras = dict(allowed_fields or {})
    unknown = set(extras) - {"policy_status", "tenant_token"}
    if unknown:
        raise KimadiaContractError(f"unknown synthetic payload fields: {sorted(unknown)}")
    record = asdict(external)
    record["record_status"] = external.record_status.value
    record["lifecycle_state"] = lifecycle_state
    record.update(extras)
    return KimadiaPayload(payload=record)


def contract_fields() -> tuple[str, ...]:
    """Stable field list for contract review; no endpoint or transport is implied."""
    names = {item.name for item in fields(KimadiaPayload)}
    return tuple(sorted(names))
