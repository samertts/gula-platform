"""Wave 03 reliability benchmark regressions.

Deterministic assertions use fixed synthetic seeds and locally observed sanity
bounds from the 2026-11-29 in-process run. They are not SLAs and make no claim
about national capacity, production throughput or external systems.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from scripts.reliability.wave03_benchmark import (
    SCENARIOS,
    SCHEMA,
    ResourceMeter,
    ResourceSample,
    benchmark_cache_invalidation,
    benchmark_event_bus,
    benchmark_failover,
    benchmark_idempotency,
    benchmark_offline_sync,
    benchmark_queue_durability,
    build_report,
    build_scenario_result,
    percentile,
    write_report,
)

# Locally observed on this host (2026-11-29): the corrected 2000-event benchmark
# stayed above 8104 ops/s with p99 <=1.133 ms and simulated recovery <=615.4 ms.
# The bounds below retain wide slack so these are structural regressions, not SLAs.
LOCAL_THROUGHPUT_FLOOR_OPS_PER_SEC = 100.0
LOCAL_LATENCY_CEILING_MS = 1000.0
LOCAL_RECOVERY_CEILING_MS = 5000.0
SEED = 20261129
SCENARIO_NAMES = {
    "idempotency_duplicate_suppression",
    "event_bus_backpressure_replay",
    "queue_durability_wal_replay",
    "offline_sync_conflict_resolution",
    "cache_invalidation",
    "failover_recovery_retry",
}


def _assert_measured_envelope(result: Any) -> None:
    assert result.operations > 0
    assert result.elapsed_ms > 0
    assert result.throughput_ops_per_sec == pytest.approx(
        result.operations / (result.elapsed_ms / 1000.0)
    )
    assert result.latency_p50_ms <= result.latency_p95_ms <= result.latency_p99_ms
    assert result.latency_p99_ms <= result.latency_max_ms
    assert result.throughput_ops_per_sec > LOCAL_THROUGHPUT_FLOOR_OPS_PER_SEC
    assert result.latency_p99_ms < LOCAL_LATENCY_CEILING_MS
    assert result.terminal_error_rate == pytest.approx(result.terminal_errors / result.operations)
    assert result.durations_ms == tuple(result.durations_ms)
    assert all(value >= 0 for value in result.durations_ms)
    assert result.elapsed_ms >= sum(result.durations_ms) - 0.001


def _fixed_sample() -> ResourceSample:
    return ResourceSample(
        elapsed_ms=20.0,
        cpu_ms=5.0,
        cpu_count_logical=2,
        cpu_count_affinity=2,
        rss_kib=100_000,
        peak_rss_start_kib=99_000,
        peak_rss_end_kib=101_000,
        peak_rss_delta_kib=2_000,
    )


def test_scenario_summary_is_derived_from_supplied_measurements() -> None:
    durations = (4.0, 1.0, 3.0, 2.0)
    result = build_scenario_result(
        "unit_statistics",
        durations,
        resource_sample=_fixed_sample(),
        terminal_errors=1,
    )
    assert result.operations == 4
    assert result.throughput_ops_per_sec == pytest.approx(4 / 0.020)
    assert result.latency_p50_ms == percentile(durations, 0.50)
    assert result.latency_p95_ms == percentile(durations, 0.95)
    assert result.latency_p99_ms == percentile(durations, 0.99)
    assert result.latency_max_ms == 4.0
    assert result.terminal_error_rate == pytest.approx(0.25)
    assert result.durations_ms == durations


def test_resource_meter_freezes_readings_at_context_exit() -> None:
    meter = ResourceMeter()
    with meter:
        _ = sum(range(10_000))
    first = meter.sample()
    _ = sum(range(200_000))
    assert meter.sample() == first
    assert first.elapsed_ms > 0


def test_resource_meter_rejects_sampling_before_exit() -> None:
    with pytest.raises(RuntimeError, match="before context exit"):
        ResourceMeter().sample()


def test_idempotency_duplicate_suppression_measured() -> None:
    result = benchmark_idempotency(16)
    _assert_measured_envelope(result)
    assert result.checks["primary_operations"] == 32
    assert result.checks["unique_effects"] == 16
    assert result.checks["duplicate_replays"] == 16
    assert result.checks["restart_data_loss"] == 0
    assert result.checks["negative_key_reuse_rejected"] is True
    assert "NOT MEASURED" in result.unsupported["database_idempotency"]


def test_event_bus_backpressure_replay_and_recovery_measured() -> None:
    result = benchmark_event_bus(12, seed=SEED, capacity=3)
    _assert_measured_envelope(result)
    checks = result.checks
    assert checks["capacity"] == 3
    assert checks["backpressured"] > 0
    assert checks["deferred_replayed"] == checks["backpressured"]
    assert checks["missing_committed_keys"] == 0
    assert checks["committed_after_recovery"] >= checks["committed_before_crash"]
    assert checks["redelivered_in_flight"] == 1
    assert checks["pending_redelivery"] == 0
    assert result.recovery_ms is not None
    assert 0 <= result.recovery_ms < LOCAL_RECOVERY_CEILING_MS
    assert "NOT MEASURED" in result.unsupported["payload_after_recovery"]


def test_queue_wal_recovery_and_tamper_rejection_measured() -> None:
    result = benchmark_queue_durability(10)
    _assert_measured_envelope(result)
    checks = result.checks
    assert checks["restored_records"] == 10
    assert checks["data_loss_records"] == 0
    assert checks["restored_sequence"] == 10
    assert checks["negative_tamper_rejected"] is True
    assert result.recovery_ms is not None
    assert 0 <= result.recovery_ms < LOCAL_RECOVERY_CEILING_MS
    assert "NOT MEASURED" in result.unsupported["fsync_durability"]


def test_offline_sync_conflict_resolution_measured() -> None:
    result = benchmark_offline_sync(9)
    _assert_measured_envelope(result)
    checks = result.checks
    assert checks["outbox_entries"] == 9
    assert (
        checks["applied"] + checks["duplicate_replays"] + checks["version_conflicts"] == 9
    )
    assert checks["version_conflicts"] > 0
    assert checks["candidates"] == 3
    assert checks["adopted"] + checks["quarantined"] == checks["candidates"]
    assert checks["adopted"] == 1
    assert checks["audit_chain_ok"] is True
    assert checks["negative_duplicate_candidate_rejected"] is True


def test_cache_invalidation_measured() -> None:
    result = benchmark_cache_invalidation(9)
    _assert_measured_envelope(result)
    checks = result.checks
    assert checks["keys"] == 9
    assert checks["hits_before"] == 9
    assert checks["invalidated"] == 3
    assert checks["stale_hits_after"] == 0
    assert checks["refreshed"] == 3
    assert checks["negative_delete_returned_false"] is True
    assert checks["cache_evictions"] == 0


def test_failover_retry_and_all_down_dead_letter_measured() -> None:
    result = benchmark_failover(6)
    _assert_measured_envelope(result)
    checks = result.checks
    assert checks["failover_successes"] == 6
    assert checks["primary_attempt_errors"] == 6
    assert checks["unserved_operations"] == 0
    assert checks["negative_all_down_dead_lettered"] is True
    assert result.recovery_ms is not None
    assert 0 <= result.recovery_ms < LOCAL_RECOVERY_CEILING_MS
    assert "NOT MEASURED" in result.unsupported["real_failover_latency"]


def test_report_is_reproducible_and_marks_unsupported(tmp_path: Any) -> None:
    report = build_report(event_count=6, seed=SEED, repeats=1, capacity=2)
    assert report["schema"] == SCHEMA
    assert report["parameters"]["event_count"] == 6
    assert report["environment"]["python_version"]
    assert len(report["runs"]) == 1
    scenarios = report["runs"][0]["scenarios"]
    assert {item["name"] for item in scenarios} == SCENARIO_NAMES
    assert len(SCENARIOS) == len(SCENARIO_NAMES)
    assert all(item["terminal_errors"] == 0 for item in scenarios)
    assert all(
        value.startswith("NOT MEASURED") or "NOT MEASURED" in value
        for item in scenarios
        for value in item["unsupported"].values()
    )
    path = write_report(report, tmp_path)
    assert path.exists()
    assert json.loads(path.read_text(encoding="utf-8"))["schema"] == SCHEMA


def test_invalid_benchmark_inputs_are_rejected() -> None:
    with pytest.raises(ValueError):
        benchmark_idempotency(0)
    with pytest.raises(ValueError):
        benchmark_event_bus(4, capacity=4)
    with pytest.raises(ValueError):
        build_report(event_count=4, seed=SEED, repeats=0)
