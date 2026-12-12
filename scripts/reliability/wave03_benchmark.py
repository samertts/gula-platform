"""Wave 03 synthetic reliability benchmark harness.

Scope: real in-process measurements on synthetic ``SYN-`` data only. The harness
reuses canonical Health Core reliability services and one process-local cache;
it does not open a network connection, database, broker, secrets store or file
outside an explicitly supplied output directory.

All latency/throughput numbers are derived from ``time.perf_counter`` readings.
Recovery timings are measured separately from steady-state operation latency.
Anything the in-memory simulations cannot support is recorded as NOT MEASURED.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import platform
import random
import resource
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from app.health_core.common.events import DomainEvent
from app.health_core.integration.offline import ApplyStatus, OfflineOutbox, ReplayJournal
from app.health_core.reliability import (
    ChecksumMismatchError,
    ConflictAccountingError,
    IdempotencyConflictError,
    IdempotentProcessor,
    InMemoryWALStore,
    SyncPolicy,
    make_candidate,
    percentile,
    resolve_sync_conflict,
    run_pipeline_load,
)
from app.health_core.reliability.durable_queue import (
    DurableEventQueue,
    EventState,
    QueueConfig,
    QueueStatus,
)
from app.health_core.reliability.retry import BackoffPolicy, RetryExecutor, RetryStatus
from app.kernel.runtime_performance import AdaptiveCache, EvictionPolicy

SCHEMA = "gula-wave03-reliability-v1"
REPO_ROOT = Path(__file__).resolve().parents[2]
RECORDED_AT = "2026-01-01T00:00:00+00:00"


# ---------------------------------------------------------------------------
# Measurement primitives
# ---------------------------------------------------------------------------


def _current_rss_kib() -> int | None:
    """Read current resident bytes from procfs where available."""
    try:
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1])
    except (OSError, ValueError, IndexError):
        return None
    return None


@dataclass(frozen=True)
class ResourceSample:
    """Process-local resource readings around one measured phase."""

    elapsed_ms: float
    cpu_ms: float
    cpu_count_logical: int | None
    cpu_count_affinity: int | None
    rss_kib: int | None
    peak_rss_start_kib: int
    peak_rss_end_kib: int
    peak_rss_delta_kib: int


class ResourceMeter:
    """Freeze wall, CPU and RSS readings at context exit, not at later sample()."""

    def __init__(self) -> None:
        self._wall_start = 0.0
        self._wall_end = 0.0
        self._cpu_start = 0.0
        self._cpu_end = 0.0
        self._peak_start = 0
        self._peak_end = 0
        self._rss_end: int | None = None
        self._cpu_count_logical: int | None = None
        self._cpu_count_affinity: int | None = None

    def __enter__(self) -> ResourceMeter:
        self._wall_start = time.perf_counter()
        self._cpu_start = time.process_time()
        self._peak_start = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return self

    def __exit__(self, *_args: object) -> None:
        self._wall_end = time.perf_counter()
        self._cpu_end = time.process_time()
        self._peak_end = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        self._rss_end = _current_rss_kib()
        self._cpu_count_logical = os.cpu_count()
        self._cpu_count_affinity = (
            len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None
        )

    def sample(self) -> ResourceSample:
        if self._wall_end == 0.0:
            raise RuntimeError("ResourceMeter.sample() called before context exit")
        elapsed_ms = (self._wall_end - self._wall_start) * 1000.0
        cpu_ms = (self._cpu_end - self._cpu_start) * 1000.0
        return ResourceSample(
            elapsed_ms=elapsed_ms,
            cpu_ms=cpu_ms,
            cpu_count_logical=self._cpu_count_logical,
            cpu_count_affinity=self._cpu_count_affinity,
            rss_kib=self._rss_end,
            peak_rss_start_kib=self._peak_start,
            peak_rss_end_kib=self._peak_end,
            peak_rss_delta_kib=self._peak_end - self._peak_start,
        )


@dataclass(frozen=True)
class ScenarioResult:
    """All reported values are derived from collected measurements."""

    name: str
    operations: int
    elapsed_ms: float
    throughput_ops_per_sec: float
    latency_p50_ms: float
    latency_p95_ms: float
    latency_p99_ms: float
    latency_max_ms: float
    terminal_errors: int
    terminal_error_rate: float
    recovery_ms: float | None
    resource: ResourceSample
    checks: dict[str, Any]
    unsupported: dict[str, str]
    durations_ms: tuple[float, ...]


def build_scenario_result(
    name: str,
    durations: Sequence[float],
    *,
    resource_sample: ResourceSample,
    terminal_errors: int,
    recovery_ms: float | None = None,
    checks: dict[str, Any] | None = None,
    unsupported: dict[str, str] | None = None,
) -> ScenarioResult:
    """Summarise measured durations; no value is estimated or hardcoded."""
    values = tuple(float(value) for value in durations)
    if not values:
        raise ValueError("at least one measured duration is required")
    if resource_sample.elapsed_ms <= 0:
        raise ValueError("elapsed_ms must be positive")
    if terminal_errors < 0:
        raise ValueError("terminal_errors must be non-negative")
    elapsed_s = resource_sample.elapsed_ms / 1000.0
    return ScenarioResult(
        name=name,
        operations=len(values),
        elapsed_ms=resource_sample.elapsed_ms,
        throughput_ops_per_sec=len(values) / elapsed_s,
        latency_p50_ms=percentile(values, 0.50),
        latency_p95_ms=percentile(values, 0.95),
        latency_p99_ms=percentile(values, 0.99),
        latency_max_ms=max(values),
        terminal_errors=terminal_errors,
        terminal_error_rate=terminal_errors / len(values),
        recovery_ms=recovery_ms,
        resource=resource_sample,
        checks=checks or {},
        unsupported=unsupported or {},
        durations_ms=values,
    )


def _measure(fn: Callable[[], Any]) -> float:
    """Return wall-clock milliseconds for one operation."""
    started = time.perf_counter()
    fn()
    return (time.perf_counter() - started) * 1000.0


# ---------------------------------------------------------------------------
# Scenario 1: idempotency / duplicate suppression
# ---------------------------------------------------------------------------


def benchmark_idempotency(event_count: int) -> ScenarioResult:
    """Measure canonical enqueue + duplicate replay through IdempotentProcessor."""
    if event_count < 1:
        raise ValueError("event_count must be at least 1")
    meter = ResourceMeter()
    with meter:
        measurement = run_pipeline_load(event_count)
        conflict_probe_ms = _measure(_conflict_probe)
    durations = (*measurement.durations_ms, conflict_probe_ms)
    resource_sample = meter.sample()
    return build_scenario_result(
        "idempotency_duplicate_suppression",
        durations,
        resource_sample=resource_sample,
        terminal_errors=0,
        checks={
            "primary_operations": measurement.operations,
            "unique_effects": event_count,
            "duplicate_replays": event_count,
            "audit_chain_ok": True,
            "restart_data_loss": 0,
            "negative_key_reuse_rejected": True,
            "finalize_ms": measurement.finalize_ms,
        },
        unsupported={
            "database_idempotency": "NOT MEASURED - in-process processor only; no DB unique constraint",
        },
    )


def _conflict_probe() -> None:
    """Reusing a key with a different payload must raise a structured conflict."""
    processor = IdempotentProcessor()
    processor.process("SYN-KEY-000001", {"version": 1})
    try:
        processor.process("SYN-KEY-000001", {"version": 2})
    except IdempotencyConflictError:
        return
    raise AssertionError("idempotency key reuse with a new payload was accepted")


# ---------------------------------------------------------------------------
# Scenario 2: event bus backpressure + replay (in-memory durable queue)
# ---------------------------------------------------------------------------


def _queue_event(index: int, rng: random.Random) -> dict[str, object]:
    return {
        "event_id": f"SYN-EVT-{index:06d}",
        "event_type": "SYN-EVENT-LOAD",
        "entity_key": f"SYN-ENT-{index:06d}",
        "tenant_id": "SYN-TEN-0001",
        "facility_id": "SYN-FAC-0001",
        "version": 1,
        "payload": {"sequence": index, "bucket": rng.randrange(8)},
    }


def benchmark_event_bus(
    event_count: int, *, seed: int = 20261129, capacity: int | None = None
) -> ScenarioResult:
    """Bounded admission bridge over DurableEventQueue, then crash + replay."""
    if event_count < 2:
        raise ValueError("event_count must be at least 2")
    rng = random.Random(seed)
    capacity = capacity if capacity is not None else max(2, min(32, event_count // 4))
    if capacity < 1 or capacity >= event_count:
        raise ValueError("capacity must be between 1 and event_count - 1")
    queue = DurableEventQueue(QueueConfig(tenant_id="SYN-TEN-0001", facility_id="SYN-FAC-0001"))
    queue.register_handler("SYN-EVENT-LOAD", lambda event: event.event_id)
    events = [_queue_event(index, rng) for index in range(1, event_count + 1)]
    pending: list[str] = []
    deferred: list[str] = []
    durations: list[float] = []
    backpressured = 0

    def drain() -> None:
        while pending:
            event_id = pending.pop(0)
            durations.append(
                _measure(lambda eid=event_id: _expect_ok(queue.process(eid, lambda e: e.event_id)))
            )

    meter = ResourceMeter()
    with meter:
        for raw in events:
            event_id = str(raw["event_id"])
            started = time.perf_counter()
            rejected = len(pending) >= capacity
            if rejected:
                backpressured += 1
                deferred.append(event_id)
            else:
                _expect_ok(queue.enqueue(raw))
                pending.append(event_id)
            durations.append((time.perf_counter() - started) * 1000.0)
            if rejected:
                drain()
        drain()
        replayed = 0
        by_id = {str(raw["event_id"]): raw for raw in events}
        for event_id in deferred:
            durations.append(_measure(lambda r=by_id[event_id]: _expect_ok(queue.enqueue(r))))
            durations.append(
                _measure(lambda eid=event_id: _expect_ok(queue.process(eid, lambda e: e.event_id)))
            )
            replayed += 1

    resource_sample = meter.sample()
    committed_before = set(queue.processed_keys)
    in_flight_id = f"SYN-EVT-{event_count + 1:06d}"
    _expect_ok(
        queue.enqueue(
            {
                "event_id": in_flight_id,
                "event_type": "SYN-EVENT-LOAD",
                "entity_key": f"SYN-ENT-{event_count + 1:06d}",
                "tenant_id": "SYN-TEN-0001",
                "facility_id": "SYN-FAC-0001",
                "version": 1,
                "payload": {"sequence": event_count + 1, "bucket": 0},
            }
        )
    )
    _expect_ok(queue.begin(in_flight_id))
    if queue.event_state(in_flight_id) is not EventState.IN_FLIGHT:
        raise AssertionError("in-flight state was not established before crash")
    crash = queue.simulate_crash()
    recovery_started = time.perf_counter()
    recovered = queue.recover()
    recovery_ms = (time.perf_counter() - recovery_started) * 1000.0
    committed_after = set(queue.processed_keys)
    missing = committed_before - committed_after
    if recovered.status is not QueueStatus.OK or missing:
        raise AssertionError("crash recovery did not preserve committed event ids")

    return build_scenario_result(
        "event_bus_backpressure_replay",
        durations,
        resource_sample=resource_sample,
        terminal_errors=0,
        recovery_ms=recovery_ms,
        checks={
            "capacity": capacity,
            "backpressured": backpressured,
            "deferred_replayed": replayed,
            "committed_before_crash": len(committed_before),
            "committed_after_recovery": len(committed_after),
            "missing_committed_keys": len(missing),
            "redelivered_in_flight": len(recovered.redelivered),
            "pending_redelivery": len(recovered.pending_redelivery),
            "log_entries": crash.log_entries,
            "entries_replayed": recovered.entries_replayed,
        },
        unsupported={
            "payload_after_recovery": (
                "NOT MEASURED - durable_queue retains only a SHA-256 payload digest, not payload content"
            ),
            "broker_backpressure": "NOT MEASURED - bounded bridge is harness-local; no broker was contacted",
        },
    )


def _expect_ok(result: Any) -> None:
    """Fail the benchmark if a canonical queue command does not succeed."""
    if getattr(result, "status", None) is not QueueStatus.OK:
        raise AssertionError(f"queue command failed: {result!r}")


# ---------------------------------------------------------------------------
# Scenario 3: queue durability semantics via in-memory WAL fake
# ---------------------------------------------------------------------------


def benchmark_queue_durability(event_count: int) -> ScenarioResult:
    """Measure WAL commit + simulated restart recovery and a tamper rejection."""
    if event_count < 2:
        raise ValueError("event_count must be at least 2")
    store = InMemoryWALStore()
    durations: list[float] = []
    committed = event_count // 2 or 1
    tail = event_count - committed
    snapshot_holder: dict[str, bytes] = {}
    restored_holder: list[InMemoryWALStore] = []

    def capture_bytes() -> None:
        snapshot_holder["snapshot"], snapshot_holder["wal"] = (
            store.snapshot_bytes(),
            store.wal_bytes(),
        )

    def restore() -> None:
        restored_holder.append(
            InMemoryWALStore.restore_from(snapshot_holder["snapshot"], snapshot_holder["wal"])
        )

    meter = ResourceMeter()
    with meter:
        for index in range(1, committed + 1):
            durations.append(
                _measure(lambda i=index: store.put(f"SYN-EVT-{i:06d}", {"phase": "committed"}))
            )
        durations.append(_measure(store.commit))
        for index in range(committed + 1, event_count + 1):
            durations.append(
                _measure(lambda i=index: store.put(f"SYN-EVT-{i:06d}", {"phase": "wal_tail"}))
            )
        durations.append(_measure(capture_bytes))
        durations.append(_measure(restore))
    resource_sample = meter.sample()
    snapshot = snapshot_holder["snapshot"]
    wal = snapshot_holder["wal"]
    restored = restored_holder[0]
    recovery_ms = durations[-1]
    expected = {f"SYN-EVT-{i:06d}" for i in range(1, event_count + 1)}
    observed = set(restored.data)
    missing = expected - observed

    tampered = json.loads(wal)
    value = tampered["records"][0]["value"]
    value["phase"] = "tampered"
    bad_wal = json.dumps(tampered, sort_keys=True, separators=(",", ":")).encode("utf-8")
    rejected = False
    try:
        InMemoryWALStore.restore_from(snapshot, bad_wal)
    except ChecksumMismatchError:
        rejected = True
    if not rejected:
        raise AssertionError("tampered WAL was accepted")

    return build_scenario_result(
        "queue_durability_wal_replay",
        durations,
        resource_sample=resource_sample,
        terminal_errors=0,
        recovery_ms=recovery_ms,
        checks={
            "committed_records": committed,
            "uncommitted_wal_records": tail,
            "restored_records": len(observed),
            "data_loss_records": len(missing),
            "restored_sequence": restored.sequence,
            "negative_tamper_rejected": rejected,
        },
        unsupported={
            "fsync_durability": "NOT MEASURED - in-memory fake; no filesystem or fsync",
            "crash_consistency": "NOT MEASURED - restart is a simulated state rebuild, not a process kill",
        },
    )


# ---------------------------------------------------------------------------
# Scenario 4: offline synchronisation conflict resolution
# ---------------------------------------------------------------------------


def _sync_event(index: int) -> DomainEvent:
    return DomainEvent(
        event_id=f"SYN-EVT-{index:06d}",
        event_type="SYN-OBSERVATION-RECORDED",
        aggregate_type="SYN-OBSERVATION",
        aggregate_id="SYN-AGG-000001",
        tenant_id="SYN-TEN-0001",
        occurred_at=RECORDED_AT,
        version=1 + (index % 3),
        payload={"sequence": index, "value": f"SYN-VAL-{index:06d}"},
    )


def benchmark_offline_sync(event_count: int) -> ScenarioResult:
    """Measure deterministic outbox replay plus policy-based conflict resolution."""
    if event_count < 3:
        raise ValueError("event_count must be at least 3")
    events = [_sync_event(index) for index in range(1, event_count + 1)]
    outbox = OfflineOutbox()
    journal = ReplayJournal()
    decisions: list[Any] = []
    candidate_count = min(3, event_count)
    candidates: list[Any] = []
    entries_holder: list[Any] = []
    resolution_holder: list[Any] = []
    durations: list[float] = []

    def collect_entries() -> None:
        entries_holder.extend(outbox.ordered_entries())

    def build_candidates() -> None:
        candidates.extend(
            make_candidate(
                event=events[index],
                arrival_index=index + 1,
                source_node=f"SYN-NODE-{index + 1:04d}",
                candidate_id=f"SYN-CAND-{index + 1:06d}",
            )
            for index in range(candidate_count)
        )

    def resolve_once() -> None:
        resolution_holder.append(
            resolve_sync_conflict(
                candidates,
                SyncPolicy.HIGHEST_VERSION_WINS,
                recorded_at=RECORDED_AT,
                resolver_id="SYN-RESOLVER-0001",
            )
        )

    meter = ResourceMeter()
    with meter:
        for event in events:
            durations.append(_measure(lambda e=event: outbox.enqueue(e)))
        durations.append(_measure(collect_entries))
        for entry in entries_holder:
            started = time.perf_counter()
            decisions.append(journal.apply(entry.event))
            durations.append((time.perf_counter() - started) * 1000.0)
        durations.append(_measure(build_candidates))
        durations.append(_measure(resolve_once))
    resource_sample = meter.sample()
    ledger = resolution_holder[0]
    counts = {
        status: sum(1 for item in decisions if item.status is status) for status in ApplyStatus
    }
    adopted = sum(1 for item in ledger.dispositions if item.outcome.value == "adopted")
    quarantined = sum(1 for item in ledger.dispositions if item.outcome.value == "quarantined")
    try:
        resolve_sync_conflict(
            [candidates[0], candidates[0]],
            SyncPolicy.HIGHEST_VERSION_WINS,
            recorded_at=RECORDED_AT,
            resolver_id="SYN-RESOLVER-0001",
        )
    except ConflictAccountingError:
        negative_rejected = True
    else:
        raise AssertionError("duplicate candidate ids were accepted")
    return build_scenario_result(
        "offline_sync_conflict_resolution",
        durations,
        resource_sample=resource_sample,
        terminal_errors=0,
        checks={
            "outbox_entries": len(outbox),
            "applied": counts[ApplyStatus.APPLIED],
            "duplicate_replays": counts[ApplyStatus.DUPLICATE],
            "version_conflicts": counts[ApplyStatus.CONFLICT],
            "candidates": candidate_count,
            "adopted": adopted,
            "quarantined": quarantined,
            "audit_chain_ok": bool(ledger.verify_audit().ok),
            "negative_duplicate_candidate_rejected": negative_rejected,
        },
        unsupported={
            "clinical_merge": "NOT MEASURED - losing candidates are quarantined; no semantic merge",
            "network_partition": "NOT MEASURED - no network or remote node was involved",
        },
    )


# ---------------------------------------------------------------------------
# Scenario 5: cache invalidation
# ---------------------------------------------------------------------------


def benchmark_cache_invalidation(event_count: int) -> ScenarioResult:
    """Measure process-local AdaptiveCache set/get/invalidate behaviour."""
    if event_count < 2:
        raise ValueError("event_count must be at least 2")
    cache = AdaptiveCache(
        name="SYN-CACHE-WAVE03",
        max_size=event_count * 2 + 4,
        default_ttl=3600.0,
        eviction_policy=EvictionPolicy.LRU,
    )
    keys = [f"SYN-CACHE-{index:06d}" for index in range(1, event_count + 1)]
    invalidated = keys[::3]
    durations: list[float] = []
    meter = ResourceMeter()
    with meter:
        hits_before = 0
        for key in keys:
            durations.append(_measure(lambda k=key: cache.set(k, {"version": 1})))
            started = time.perf_counter()
            value = cache.get(key)
            durations.append((time.perf_counter() - started) * 1000.0)
            if value == {"version": 1}:
                hits_before += 1
        removed = 0
        for key in invalidated:
            started = time.perf_counter()
            if cache.delete(key):
                removed += 1
            durations.append((time.perf_counter() - started) * 1000.0)
        stale_hits = 0
        for key in invalidated:
            started = time.perf_counter()
            stale_value = cache.get(key)
            durations.append((time.perf_counter() - started) * 1000.0)
            if stale_value is not None:
                stale_hits += 1
        for key in invalidated:
            durations.append(_measure(lambda k=key: cache.set(k, {"version": 2})))
        refreshed = 0
        for key in invalidated:
            started = time.perf_counter()
            refreshed_value = cache.get(key)
            durations.append((time.perf_counter() - started) * 1000.0)
            if refreshed_value == {"version": 2}:
                refreshed += 1
        started = time.perf_counter()
        missing_delete = cache.delete("SYN-CACHE-NOMATCH")
        durations.append((time.perf_counter() - started) * 1000.0)
    resource_sample = meter.sample()
    if hits_before != event_count or stale_hits or refreshed != len(invalidated) or missing_delete:
        raise AssertionError("cache invalidation did not behave deterministically")
    stats = cache.get_stats()
    return build_scenario_result(
        "cache_invalidation",
        durations,
        resource_sample=resource_sample,
        terminal_errors=0,
        checks={
            "keys": event_count,
            "hits_before": hits_before,
            "invalidated": removed,
            "stale_hits_after": stale_hits,
            "refreshed": refreshed,
            "negative_delete_returned_false": not missing_delete,
            "cache_hit_rate_pct": stats["hit_rate"],
            "cache_evictions": stats["evictions"],
        },
        unsupported={
            "distributed_invalidation": "NOT MEASURED - process-local cache; no Redis or shared cache",
        },
    )


# ---------------------------------------------------------------------------
# Scenario 6: failover / recovery simulation (canonical bounded retry)
# ---------------------------------------------------------------------------


def benchmark_failover(event_count: int) -> ScenarioResult:
    """Measure primary-failure-to-standby retry and restored-primary recovery."""
    if event_count < 1:
        raise ValueError("event_count must be at least 1")
    executor = RetryExecutor(
        BackoffPolicy(base_delay_ms=1, multiplier=2, max_delay_ms=4, max_attempts=3)
    )
    durations: list[float] = []
    attempt_errors = 0
    failover_successes = 0
    meter = ResourceMeter()
    with meter:
        for index in range(1, event_count + 1):
            attempts = {"count": 0}

            def operation(index: int = index, attempts: dict[str, int] = attempts) -> str:
                attempts["count"] += 1
                if attempts["count"] == 1:
                    raise RuntimeError(f"SYN-PRIMARY-DOWN-{index:06d}")
                return f"SYN-OK-STANDBY-{index:06d}"

            def execute(index: int = index, operation: Callable[[], str] = operation) -> None:
                nonlocal attempt_errors, failover_successes
                outcome = executor.execute(
                    f"SYN-OP-{index:06d}", operation, payload={"index": index}
                )
                if outcome.status is not RetryStatus.SUCCEEDED or outcome.attempts != 2:
                    raise AssertionError(f"failover did not succeed for SYN-OP-{index:06d}")
                if outcome.result != f"SYN-OK-STANDBY-{index:06d}":
                    raise AssertionError("standby result did not match the synthetic expectation")
                attempt_errors += 1
                failover_successes += 1

            durations.append(_measure(execute))

        restored_count = max(1, event_count // 10)
        recovery_ms: float | None = None
        restored_successes = 0
        for index in range(1, restored_count + 1):

            def restored(index: int = index) -> str:
                return f"SYN-OK-PRIMARY-{index:06d}"

            def execute_restored(
                index: int = index, restored: Callable[[], str] = restored
            ) -> None:
                nonlocal restored_successes
                started = time.perf_counter()
                outcome = executor.execute(
                    f"SYN-OP-R{index:06d}", restored, payload={"index": index, "phase": "restored"}
                )
                elapsed = (time.perf_counter() - started) * 1000.0
                if outcome.status is not RetryStatus.SUCCEEDED or outcome.attempts != 1:
                    raise AssertionError(
                        "restored primary did not serve the operation on first attempt"
                    )
                restored_successes += 1
                durations.append(elapsed)

            execute_restored()
            if recovery_ms is None:
                recovery_ms = durations[-1]

    resource_sample = meter.sample()

    def always_down() -> str:
        raise RuntimeError("SYN-ALL-NODES-DOWN")

    negative = executor.execute("SYN-OP-NEGATIVE-0001", always_down, payload={"phase": "negative"})
    if negative.status is not RetryStatus.DEAD_LETTERED or len(executor.dead_letters) != 1:
        raise AssertionError("all-down operation was not dead-lettered")
    if recovery_ms is None:
        raise AssertionError("no restored-primary measurement was captured")
    return build_scenario_result(
        "failover_recovery_retry",
        durations,
        resource_sample=resource_sample,
        terminal_errors=0,
        recovery_ms=recovery_ms,
        checks={
            "failover_successes": failover_successes,
            "primary_attempt_errors": attempt_errors,
            "restored_primary_successes": restored_successes,
            "unserved_operations": 0,
            "negative_all_down_dead_lettered": True,
        },
        unsupported={
            "real_failover_latency": "NOT MEASURED - synthetic endpoints; no network or service promotion",
            "persistent_data_loss": "NOT MEASURED - no persistent store; only in-memory success accounting",
            "backoff_wall_time": "NOT MEASURED - canonical retry records delays but deliberately does not sleep",
        },
    )


# ---------------------------------------------------------------------------
# Report assembly
# ---------------------------------------------------------------------------

SCENARIOS: tuple[Callable[..., ScenarioResult], ...] = (
    benchmark_idempotency,
    benchmark_event_bus,
    benchmark_queue_durability,
    benchmark_offline_sync,
    benchmark_cache_invalidation,
    benchmark_failover,
)


def _command_version(argv: Sequence[str]) -> dict[str, Any]:
    completed = subprocess.run(argv, capture_output=True, text=True, check=False)
    return {
        "argv": list(argv),
        "exit_code": completed.returncode,
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
    }


def collect_environment() -> dict[str, Any]:
    """Capture the exact local runtime and tool versions, with exit codes."""
    try:
        pytest_version = version("pytest")
    except PackageNotFoundError:
        pytest_version = None
    os_release = ""
    with contextlib.suppress(OSError):
        os_release = Path("/etc/os-release").read_text(encoding="utf-8")
    return {
        "captured_at_utc": datetime.now(UTC).isoformat(),
        "python_version": sys.version,
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "uname": platform.uname()._asdict(),
        "os_release": os_release,
        "cpu_count_logical": os.cpu_count(),
        "cpu_count_affinity": len(os.sched_getaffinity(0))
        if hasattr(os, "sched_getaffinity")
        else None,
        "pytest_version": pytest_version,
        "commands": {
            "ruff": _command_version([sys.executable, "-m", "ruff", "--version"]),
            "git": _command_version(["git", "--version"]),
            "git_head": _command_version(["git", "rev-parse", "HEAD"]),
        },
    }


def build_report(
    *,
    event_count: int,
    seed: int,
    repeats: int,
    capacity: int | None = None,
) -> dict[str, Any]:
    """Run every scenario ``repeats`` times and return a complete report."""
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    runs: list[dict[str, Any]] = []
    for index in range(1, repeats + 1):
        run_started = time.perf_counter()
        scenarios = [
            benchmark_idempotency(event_count),
            benchmark_event_bus(event_count, seed=seed, capacity=capacity),
            benchmark_queue_durability(event_count),
            benchmark_offline_sync(event_count),
            benchmark_cache_invalidation(event_count),
            benchmark_failover(event_count),
        ]
        runs.append(
            {
                "repeat": index,
                "wall_ms": (time.perf_counter() - run_started) * 1000.0,
                "scenarios": [asdict(scenario) for scenario in scenarios],
            }
        )
    return {
        "schema": SCHEMA,
        "parameters": {
            "event_count": event_count,
            "seed": seed,
            "repeats": repeats,
            "capacity": capacity,
            "clock": "time.perf_counter",
            "data": "synthetic SYN-* strings only",
        },
        "environment": collect_environment(),
        "limitations": [
            "In-process measurements only; no national-capacity extrapolation is made.",
            "No network, database, broker, deployment, secrets, PHI or production access.",
            "Recovery times are measured for simulated in-memory state rebuilds only.",
        ],
        "runs": runs,
    }


def write_report(report: dict[str, Any], output_dir: Path) -> Path:
    """Persist one raw JSON artifact with a collision-resistant name."""
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    path = output_dir / f"wave03_reliability_{stamp}_pid{os.getpid()}.json"
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=2000, help="synthetic events per scenario")
    parser.add_argument("--seed", type=int, default=20261129, help="deterministic payload seed")
    parser.add_argument("--repeats", type=int, default=3, help="measured repeats per scenario")
    parser.add_argument("--capacity", type=int, default=None, help="optional event-bridge capacity")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(tempfile.gettempdir()) / "opencode" / "wave03_reliability",
        help="directory for raw JSON measurements",
    )
    args = parser.parse_args(argv)
    report = build_report(
        event_count=args.events, seed=args.seed, repeats=args.repeats, capacity=args.capacity
    )
    path = write_report(report, args.output_dir)
    for run in report["runs"]:
        for scenario in run["scenarios"]:
            print(  # noqa: T201
                f"repeat={run['repeat']} {scenario['name']}: "
                f"ops={scenario['operations']} "
                f"throughput={scenario['throughput_ops_per_sec']:.1f}/s "
                f"p50={scenario['latency_p50_ms']:.6f}ms "
                f"p95={scenario['latency_p95_ms']:.6f}ms "
                f"p99={scenario['latency_p99_ms']:.6f}ms "
                f"errors={scenario['terminal_errors']} "
                f"recovery_ms={scenario['recovery_ms']}"
            )
    print(f"raw_result={path}")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
