from __future__ import annotations

import pytest
from app.identity.adaptive_auth.wave04_policy_schemas import (
    validate_risk_policy_update,
    validate_session_policy_update,
)
from pydantic import ValidationError


def test_risk_policy_accepts_known_fields_only():
    parsed = validate_risk_policy_update(
        {
            "name": "policy-a",
            "risk_threshold_high": 80,
            "enabled": True,
        }
    )
    assert parsed.changes() == {
        "name": "policy-a",
        "risk_threshold_high": 80,
        "enabled": True,
    }


def test_risk_policy_rejects_unknown_key():
    with pytest.raises(ValueError, match="not writable"):
        validate_risk_policy_update({"name": "policy-a", "is_active": False})


def test_risk_policy_rejects_none_wrong_type_and_out_of_range():
    bad_bodies = [
        {"name": None},
        {"name": 42},
        {"enabled": "true"},
        {"risk_threshold_high": 101},
        {"risk_threshold_low": -1},
        {"actions": None},
        {"scope": []},
    ]
    for body in bad_bodies:
        with pytest.raises(ValidationError):
            validate_risk_policy_update(body)


@pytest.mark.parametrize(
    "attribute",
    ["sessions", "creator", "__dict__", "_sa_instance_state", "uuid", "id", "is_active"],
)
def test_risk_policy_rejects_relationship_and_internal_attributes(attribute):
    with pytest.raises(ValueError, match=r"not writable|Extra inputs"):
        validate_risk_policy_update({attribute: "injected"})


def test_session_policy_accepts_known_fields_only():
    parsed = validate_session_policy_update(
        {
            "max_sessions": 3,
            "require_mfa": True,
            "allowed_ips": {"ranges": ["10.0.0.0/8"]},
        }
    )
    assert parsed.changes() == {
        "max_sessions": 3,
        "require_mfa": True,
        "allowed_ips": {"ranges": ["10.0.0.0/8"]},
    }


def test_session_policy_rejects_unknown_key_and_relationship_attribute():
    for key in ("is_active", "sessions", "__class__", "_sa_instance_state"):
        with pytest.raises(ValueError, match=r"not writable|Extra inputs"):
            validate_session_policy_update({key: "injected"})


def test_session_policy_rejects_none_wrong_type_and_out_of_range():
    bad_bodies = [
        {"applies_to": None},
        {"applies_to": "Bad Scope"},
        {"max_sessions": 0},
        {"max_sessions": 101},
        {"max_sessions": "3"},
        {"session_timeout_minutes": 0},
        {"inactivity_timeout_minutes": 10081},
        {"require_mfa": 1},
        {"allowed_geo": None},
    ]
    for body in bad_bodies:
        with pytest.raises(ValidationError):
            validate_session_policy_update(body)


def test_non_mapping_body_is_rejected():
    for body in (None, ["name"], "name"):
        with pytest.raises(ValueError, match="mapping"):
            validate_risk_policy_update(body)
        with pytest.raises(ValueError, match="mapping"):
            validate_session_policy_update(body)


def test_tenant_scoped_payloads_cannot_cross_contaminate():
    tenant_a = validate_session_policy_update({"allowed_ips": {"tenant": "A"}}).changes()
    tenant_b = validate_session_policy_update({"allowed_ips": {"tenant": "B"}}).changes()
    assert tenant_a["allowed_ips"]["tenant"] == "A"
    assert tenant_b["allowed_ips"]["tenant"] == "B"
    assert tenant_a != tenant_b
