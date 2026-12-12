"""Enforced allowlist schemas for adaptive-auth policy mutations (F-APP-003).

``routes.py`` validates every policy-update body with these models before any
ORM assignment, and ``SessionGovernanceService.update_session_policy`` applies
the same validator so the service boundary cannot be bypassed. Unknown,
relationship and server-managed attributes are rejected with a 422.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator

# Attributes that SQLAlchemy exposes but that must never be client-writable.
_RELATIONSHIP_DENYLIST = frozenset(
    {
        "__class__",
        "__dict__",
        "_sa_instance_state",
        "actions_history",
        "creator",
        "id",
        "is_active",
        "owner",
        "policies",
        "sessions",
        "updated_at",
        "uuid",
    }
)

_STRICT = ConfigDict(extra="forbid", strict=True, frozen=True)


class _StrictPatchModel(BaseModel):
    """Base for partial updates: omitted fields are allowed, explicit None is not."""

    model_config = _STRICT

    @model_validator(mode="before")
    @classmethod
    def _reject_explicit_none(cls, values: Any) -> Any:
        if isinstance(values, Mapping):
            for key, value in values.items():
                if value is None:
                    raise ValueError(f"{key} cannot be null")
        return values

    def changes(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)


class RiskPolicyUpdate(_StrictPatchModel):
    """Explicit, bounded fields for ``RiskPolicy`` updates."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    risk_threshold_low: StrictInt | None = Field(default=None, ge=0, le=100)
    risk_threshold_medium: StrictInt | None = Field(default=None, ge=0, le=100)
    risk_threshold_high: StrictInt | None = Field(default=None, ge=0, le=100)
    risk_threshold_critical: StrictInt | None = Field(default=None, ge=0, le=100)
    actions: dict[str, Any] | None = Field(default=None)
    scope: dict[str, Any] | None = Field(default=None)
    enabled: StrictBool | None = None


class SessionPolicyUpdate(_StrictPatchModel):
    """Explicit, bounded fields for ``SessionPolicy`` updates."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    applies_to: str | None = Field(
        default=None,
        min_length=1,
        max_length=50,
        pattern=r"^[a-z][a-z0-9_]*$",
    )
    max_sessions: StrictInt | None = Field(default=None, ge=1, le=100)
    allow_concurrent: StrictBool | None = None
    require_mfa: StrictBool | None = None
    session_timeout_minutes: StrictInt | None = Field(default=None, ge=1, le=10080)
    inactivity_timeout_minutes: StrictInt | None = Field(default=None, ge=1, le=10080)
    notify_previous_device: StrictBool | None = None
    terminate_previous_on_new_login: StrictBool | None = None
    enforce_geo_restriction: StrictBool | None = None
    allowed_geo: dict[str, Any] | None = Field(default=None)
    enforce_ip_restriction: StrictBool | None = None
    allowed_ips: dict[str, Any] | None = Field(default=None)


def _guard(body: Any) -> dict[str, Any]:
    if not isinstance(body, Mapping):
        raise ValueError("policy update body must be a mapping")
    keys = set(body)
    rejected = sorted(
        key
        for key in keys
        if isinstance(key, str) and (key in _RELATIONSHIP_DENYLIST or key.startswith("_"))
    )
    if rejected:
        raise ValueError(f"relationship/internal attributes are not writable: {rejected}")
    return dict(body)


def validate_risk_policy_update(body: Any) -> RiskPolicyUpdate:
    """Reject unknown keys, None, wrong types, out-of-range values."""
    return RiskPolicyUpdate.model_validate(_guard(body))


def validate_session_policy_update(body: Any) -> SessionPolicyUpdate:
    """Reject unknown keys, None, wrong types, out-of-range values."""
    return SessionPolicyUpdate.model_validate(_guard(body))


__all__ = [
    "RiskPolicyUpdate",
    "SessionPolicyUpdate",
    "validate_risk_policy_update",
    "validate_session_policy_update",
]
