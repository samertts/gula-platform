"""Capture real domain emissions and drive the canonical kernel event bus.

Two canonical surfaces coexist in the repository. This adapter selects them
explicitly and labels both as in-memory:

* ``shared.events.events`` is the singleton that national domain services
  (for example ``CitizenService``) actually emit into. The probe only subscribes;
  it never emits on behalf of a domain operation.
* ``app.kernel.event_bus`` is the canonical kernel bus used for delivery, store
  and inbox idempotency assertions. Kernel envelopes are explicit test-local
  bridges from a *captured real emission*; their payload is copied from that
  emission and the bridge source is recorded.

No broker, queue, network or durable log is involved.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from app.kernel.event_bus.bus import EventBus
from app.kernel.event_bus.events import Event
from app.kernel.event_bus.inbox import InboxMessage, InboxPattern
from app.kernel.event_bus.recovery import RecoveryEngine

from shared.events import events as shared_events

SEMANTICS = "IN_MEMORY_BRIDGE_FROM_REAL_DOMAIN_EMISSION"
CITIZEN_CREATED = "national.citizen.created"
HEALTH_NUMBER_ASSIGNED = "national.health_number.assigned"
CITIZEN_UPDATED = "national.citizen.updated"


@dataclass(frozen=True)
class CapturedEmission:
    """One payload observed from a canonical domain emission."""

    name: str
    payload: dict[str, Any]
    sequence: int
    source: str = "shared.events.capture"


class SharedEventCapture:
    """Read-only subscriber to the canonical shared event singleton."""

    def __init__(self, event_names: Iterable[str] = ()) -> None:
        self._names = tuple(event_names) or (
            CITIZEN_CREATED,
            HEALTH_NUMBER_ASSIGNED,
            CITIZEN_UPDATED,
        )
        self.captured: list[CapturedEmission] = []
        self._handlers: dict[str, Callable[[dict[str, Any]], None]] = {}
        for name in self._names:
            handler = self._make_handler(name)
            self._handlers[name] = handler
            shared_events.subscribe(name, handler)

    def _make_handler(self, name: str) -> Callable[[dict[str, Any]], None]:
        def handler(payload: dict[str, Any]) -> None:
            self.captured.append(
                CapturedEmission(
                    name=name,
                    payload=dict(payload or {}),
                    sequence=len(self.captured) + 1,
                )
            )

        return handler

    def close(self) -> None:
        """Remove only the handlers installed by this probe."""
        for name, handler in self._handlers.items():
            handlers = shared_events._handlers.get(name, [])
            if handler in handlers:
                handlers.remove(handler)
        self._handlers.clear()

    def names(self) -> tuple[str, ...]:
        return tuple(item.name for item in self.captured)

    def by_name(self, name: str) -> tuple[CapturedEmission, ...]:
        return tuple(item for item in self.captured if item.name == name)


class KernelBusProbe:
    """Canonical kernel bus plus explicit delivery/idempotency assertions."""

    def __init__(self, event_names: Iterable[str] = ()) -> None:
        self.bus = EventBus(None)  # type: ignore[arg-type]
        self.received: list[Event] = []
        self.inbox = InboxPattern()
        self.recovery = self.bus.recovery
        self._effects: list[str] = []
        self._names = tuple(event_names) or (
            CITIZEN_CREATED,
            HEALTH_NUMBER_ASSIGNED,
            CITIZEN_UPDATED,
        )
        for name in self._names:
            self.bus.subscribe(name, self.received.append)

    def bridge(self, emission: CapturedEmission, *, tenant_id: str) -> Event:
        """Build one labelled kernel envelope from a real captured emission."""
        if emission.name not in self._names:
            raise ValueError(f"event name is not subscribed by this probe: {emission.name}")
        payload = dict(emission.payload)
        payload.setdefault("tenant_id", tenant_id)
        scope = str(payload["tenant_id"])
        material = json.dumps(
            {"name": emission.name, "payload": payload, "sequence": emission.sequence},
            sort_keys=True,
            default=str,
        )
        digest = hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]
        event = Event(
            name=emission.name,
            data=payload,
            version=1,
            id=f"SYN-W04F-KERNEL-{digest}",
            timestamp=float(emission.sequence),
            source="tests.wave04_workstream_f.domain_bridge",
            correlation_id=str(payload.get("correlation_id", payload.get("citizen_id", ""))),
            tenant_id=scope,
        )
        self.bus.publish(event)
        return event

    def deliver_once(self, event: Event, handler: Callable[[Event], None]) -> bool:
        """Canonical inbox idempotency gate around one in-memory delivery."""
        if self.inbox.has_been_processed(event.id):
            return False
        self.inbox.receive(
            InboxMessage(
                id=event.id,
                event_name=event.name,
                payload=dict(event.data),
                source=event.source,
                created_at=event.timestamp,
            )
        )
        handler(event)
        self._effects.append(event.id)
        self.inbox.mark_processed(event.id)
        return True

    def replay_effects(self) -> tuple[str, ...]:
        return tuple(self._effects)

    def assert_delivered(self, *, name: str, tenant_id: str, count: int = 1) -> Event:
        matches = [
            event for event in self.received if event.name == name and event.tenant_id == tenant_id
        ]
        assert len(matches) == count, f"expected {count} deliveries of {name}, got {len(matches)}"
        assert self.bus.store.get(matches[0].id) == matches[0]
        return matches[0]

    def assert_no_events(self) -> None:
        assert self.received == []
        assert self.bus.store.count() == 0

    def assert_tenant_scoped(self, tenant_id: str) -> None:
        assert self.received
        assert {event.tenant_id for event in self.received} == {tenant_id}, (
            f"tenant scope differs from {tenant_id}"
        )
        assert {event.data["tenant_id"] for event in self.received} == {tenant_id}, (
            f"payload tenant scope differs from {tenant_id}"
        )

    def assert_duplicate_suppressed(self, event: Event, handler: Callable[[Event], None]) -> None:
        first = self.deliver_once(event, handler)
        second = self.deliver_once(event, handler)
        assert first is True
        assert second is False
        assert self.replay_effects().count(event.id) == 1
        assert self.inbox.has_been_processed(event.id) is True

    def build_recovery_job(self, events: Iterable[Event]) -> Any:
        """Register an in-memory recovery handler that applies each event once."""

        def handler(event: Event, _job: Any) -> None:
            self.deliver_once(
                event, lambda delivered: self._effects.append(f"replay:{delivered.id}")
            )

        self.recovery.register_handler(CITIZEN_CREATED, handler)
        self.recovery.register_handler(HEALTH_NUMBER_ASSIGNED, handler)
        return self.recovery.create_job(
            source="tests.wave04_workstream_f.capture",
            target="in_memory_kernel_bus",
            events=list(events),
        )
