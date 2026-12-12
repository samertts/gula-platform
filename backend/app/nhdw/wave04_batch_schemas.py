"""Enforced per-entity allowlist validation for NHDW offline batches (F-APP-004).

``OfflineService.apply_batch`` validates every change with
``validate_batch_change`` before any ORM assignment. Unknown fields,
server-managed columns and relationship/internal attributes are rejected and
the change is marked failed instead of being applied.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt

# Columns that must be forced from the trusted server context, never accepted
# from an offline device payload.
_SERVER_MANAGED = frozenset(
    {
        "created_at",
        "created_by",
        "id",
        "lab_id",
        "updated_at",
        "updated_by",
        "version",
        "uuid",
    }
)

# Relationship attributes, private ORM state and callables are never writable.
_RELATIONSHIP_DENYLIST = frozenset(
    {
        "__class__",
        "__dict__",
        "_sa_instance_state",
        "lab",
        "metadata",
        "patient",
        "soft_delete",
        "sync_status",
    }
)

ENTITY_ALLOWLISTS: dict[str, frozenset[str]] = {
    "nhdw_admissions": frozenset(
        {
            "admission_date",
            "admission_type",
            "admitting_doctor_id",
            "bed_id",
            "department_id",
            "diagnosis",
            "diagnosis_code",
            "diagnosis_system",
            "discharge_date",
            "discharge_type",
            "encounter_id",
            "expected_discharge_date",
            "hospital_id",
            "insurance_id",
            "insurance_policy",
            "is_emergency",
            "metadata_",
            "notes",
            "patient_id",
            "referring_doctor_id",
            "room_id",
        }
    ),
    "nhdw_discharges": frozenset(
        {
            "admission_id",
            "discharge_date",
            "discharge_destination",
            "discharge_summary",
            "discharged_by",
            "encounter_id",
            "follow_up_date",
            "follow_up_instructions",
            "follow_up_provider_id",
            "medications_at_discharge",
            "mortality_review",
            "metadata_",
            "notes",
            "patient_id",
        }
    ),
    "nhdw_transfers": frozenset(
        {
            "clinical_summary",
            "from_bed_id",
            "from_department_id",
            "from_doctor_id",
            "from_room_id",
            "metadata_",
            "notes",
            "patient_id",
            "reason",
            "status",
            "to_bed_id",
            "to_department_id",
            "to_doctor_id",
            "to_room_id",
            "transfer_date",
            "transfer_type",
            "transferred_by",
        }
    ),
    "nhdw_queue_entries": frozenset(
        {
            "check_in_time",
            "clinic_id",
            "completed_time",
            "department_id",
            "encounter_id",
            "metadata_",
            "notes",
            "patient_id",
            "priority",
            "queue_date",
            "seen_time",
            "status",
            "total_wait_minutes",
            "visit_reason",
        }
    ),
    "nhdw_waiting_list_entries": frozenset(
        {
            "clinical_urgency",
            "department_id",
            "listed_date",
            "metadata_",
            "notes",
            "patient_id",
            "procedure_code",
            "procedure_name",
            "priority",
            "status",
        }
    ),
    "nhdw_clinical_tasks": frozenset(
        {
            "assigned_by",
            "assigned_to",
            "completed_at",
            "completed_by",
            "description",
            "due_date",
            "is_recurring",
            "metadata_",
            "notes",
            "patient_id",
            "priority",
            "recurrence_rule",
            "scheduled_time",
            "status",
            "task_type",
            "encounter_id",
        }
    ),
    "nhdw_ward_rounds": frozenset(
        {
            "assessment",
            "clinical_summary",
            "department_id",
            "encounter_id",
            "follow_up_plan",
            "investigations_ordered",
            "lead_doctor_id",
            "medications_reviewed",
            "metadata_",
            "notes",
            "participants",
            "plan",
            "patient_id",
            "round_date",
        }
    ),
    "nhdw_care_plans": frozenset(
        {
            "approved_by",
            "care_team",
            "diagnosis",
            "encounter_id",
            "goals",
            "interventions",
            "metadata_",
            "next_review_date",
            "notes",
            "patient_id",
            "review_date",
            "start_date",
            "status",
        }
    ),
    "nhdw_hospital_alerts": frozenset(
        {
            "acknowledged_by",
            "alert_type",
            "description",
            "is_resolved",
            "metadata_",
            "patient_id",
            "resolved_at",
            "resolved_by",
            "severity",
            "source_department_id",
            "title",
            "title_ar",
            "triggered_by",
        }
    ),
    "nhdw_hospital_messages": frozenset(
        {
            "body",
            "department_id",
            "has_attachments",
            "is_read",
            "metadata_",
            "parent_message_id",
            "priority",
            "read_at",
            "recipient_id",
            "sender_id",
            "subject",
        }
    ),
    "nhdw_telemedicine_sessions": frozenset(
        {
            "ended_at",
            "meeting_url",
            "metadata_",
            "notes",
            "patient_id",
            "platform",
            "provider_id",
            "recording_url",
            "scheduled_at",
            "session_type",
            "started_at",
            "status",
        }
    ),
    "nhdw_resource_schedules": frozenset(
        {
            "booked_by",
            "booked_for_patient_id",
            "end_time",
            "metadata_",
            "notes",
            "resource_id",
            "resource_type",
            "scheduled_date",
            "start_time",
            "status",
        }
    ),
    "nhdw_shift_reports": frozenset(
        {
            "admissions_count",
            "critical_events",
            "department_id",
            "discharges_count",
            "end_time",
            "issues",
            "metadata_",
            "notes",
            "patient_count",
            "report_author",
            "shift_date",
            "shift_type",
            "staffing",
            "start_time",
            "transfers_count",
        }
    ),
}


class BatchChangeEnvelope(BaseModel):
    """Shape-only validation; per-entity data keys are checked separately."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    id: StrictInt = 0
    entity_type: str = Field(min_length=1)
    entity_id: str = Field(min_length=1, max_length=26)
    action: Literal["upsert", "delete"]
    data: dict[str, Any] | None = None
    timestamp: str | None = None
    device_id: str = Field(min_length=1)
    sync_status: str | None = None


@dataclass(frozen=True)
class ValidatedBatchChange:
    entity_type: str
    entity_id: str
    action: Literal["upsert", "delete"]
    client_fields: dict[str, Any]
    server_fields: dict[str, Any]


def _guard_keys(values: Mapping[str, Any], *, allowed: frozenset[str] | None = None) -> None:
    for key in values:
        if not isinstance(key, str):
            raise ValueError("payload keys must be strings")
        if key.startswith("_") or key in _RELATIONSHIP_DENYLIST:
            raise ValueError(f"relationship/internal attribute is not writable: {key}")
        if key in _SERVER_MANAGED:
            raise ValueError(f"server-managed attribute is not client-writable: {key}")
        if allowed is not None and key not in allowed:
            raise ValueError(f"unknown field for entity: {key}")


def validate_batch_change(
    payload: Any,
    *,
    lab_id: int,
    user_id: int,
    now: datetime,
) -> ValidatedBatchChange:
    """Validate one offline change and derive trusted server-managed values."""
    if not isinstance(payload, Mapping):
        raise ValueError("offline change must be a mapping")
    change = BatchChangeEnvelope.model_validate(dict(payload))
    allowed = ENTITY_ALLOWLISTS.get(change.entity_type)
    if allowed is None:
        raise ValueError(f"unsupported entity_type: {change.entity_type}")

    client_fields: dict[str, Any] = {}
    if change.action == "upsert":
        if change.data is None:
            raise ValueError("upsert requires a data mapping")
        _guard_keys(change.data, allowed=allowed)
        client_fields = dict(change.data)
    elif change.data is not None:
        _guard_keys(change.data, allowed=allowed)

    server_fields = {
        "lab_id": lab_id,
        "created_by": user_id,
        "updated_by": user_id,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    return ValidatedBatchChange(
        entity_type=change.entity_type,
        entity_id=change.entity_id,
        action=change.action,
        client_fields=client_fields,
        server_fields=server_fields,
    )


__all__ = [
    "ENTITY_ALLOWLISTS",
    "BatchChangeEnvelope",
    "ValidatedBatchChange",
    "validate_batch_change",
]
