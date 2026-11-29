"""Wave 04 test support helpers (synthetic only)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass
class FakeAuthorizationChecker:
    denied_permissions: set[str] | None = None
    denied_actors: set[str] | None = None
    denied_roles: set[str] | None = None

    def __call__(self, actor: Any, permission: str, resource_id: str) -> bool:
        if self.denied_permissions and permission in self.denied_permissions:
            return False
        if self.denied_actors and getattr(actor, "actor_id", None) in self.denied_actors:
            return False
        return not (self.denied_roles and getattr(actor, "role", None) in self.denied_roles)


@dataclass
class Wave04AuditRecord:
    user_id: int | None
    action: str
    resource_type: str
    resource_id: int | None
    details: Any
    lab_id: int | None = None
    user_role: str | None = None
    ip_address: str | None = None
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    id: int | None = None
    chain_hash: str | None = None


class Wave04AuditWriter:
    """Canonical-compatible audit writer adapter for in-memory Wave04 tests.

    Captures each canonical-shaped call as a Wave04AuditRecord in ``records`` and
    best-effort appends it to ``db.objects``. This adapter does NOT prove insertion
    into the canonical SQLAlchemy ``AuditLog`` table or its hash chain; it only proves
    that the workflow invoked the audit writer for the modeled transition.
    """

    def __init__(self, sink: list[Wave04AuditRecord] | None = None) -> None:
        self.records: list[Wave04AuditRecord] = sink if sink is not None else []
        self._next_id = 1

    def __call__(
        self,
        db: Any,
        *,
        action: str,
        resource_type: str,
        resource_id: int | None = None,
        user_id: int | None = None,
        user_role: str | None = None,
        lab_id: int | None = None,
        details: Any = None,
        ip_address: str | None = None,
    ) -> Wave04AuditRecord:
        rec = Wave04AuditRecord(
            id=self._next_id,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            lab_id=lab_id,
            user_role=user_role,
            ip_address=ip_address,
        )
        self._next_id += 1
        self.records.append(rec)
        # Best effort: also append to db.objects if supported.
        if db is not None and hasattr(db, "objects") and isinstance(db.objects, list):
            db.objects.append(rec)
        return rec
