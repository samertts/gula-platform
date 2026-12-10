from __future__ import annotations

from datetime import UTC, datetime

import pytest
from app.nhdw.wave04_batch_schemas import (
    ENTITY_ALLOWLISTS,
    validate_batch_change,
)
from pydantic import ValidationError

LAB_ID = 42
USER_ID = 7
NOW = datetime(2026, 11, 29, 23, 59, 59, tzinfo=UTC)


def _change(**overrides):
    payload = {
        "id": 1,
        "entity_type": "nhdw_admissions",
        "entity_id": "SYNTHETIC01",
        "action": "upsert",
        "data": {"patient_id": "SYN-PATIENT", "admission_type": "emergency"},
        "timestamp": NOW.isoformat(),
        "device_id": "SYN-DEVICE",
    }
    payload.update(overrides)
    return payload


def test_valid_upsert_uses_trusted_server_fields():
    validated = validate_batch_change(
        _change(),
        lab_id=LAB_ID,
        user_id=USER_ID,
        now=NOW,
    )
    assert validated.action == "upsert"
    assert validated.client_fields == {
        "patient_id": "SYN-PATIENT",
        "admission_type": "emergency",
    }
    assert validated.server_fields["lab_id"] == LAB_ID
    assert validated.server_fields["created_by"] == USER_ID
    assert validated.server_fields["updated_by"] == USER_ID
    assert validated.server_fields["created_at"] == NOW.isoformat()
    assert validated.server_fields["updated_at"] == NOW.isoformat()


@pytest.mark.parametrize("entity_type", sorted(ENTITY_ALLOWLISTS))
def test_every_supported_entity_has_an_explicit_allowlist(entity_type):
    # Each entity declares a different column set; use its first allowlisted
    # field as the positive case so the test proves the per-entity allowlist
    # is actually enforced rather than relying on an admission-shaped payload.
    allowed_field = sorted(ENTITY_ALLOWLISTS[entity_type])[0]
    payload = _change(entity_type=entity_type, data={allowed_field: "SYNTHETIC"})
    validated = validate_batch_change(
        payload,
        lab_id=LAB_ID,
        user_id=USER_ID,
        now=NOW,
    )
    assert validated.entity_type == entity_type
    assert validated.client_fields == {allowed_field: "SYNTHETIC"}


@pytest.mark.parametrize(
    "client_field",
    ["lab_id", "created_by", "updated_by", "created_at", "updated_at", "id", "version", "uuid"],
)
def test_server_managed_fields_are_rejected(client_field):
    payload = _change(data={**_change()["data"], client_field: "attacker"})
    with pytest.raises(ValueError, match="server-managed"):
        validate_batch_change(payload, lab_id=LAB_ID, user_id=USER_ID, now=NOW)


@pytest.mark.parametrize(
    "client_field",
    ["_sa_instance_state", "__dict__", "metadata", "lab", "patient", "soft_delete"],
)
def test_relationship_and_internal_attributes_are_rejected(client_field):
    payload = _change(data={**_change()["data"], client_field: "attacker"})
    with pytest.raises(ValueError, match="not writable"):
        validate_batch_change(payload, lab_id=LAB_ID, user_id=USER_ID, now=NOW)


def test_unknown_field_and_cross_entity_field_are_rejected():
    for data in ({"not_a_column": "x"}, {"transfer_date": "2026-01-01"}):
        payload = _change(data=data)
        with pytest.raises(ValueError, match="unknown field"):
            validate_batch_change(payload, lab_id=LAB_ID, user_id=USER_ID, now=NOW)


def test_unknown_entity_type_and_action_are_rejected():
    with pytest.raises(ValueError, match="unsupported entity_type"):
        validate_batch_change(
            _change(entity_type="nhdw_not_a_table"),
            lab_id=LAB_ID,
            user_id=USER_ID,
            now=NOW,
        )
    with pytest.raises(ValidationError):
        validate_batch_change(
            _change(action="drop"),
            lab_id=LAB_ID,
            user_id=USER_ID,
            now=NOW,
        )


def test_delete_change_has_no_client_fields():
    validated = validate_batch_change(
        _change(action="delete", data=None),
        lab_id=LAB_ID,
        user_id=USER_ID,
        now=NOW,
    )
    assert validated.client_fields == {}
    assert validated.server_fields["lab_id"] == LAB_ID


def test_upsert_requires_data_mapping():
    with pytest.raises(ValueError, match="data mapping"):
        validate_batch_change(
            _change(data=None),
            lab_id=LAB_ID,
            user_id=USER_ID,
            now=NOW,
        )


def test_tenant_lab_context_cannot_be_overridden_by_client():
    first = validate_batch_change(
        _change(),
        lab_id=1,
        user_id=7,
        now=NOW,
    )
    second = validate_batch_change(
        _change(),
        lab_id=2,
        user_id=9,
        now=NOW,
    )
    assert first.server_fields["lab_id"] == 1
    assert second.server_fields["lab_id"] == 2
    assert first.client_fields == second.client_fields
