# Wave 03 Reliability Evidence — 2026-11-29 (corrected after independent review)

## 1. Scope, authority and disposition

- Mission: `GULA-MASTER-EXECUTION-2026-001`, Wave 03.
- Governance ledger read first: `docs/governance/GULA_MASTER_EXECUTION_LEDGER.md`.
- Branch: `execution/gula-master-security-and-parity-20261129`.
- Measured HEAD: `ff194e057e1a63d803ee36fc155b1c4d99912d2b` (`git rev-parse HEAD`, exit `0`). This differs from the HEAD recorded in the ledger's earlier topology section; the ledger was not modified by this work.
- Program position remains `HOLD`. **No gate was awarded.** No certification, production readiness claim, merge, deploy, external call or database access was performed.
- Planning assumptions (~46 million population, ~27,000 labs, ~96,000 lab personnel) are context only. They were not used in any calculation, and no local throughput was extrapolated to national capacity.
- This version supersedes the earlier Wave 03 evidence numbers after two medium independent-review findings. The earlier raw JSON and logs are retained unchanged as immutable superseded evidence (section 4).

Files created and then corrected under strict ownership:

| Path | Purpose |
|---|---|
| `scripts/reliability/wave03_benchmark.py` | Reproducible synthetic in-process benchmark harness and report writer. |
| `backend/tests/test_wave03_reliability.py` | Deterministic regressions, resource-meter boundary tests and negative/failure tests for the harness. |
| `docs/engineering/RELIABILITY_WAVE03_EVIDENCE_2026_11_29.md` | This evidence record. |

No protected repository file was created or modified by this work. Nothing was staged, committed, pushed, reset, cleaned or discarded. Generated `__pycache__` files from syntax/test checks were removed with targeted `rm -f`; no `git clean` was used. New raw measurements and logs were written only under `/tmp/opencode/wave03_reliability/`.

## 2. Exact environment

Recorded by the harness into the corrected raw JSON and cross-checked with explicit shell commands.

| Item | Exact value |
|---|---|
| Python used | `3.12.13 (main, Jun 23 2026, 15:18:55) [Clang 22.1.3 ]` |
| Python executable | `/home/samertts/.cache/gula-int-py312/bin/python` |
| OS | Ubuntu 22.04.5 LTS (Jammy Jellyfish), `VERSION_ID="22.04"` |
| Platform | `Linux-6.6.87.2-microsoft-standard-WSL2-x86_64-with-glibc2.35` |
| `uname -a` | `Linux Mustafa-Abbas 6.6.87.2-microsoft-standard-WSL2 #1 SMP PREEMPT_DYNAMIC Thu Jun 5 18:30:46 UTC 2025 x86_64 x86_64 x86_64 GNU/Linux` |
| CPU count (`nproc` / logical / affinity) | `2` / `2` / `2` |
| pytest | `9.2.0` |
| Ruff | `0.16.10` |
| git | `git version 2.34.1` |
| Clock | `time.perf_counter` for latency and elapsed time; `time.process_time` for CPU time |
| Memory readings | `/proc/self/status` `VmRSS` and `resource.getrusage(RUSAGE_SELF).ru_maxrss` (KiB on Linux) |

Command versions (exit `0` unless noted):

```text
python3 --version                                                       -> Python 3.10.12
command -v python; python --version                                     -> python: command not found (exit 127)
/home/samertts/.cache/gula-int-py312/bin/python --version                -> Python 3.12.13
PYTHONPATH=backend:. /home/samertts/.cache/gula-int-py312/bin/python -m pytest --version -> pytest 9.2.0
/home/samertts/.cache/gula-int-py312/bin/python -m ruff --version        -> ruff 0.16.10
git --version                                                           -> git version 2.34.1
nproc                                                                   -> 2
uname -a                                                                -> (value above)
```

There is no `python` executable on `PATH` in this environment, so the required benchmark command was run with the exact cached Python 3.12 executable used by prior mission evidence. The default system Python cannot import the canonical cache module: `PYTHONPATH=backend python3 -c "from app.kernel.runtime_performance import AdaptiveCache"` exited `1` with `NameError: name 'UTC' is not defined` at `backend/app/_compat.py:8`. Log: `/tmp/opencode/wave03_reliability/system_python_import.log`.

## 3. Exact commands and exit codes

All commands were run from `/home/samertts/workspace/projects/gula-integration`.

| Command | Exit | Result / authoritative log |
|---:|---:|---|
| `PYTHONPATH=backend:. /home/samertts/.cache/gula-int-py312/bin/python scripts/reliability/wave03_benchmark.py --events 2000 --seed 20261129 --repeats 3 --output-dir /tmp/opencode/wave03_reliability` | `0` | 18 measured scenario lines plus new raw result path; `/tmp/opencode/wave03_reliability/benchmark_wave03_corrected_stdout.log` |
| `PYTHONPATH=backend:. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_wave03_reliability.py -q` | `0` | `11 passed, 1 warning in 0.76s`; `/tmp/opencode/wave03_reliability/pytest_wave03_reviewfix_final.log` |
| `PYTHONPATH=backend:. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_wave03_reliability.py backend/tests/health_core/test_reliability_performance.py backend/tests/health_core/test_reliability_durable.py backend/tests/health_core/test_reliability_retry_metrics.py -q` | `0` | `39 passed, 1 warning in 1.34s`; `/tmp/opencode/wave03_reliability/pytest_combined_reliability_reviewfix_final.log` |
| `/home/samertts/.cache/gula-int-py312/bin/python -m ruff check scripts/reliability/wave03_benchmark.py backend/tests/test_wave03_reliability.py` | `0` | `All checks passed!`; `/tmp/opencode/wave03_reliability/ruff_wave03_reviewfix_final.log` |
| `PYTHONPATH=backend:. /home/samertts/.cache/gula-int-py312/bin/python -m py_compile scripts/reliability/wave03_benchmark.py backend/tests/test_wave03_reliability.py` | `0` | No output; `/tmp/opencode/wave03_reliability/py_compile_wave03_reviewfix_final.log` |
| `bandit scripts/reliability/wave03_benchmark.py backend/tests/test_wave03_reliability.py -ll -q` | `0` | No output after central integration fix; `/tmp/opencode/wave03_integration/bandit_reliability_final.log` |
| `git rev-parse HEAD` | `0` | `ff194e057e1a63d803ee36fc155b1c4d99912d2b` |
| `git diff --check` | `0` | No whitespace errors |

During central integration the worktree pre-commit hook found one Bandit `B108` medium finding on the literal default output path in `scripts/reliability/wave03_benchmark.py`. The default is now resolved through `tempfile.gettempdir()` with the same platform path (`/tmp/opencode/wave03_reliability` on this host); the authoritative benchmark command above already passes an explicit `--output-dir`, so its raw artifact and hash are unchanged. A smoke run with `--events 10 --repeats 1 --output-dir /tmp/opencode/wave03_integration/bench_smoke` exited `0` and wrote `/tmp/opencode/wave03_integration/bench_smoke.log`. Ruff exit `0`; combined reliability regression **39 passed, 1 warning in 0.92s, exit 0** (`/tmp/opencode/wave03_integration/pytest_reliability_combined_final.log`).

The only warning in pytest runs is the pre-existing `StarletteDeprecationWarning` from `fastapi/testclient.py`. No test was skipped, xfailed, filtered or weakened.

## 4. Sample size and raw artifacts

- Events per scenario per repeat: `2000`.
- Repeats: `3`.
- Seed: `20261129`.
- Event-bridge capacity: default `min(32, event_count // 4)` = `32`.
- Operations measured per repeat: `4,001` idempotency, `4,060` event bus, `2,003` WAL durability, `4,003` offline sync, `6,669` cache, `2,200` failover = `22,936` per repeat and `68,808` across three repeats.
- The WAL count increased by two operations per repeat because `commit()` and snapshot/WAL byte capture are now measured. The offline-sync count increased by two operations per repeat because entry collection and candidate construction are now measured.
- Full corrected run wall time: `1,286.52 ms`, `1,873.96 ms`, `2,087.88 ms` (about `5.25 s` total), well under the five-minute bound.
- Each measured duration is retained in the corrected raw JSON (`durations_ms` per scenario per repeat).

Authoritative corrected raw result:

| Path | Size | SHA-256 |
|---|---:|---|
| `/tmp/opencode/wave03_reliability/wave03_reliability_20261129T100152173227Z_pid186138.json` | `2,364,117` bytes | `97e5f6ab3e13679caa1d834c436775ab49e900fba82a1d4cf4f0d21ba07b4bc9` |

Authoritative supporting logs:

| Path | SHA-256 |
|---|---|
| `/tmp/opencode/wave03_reliability/benchmark_wave03_corrected_stdout.log` | `819c3a02745671ea661bd2eba7398fead98de74ef4fae69d0c54e948f4b8c54d` |
| `/tmp/opencode/wave03_reliability/pytest_wave03_reviewfix_final.log` | `5a13d5ee806da114c344e02f2cf7195f871d46456aa02111a42e877a54b206b9` |
| `/tmp/opencode/wave03_reliability/pytest_combined_reliability_reviewfix_final.log` | `8ab107ff3f1436da33c2c160aaf7d5616faa33dd1fb912ef7f0c986f42152af7` |
| `/tmp/opencode/wave03_reliability/ruff_wave03_reviewfix_final.log` | `82b3e6a6c090a57601d22943bd23fca9218d1031dbe5a7b754092f9a156b4f18` |
| `/tmp/opencode/wave03_reliability/py_compile_wave03_reviewfix_final.log` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |

Intermediate corrected-run logs `*_corrected.log` and the smoke JSON under `/tmp/opencode/wave03_reliability/reviewfix_smoke/` were validation artifacts and are not the authoritative set.

### Superseded immutable evidence

The following earlier artifacts were left untouched and are superseded by the corrected set above:

| Superseded artifact | SHA-256 / note |
|---|---|
| `/tmp/opencode/wave03_reliability/wave03_reliability_20261129T095226461677Z_pid156408.json` | `db1685e841c5ebdc843ec1e0923910b8dd20343af8f7fb0fe4d7b02d332d6a6c` — previous primary raw result; throughput included recovery/check time |
| `/tmp/opencode/wave03_reliability/benchmark_wave03_stdout.log` | `192fbf0b6cffa34ef33bf12cf46b9747477827837ca0fcf7f77b0e6a6f7a82d2` |
| `/tmp/opencode/wave03_reliability/pytest_wave03_final.log` | `0505519e247fbba313218a1c721db641fc9cdaade3b7411062ca8e2f4813baaa` |
| `/tmp/opencode/wave03_reliability/pytest_combined_reliability.log` | `0faf2d059e7e42f6c154d6eb742ec85d67722edd2365c981e93d046a689360b9` |
| `/tmp/opencode/wave03_reliability/ruff_wave03.log` | `82b3e6a6c090a57601d22943bd23fca9218d1031dbe5a7b754092f9a156b4f18` |
| `/tmp/opencode/wave03_reliability/wave03_reliability_20261129T094930988351Z_pid145010.json` and `smoke/`, `smoke2/` JSON | Earlier exploratory/smoke artifacts, already superseded before the review |

Their hashes were re-read after the corrected run and are unchanged.

## 5. Measured results

All values below are computed from the three corrected repeats. Throughput and percentiles are derived by the harness from `time.perf_counter`; no value is estimated. "Errors" means terminal operation failures; expected retry attempts are reported separately. Throughput now uses an elapsed interval that excludes recovery, tamper, negative-probe and post-check work (section 8).

| Scenario | Ops/repeat | Throughput ops/s (min–max, mean) | p50 ms (min–max) | p95 ms (min–max) | p99 ms (min–max) | Max ms (max) | Terminal errors | Recovery ms (min–max, mean) |
|---|---:|---|---|---|---|---:|---:|---|
| Idempotency / duplicate suppression | 4,001 | 11,924.7–16,079.5, 13,567.6 | 0.0488–0.0566 | 0.1282–0.1543 | 0.2278–0.3431 | 12.858 | 0 (0.00%) | Not applicable |
| Event bus backpressure / replay | 4,060 | 8,104.2–12,804.7, 10,945.9 | 0.0662–0.0759 | 0.1713–0.2236 | 0.2790–1.1330 | 14.341 | 0 (0.00%) | 242.3973–615.3577, 449.9029 |
| Queue durability (in-memory WAL) | 2,003 | 9,140.2–25,640.3, 18,641.1 | 0.0171–0.0421 | 0.0426–0.1031 | 0.0899–0.5949 | 59.824 | 0 (0.00%) | 25.6075–59.8244, 38.4213 |
| Offline sync conflict resolution | 4,003 | 138,172.2–521,988.7, 349,829.3 | 0.0017–0.0034 | 0.0020–0.0076 | 0.0031–0.0515 | 1.466 | 0 (0.00%) | Not applicable |
| Cache invalidation | 6,669 | 189,258.5–466,282.8, 361,619.9 | 0.0014–0.0020 | 0.0030–0.0057 | 0.0041–0.0453 | 2.094 | 0 (0.00%) | Not applicable |
| Failover / recovery retry | 2,200 | 22,167.8–90,377.8, 59,191.0 | 0.0094–0.0235 | 0.0167–0.0587 | 0.0284–0.3285 | 9.334 | 0 (0.00%) | 0.0129–0.0786, 0.0378 |

Measured process resources (per repeat, min–max across repeats):

| Scenario | CPU ms | Current RSS KiB | Peak RSS delta KiB |
|---|---:|---:|---:|
| Idempotency / duplicate suppression | 248.98–313.82 | 30,312–37,632 | 0–5,632 |
| Event bus backpressure / replay | 311.59–353.08 | 32,872–37,632 | 0–1,908 |
| Queue durability (in-memory WAL) | 78.23–211.95 | 40,240–41,804 | 0 |
| Offline sync conflict resolution | 7.70–29.14 | 38,640–42,060 | 0 |
| Cache invalidation | 14.25–35.34 | 38,640–42,060 | 0 |
| Failover / recovery retry | 24.47–80.73 | 38,640–42,060 | 0 |

`ru_maxrss` is a cumulative high-water mark on Linux; a delta of `0` means the scenario did not raise the process-wide peak, not that no memory was used. Current RSS is read from `VmRSS` at context exit.

### Scenario-level correctness measurements

- Idempotency: `2,000` unique effects, `2,000` duplicate replays, audit chain verified, simulated-restart data loss `0`; reuse of a key with a different payload was rejected as an `IdempotencyConflictError`.
- Event bus: capacity `32`, `60` publishes were backpressured and all `60` were deferred then replayed; `2,000` committed keys before crash and `2,001` after recovery (one in-flight event redelivered and committed); missing committed keys `0`, pending redelivery `0`, `8,002` log entries replayed.
- Queue durability: `1,000` committed snapshot records plus `1,000` uncommitted WAL records restored to `2,000` records with sequence `2,000`; data loss `0`; a checksum-tampered WAL was rejected after the timed interval.
- Offline sync: `2,000` outbox entries; `3` applied, `1,997` version-conflict decisions, `0` duplicates; among `3` explicit candidates, `1` adopted and `2` quarantined under `HIGHEST_VERSION_WINS`; audit chain verified; duplicate candidate IDs rejected after the timed interval.
- Cache invalidation: `2,000` keys populated, `667` invalidated, `0` stale hits after invalidation, `667` refreshed to version 2, `0` evictions, `80.0%` cache hit rate in the measured run; deleting a nonexistent key returned `False`.
- Failover: `2,000` operations succeeded on the standby after one injected primary failure; `2,000` primary attempt errors were observed and counted separately from terminal errors; `0` unserved operations; `200` restored-primary successes; an all-nodes-down operation was dead-lettered after the bounded retry budget, with the dead-letter check outside the timed interval.

## 6. Interpretation

The corrected harness demonstrates that the canonical synthetic reliability services behave deterministically under repeat in-process load on this two-logical-CPU host, and gives local latency/throughput/recovery measurements for that behaviour only. The dominant cost remains the queue/hash-chained event path; cache and conflict-disposition paths are much faster because they are simple in-memory maps. Event-bus recovery measured `242–615 ms` for replaying `8,002` log entries, while WAL snapshot replay measured `26–60 ms` for `2,000` records; these are simulated state rebuilds, not real crash or restart timings.

Throughput now describes only the measured operation interval. The wide repeat-to-repeat spread (for example event-bus p99 `0.279–1.133 ms` and offline throughput `138k–522k ops/s`) is reported as measured; it is not averaged away or used to claim a production SLA. Regression bounds in `backend/tests/test_wave03_reliability.py` remain loose sanity envelopes (throughput floor `100 ops/s`, p99 ceiling `1,000 ms`, recovery ceiling `5,000 ms`) and now also assert that elapsed time covers all recorded durations. They assert structure and measurement integrity, not service-level objectives. No test asserts or implies national capacity.

## 7. Limitations and NOT MEASURED items

The harness records these explicitly in the raw JSON; they are not omitted or filled with estimates:

- `database_idempotency`: **NOT MEASURED** — in-process processor only, no database unique constraint.
- `broker_backpressure`: **NOT MEASURED** — bounded bridge is harness-local; no broker was contacted.
- `payload_after_recovery`: **NOT MEASURED** — `durable_queue` retains only a SHA-256 payload digest, not payload content.
- `fsync_durability` and `crash_consistency`: **NOT MEASURED** — in-memory fake; no filesystem, fsync or process kill.
- `clinical_merge` and `network_partition`: **NOT MEASURED** — losing candidates are quarantined; no semantic merge and no remote node.
- `distributed_invalidation`: **NOT MEASURED** — process-local `AdaptiveCache`; no Redis or shared cache.
- `real_failover_latency`, `persistent_data_loss`, `backoff_wall_time`: **NOT MEASURED** — synthetic endpoints, no persistent store, and canonical retry records delays without sleeping.

Additional residual limits: single host, two logical CPUs, one Python process, no concurrent-client load generator, no real HTTP/gRPC/service mesh, no queue broker, no network, no database, no secrets, no PHI, no deployment and no production access. Normal Python loop and bookkeeping overhead remains inside the timed interval, but each scenario operation is individually timed and post-exit checks are excluded. The default system Python 3.10.12 cannot import the canonical cache module (see section 2), so reproducibility currently depends on the recorded Python 3.12 interpreter. This is not a full test-suite result and awards no gate.

## 8. Independent-review disposition: VERIFIED WITH RESIDUALS

This records the owner's verification of the follow-up review findings; it is not a new external approval or gate award.

- **Finding 1 — false admission-decision statement (medium): resolved.** The prior evidence claimed the bounded-bridge admission decision was inside the measured interval while `rejected = len(pending) >= capacity` preceded `started = time.perf_counter()`. The harness now starts the timer before the admission decision, so the decision is genuinely measured. Drain scheduling remains outside that admission interval, but each drained `queue.process` call is a separate measured duration. Deferred replay and crash recovery remain separately measured, as the review confirmed.
- **Finding 2 — throughput denominator included unmeasured recovery/check time (medium): resolved.** `ResourceMeter.__exit__` now freezes wall time, CPU time, peak RSS, current RSS and CPU counts; `sample()` returns those frozen values. Every scenario samples immediately after its `with` block, so simulated recovery, tamper rejection, duplicate-candidate rejection, dead-letter verification and ledger reuse are excluded from elapsed. Previously unmeasured in-block work was converted into measured operations: WAL `commit()` and snapshot/WAL byte capture; offline outbox entry collection, candidate construction and single conflict resolution. The new regression asserts `elapsed_ms >= sum(durations_ms)` and that sampling before context exit raises.
- **Residual:** the harness is still in-process and synthetic; replay/recovery are simulated state rebuilds, not real broker, database, process-kill or service-promotion events. System Python 3.10.12 remains unusable for this import path.
- **Residual:** exact absolute performance is host-contention sensitive (two logical CPUs); the corrected run is evidence for this host and interpreter only.

## 9. Blockers and independent-review needs

- **Environment blocker:** system Python 3.10.12 import failure in `backend/app/_compat.py:8` prevents running this harness with the default interpreter. This is a pre-existing source/environment defect; no production or shared file was changed.
- **Independent review still needed:** confirm the corrected resource-meter boundary semantics and that no excluded check/recovery work re-enters the throughput denominator.
- **Independent review still needed:** confirm the admission decision is inside the timed block and that drain scheduling is transparently separate while drained process calls are measured.
- **Independent review still needed:** confirm resource-measurement semantics (`ru_maxrss` high-water mark versus `VmRSS` current RSS) and that recovery timings are not represented as real crash-restart or failover timings.
- **Independent review still needed:** confirm the three owned files are the only repository changes from this work and that no pre-existing dirty workflow, manifest, security, pharmacy or production file was touched.
- Any future production wiring, clinical-policy decision, external integration or capacity claim requires separate named authority and evidence; none is granted here.

## 10. Final disposition

Engineering evidence only: six synthetic reliability scenarios measured locally with `68,808` recorded operations across three repeats; `11` new deterministic tests passing; `39` targeted reliability tests passing together; Ruff and syntax checks clean. Both medium review findings are corrected with residuals documented above. The earlier raw JSON and logs are preserved as superseded immutable evidence. `HOLD` remains unchanged, no gate awarded, no commit created, and no release or certification status changed.
