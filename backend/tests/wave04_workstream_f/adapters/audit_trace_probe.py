"""Test-local audit trace probe with explicit provenance.

SEMANTICS: ``TEST_LOCAL_CHAIN``.

The probe records calls made by canonical modules to their audit seam (for
example ``app.ehr.clinical_read_gate.log_action`` and LIMS ``log_action``) and
computes a local SHA-256 chain over those calls. It also correlates canonical
``AuthorizationDecision.audit_reference`` values with identity audit entries.
No database-backed audit table, anchor file or external log is written, so this
is NOT a DB-backed audit proof.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

SEMANTICS = "TEST_LOCAL_CHAIN"
GENESIS = "0" * 64


@dataclass(frozen=True)
class CapturedAuditCall:
    sequence: int
    action: str
    resource_type: str
    resource_id: str | None
    details: str | None
    previous_hash: str
    entry_hash: str
    provenance: str = SEMANTICS


class AuditTraceProbe:
    """Append-only in-memory chain over canonical audit seam calls."""

    def __init__(self) -> None:
        self.calls: list[CapturedAuditCall] = []
        self._previous = GENESIS
        self.identity_references: set[str] = set()

    @staticmethod
    def _digest(previous: str, values: dict[str, Any]) -> str:
        material = f"{previous}:{json.dumps(values, sort_keys=True, default=str)}"
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    def record(
        self,
        *,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        details: str | None = None,
        **_: Any,
    ) -> CapturedAuditCall:
        values = {
            "sequence": len(self.calls) + 1,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "details": details,
        }
        entry_hash = self._digest(self._previous, values)
        call = CapturedAuditCall(previous_hash=self._previous, entry_hash=entry_hash, **values)
        self.calls.append(call)
        self._previous = entry_hash
        return call

    def actions(self) -> tuple[str, ...]:
        return tuple(call.action for call in self.calls)

    def verify(self) -> bool:
        previous = GENESIS
        for expected_sequence, call in enumerate(self.calls, start=1):
            values = {
                "sequence": call.sequence,
                "action": call.action,
                "resource_type": call.resource_type,
                "resource_id": call.resource_id,
                "details": call.details,
            }
            if call.sequence != expected_sequence or call.previous_hash != previous:
                return False
            if call.entry_hash != self._digest(previous, values):
                return False
            previous = call.entry_hash
        return True

    def assert_actions_contain(self, *actions: str) -> None:
        missing = sorted(set(actions) - set(self.actions()))
        assert not missing, f"missing audit actions: {missing}"

    def assert_correlation(self, correlation: str) -> None:
        """Assert that a synthetic correlation token appears in an audit detail."""
        assert any(
            correlation in (call.details or "") or correlation in str(call.resource_id)
            for call in self.calls
        ), f"no audit call correlated with {correlation}"

    def note_identity_reference(self, reference: str | None) -> None:
        if reference:
            self.identity_references.add(reference)

    def assert_identity_reference(self, entries: Iterable[Any]) -> None:
        ids = {getattr(entry, "id", None) for entry in entries}
        assert self.identity_references
        assert self.identity_references <= ids

    @property
    def prior_hash(self) -> str:
        return self._previous
