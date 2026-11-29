"""Wave 04 Public Health lab result linkage contract (synthetic, versioned).

This module defines a minimal, versioned reference contract for linking
public-health workflow records to laboratory result provenance without
schema migration and without any real identifiers or network access.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

LAB_RESULT_REFERENCE_VERSION = "wave04.labref.v1"


@dataclass(frozen=True)
class LabResultReferenceV1:
    """Synthetic lab-result reference contract v1.

    Fields are sufficient for linkage and provenance only.
    No patient PHI, no national IDs, no external calls.
    """

    lab_result_id: str
    source_event_id: str
    source_system: str
    source_version: str
    observed_at: str
    received_at: str
    result_code: str
    result_status: str
    region: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> LabResultReferenceV1:
        if not isinstance(payload, dict):
            raise ValueError("lab_result_reference must be an object")
        required = {
            "lab_result_id",
            "source_event_id",
            "source_system",
            "source_version",
            "observed_at",
            "received_at",
            "result_code",
            "result_status",
            "region",
        }
        missing = sorted(required - set(payload.keys()))
        if missing:
            raise ValueError(f"missing lab_result_reference fields: {', '.join(missing)}")
        unknown = sorted(set(payload.keys()) - required)
        if unknown:
            raise ValueError(f"unknown lab_result_reference fields: {', '.join(unknown)}")
        values: dict[str, str] = {}
        for key in sorted(required):
            value = payload.get(key)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"lab_result_reference.{key} must be a non-empty string")
            values[key] = value.strip()
        return cls(**values)  # type: ignore[arg-type]


def build_lab_result_reference_v1(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and return a v1 lab-result reference dict with version tag."""
    ref = LabResultReferenceV1.from_dict(payload)
    data = ref.to_dict()
    data["contract_version"] = LAB_RESULT_REFERENCE_VERSION
    return data
