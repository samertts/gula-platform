#!/usr/bin/env python3
"""Small controlled latency probe for the pilot API.

This is not a capacity benchmark. It measures p50/p95/p99 latency for the
read paths the pilot UI depends on, against the local disposable PostgreSQL
and Redis services, so the readiness report can state measured numbers instead
of guessing.

Usage:
    PILOT_ADMIN_PASSWORD=... GULA_LOAD_TOKEN=... python scripts/pilot_load_probe.py
    (run through scripts/pilot_load_probe.sh for token acquisition)

Environment:
    GULA_BASE_URL       default http://127.0.0.1:8000
    GULA_EVIDENCE_DIR   default /tmp/opencode/pilot1_evidence
    GULA_LOAD_TOKEN     bearer token (required)
    GULA_LOAD_RESULT_TOKEN  public result token (optional)
"""

from __future__ import annotations

import json
import os
import pathlib
import statistics
import threading
import time
import urllib.error
import urllib.request

BASE = os.getenv("GULA_BASE_URL", "http://127.0.0.1:8000")
OUT = pathlib.Path(os.getenv("GULA_EVIDENCE_DIR", "/tmp/opencode/pilot1_evidence"))
OUT.mkdir(parents=True, exist_ok=True)
TOKEN = os.environ.get("GULA_LOAD_TOKEN", "")
PUBLIC_TOKEN = os.environ.get("GULA_LOAD_RESULT_TOKEN", "")

CONCURRENCY = int(os.getenv("GULA_LOAD_CONCURRENCY", "8"))
REQUESTS = int(os.getenv("GULA_LOAD_REQUESTS", "40"))
# Route-level limits are per minute (30-120/min per user). Pausing between
# scenarios keeps the probe measuring latency instead of the limiter.
PAUSE_SECONDS = float(os.getenv("GULA_LOAD_PAUSE_SECONDS", "61"))
TIMEOUT = 30.0


def one_request(path: str, token: str | None) -> tuple[float, int]:
    headers = {"User-Agent": "gula-load", "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(BASE + path, headers=headers)
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        exc.read()
        status = exc.code
    except Exception:
        status = 0
    return (time.perf_counter() - started) * 1000.0, status


def probe(
    name: str,
    path: str,
    token: str | None,
    requests: int = REQUESTS,
    concurrency: int = CONCURRENCY,
) -> dict:
    latencies: list[float] = []
    statuses: dict[int, int] = {}
    lock = threading.Lock()
    next_index = 0

    def worker() -> None:
        nonlocal next_index
        while True:
            with lock:
                if next_index >= requests:
                    return
                next_index += 1
            elapsed, status = one_request(path, token)
            with lock:
                latencies.append(elapsed)
                statuses[status] = statuses.get(status, 0) + 1

    threads = [threading.Thread(target=worker) for _ in range(concurrency)]
    started = time.perf_counter()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    wall = time.perf_counter() - started
    latencies.sort()

    def percentile(p: float) -> float:
        if not latencies:
            return 0.0
        index = min(len(latencies) - 1, max(0, round(p / 100.0 * (len(latencies) - 1))))
        return round(latencies[index], 2)

    result = {
        "name": name,
        "path": path,
        "requests": requests,
        "concurrency": concurrency,
        "wall_seconds": round(wall, 3),
        "throughput_rps": round(requests / wall, 2) if wall else None,
        "errors": {str(k): v for k, v in sorted(statuses.items()) if k != 200},
        "ok": statuses.get(200, 0),
        "mean_ms": round(statistics.mean(latencies), 2) if latencies else None,
        "p50_ms": percentile(50),
        "p95_ms": percentile(95),
        "p99_ms": percentile(99),
        "max_ms": round(max(latencies), 2) if latencies else None,
    }
    print(json.dumps(result))  # noqa: T201
    return result


def main() -> int:
    if not TOKEN:
        raise SystemExit("GULA_LOAD_TOKEN is required")
    # Warm caches/routes so the measured numbers reflect steady state.
    for path, token in (
        ("/health/ready", None),
        ("/patients?search=GULA", TOKEN),
        ("/orders?limit=10", TOKEN),
        ("/test-results?limit=10", TOKEN),
        ("/stats/summary", TOKEN),
        ("/alerts?hours=24", TOKEN),
    ):
        one_request(path, token)

    scenarios = [
        ("health_ready", "/health/ready", None, REQUESTS, CONCURRENCY),
        ("patients_search", "/patients?search=GULA", TOKEN, REQUESTS, CONCURRENCY),
        ("orders_list", "/orders?limit=10", TOKEN, REQUESTS, CONCURRENCY),
        ("results_list", "/test-results?limit=10", TOKEN, REQUESTS, CONCURRENCY),
        ("stats_summary_cached", "/stats/summary", TOKEN, REQUESTS, CONCURRENCY),
        ("critical_alerts", "/alerts?hours=24", TOKEN, REQUESTS, CONCURRENCY),
    ]
    if PUBLIC_TOKEN:
        scenarios.extend(
            [
                ("public_result_json", f"/r/{PUBLIC_TOKEN}", None, 20, 4),
                ("public_result_pdf", f"/r/{PUBLIC_TOKEN}/pdf", None, 8, 4),
            ]
        )

    measured = []
    for index, (name, path, token, requests, concurrency) in enumerate(scenarios):
        if index:
            time.sleep(PAUSE_SECONDS)
        measured.append(probe(name, path, token, requests=requests, concurrency=concurrency))

    payload = {
        "base": BASE,
        "concurrency_default": CONCURRENCY,
        "requests_default": REQUESTS,
        "pause_seconds_between_scenarios": PAUSE_SECONDS,
        "scenarios": measured,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (OUT / "load_probe.json").write_text(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
