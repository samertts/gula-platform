"""Offline replay probe built on canonical Health Core replay primitives.

SEMANTICS: ``IN_MEMORY_REPLAY``.

This probe delegates every decision to canonical ``app.health_core.integration
.offline`` primitives (enqueue, deterministic ordering, apply decisions). It adds
only tenant-isolation assertions and a compact decision ledger. No device store,
mobile SDK state, broker, database or network is used. There is no last-write-
wins path: stale, divergent or gapped versions return ``CONFLICT``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.health_core.common import DomainEvent, InvalidStateTransitionError
from app.health_core.integration.offline import (
    ApplyDecision,
    ApplyStatus,
    OfflineOutbox,
    ReplayJournal,
    aggregate_key,
    replay,
)

SEMANTICS = "IN_MEMORY_REPLAY"
APPLIED = ApplyStatus.APPLIED
DUPLICATE = ApplyStatus.DUPLICATE
CONFLICT = ApplyStatus.CONFLICT


@dataclass(frozen=True)
class ReplayRecord:
    tenant_id: str
    event_id: str
    status: ApplyStatus
    reason: str
    expected_version: int
    observed_version: int


class OfflineReplayProbe:
    """Tenant-scoped facade over canonical outbox/replay decision primitives."""

    def __init__(self, tenant_id: str) -> None:
        self.tenant_id = tenant_id
        self.outbox = OfflineOutbox()
        self.journal = ReplayJournal()
        self.records: list[ReplayRecord] = []

    def enqueue(self, event: DomainEvent) -> None:
        if event.tenant_id != self.tenant_id:
            raise InvalidStateTransitionError(
                "event belongs to a different tenant",
                details={"event_id": event.event_id, "tenant_id": event.tenant_id},
            )
        self.outbox.enqueue(event)

    def apply(self, event: DomainEvent) -> ApplyDecision:
        self.enqueue(event)
        decision = self.journal.apply(event)
        self._record(decision)
        return decision

    def replay_all(self) -> tuple[ApplyDecision, ...]:
        decisions = replay(self.outbox, self.journal)
        for decision in decisions:
            self._record(decision, dedupe=True)
        return decisions

    def _record(self, decision: ApplyDecision, *, dedupe: bool = False) -> None:
        tenant = decision.aggregate_key.split("/", 1)[0]
        if tenant != self.tenant_id:
            raise AssertionError(f"tenant leak in replay decision: {tenant}")
        if dedupe and any(item.event_id == decision.event_id for item in self.records):
            return
        self.records.append(
            ReplayRecord(
                tenant_id=tenant,
                event_id=decision.event_id,
                status=decision.status,
                reason=decision.reason,
                expected_version=decision.expected_version,
                observed_version=decision.observed_version,
            )
        )

    def statuses(self) -> tuple[ApplyStatus, ...]:
        return tuple(record.status for record in self.records)

    def assert_statuses(self, *expected: ApplyStatus) -> None:
        assert self.statuses() == expected

    def assert_no_conflict(self) -> None:
        assert ApplyStatus.CONFLICT not in self.statuses()

    def assert_tenant_isolation(self) -> None:
        assert self.records
        assert {record.tenant_id for record in self.records} == {self.tenant_id}
        assert {entry.event.tenant_id for entry in self.outbox.entries} == {self.tenant_id}

    def assert_version(self, event: DomainEvent, expected: int) -> None:
        assert self.journal.version_of(aggregate_key(event)) == expected

    def assert_enqueued_once(self, event: DomainEvent) -> None:
        assert (
            len([entry for entry in self.outbox.entries if entry.event.event_id == event.event_id])
            == 1
        )

    def assert_event_id_reuse_rejected(self, event: DomainEvent, changed: DomainEvent) -> None:
        try:
            self.outbox.enqueue(changed)
        except InvalidStateTransitionError:
            assert changed.event_id == event.event_id
            return
        raise AssertionError("event id reuse was silently accepted")

    def decision_payload(self) -> tuple[dict[str, Any], ...]:
        return tuple(
            {
                "tenant_id": record.tenant_id,
                "event_id": record.event_id,
                "status": record.status.value,
                "reason": record.reason,
            }
            for record in self.records
        )


__all__ = [
    "APPLIED",
    "CONFLICT",
    "DUPLICATE",
    "SEMANTICS",
    "ApplyDecision",
    "ApplyStatus",
    "OfflineReplayProbe",
    "ReplayRecord",
]
