# Wave 04 Workstream F — Synthetic National Integration Tests

This directory documents the owned test package for Workstream F. The package
provides strictly scoped synthetic integration evidence for national GULA
domains. It is intentionally unwired from production routes, factories,
migrations and startup paths.

## Program posture

`HOLD`. These tests provide development evidence only. They do not award a gate
and make no production, clinical, legal, government, certification or
regulatory-approval claim.

## Boundary labels

Every fake boundary is labelled in code and in the evidence record:

| Label | Meaning |
|---|---|
| `IN_MEMORY_SIMULATION` | Test-local session/store/lock bookkeeping; no SQL, durable row or database transaction. |
| `IN_MEMORY_BRIDGE_FROM_REAL_DOMAIN_EMISSION` | A kernel envelope built only from a payload captured from a real canonical domain emission. |
| `TEST_LOCAL_CHAIN` | A local SHA-256 chain over canonical audit-seam calls; not a database-backed audit table or anchor file. |
| `IN_MEMORY_REPLAY` | Canonical outbox/replay decisions with process-local state; no device or broker. |
| `IN_MEMORY_SYNTHETIC_FAULT` | Canonical gateway primitives driven by in-process synthetic failures; no HTTP client or endpoint. |
| `SIMULATED` | Citizen mobile/device and notification sender boundaries injected at canonical seams. |

Canonical modules under `app` and `shared` compute decisions, transitions,
mappings and verification results. The test-local adapters only supply inputs,
record calls and assert outcomes.

## Owned files

- `backend/tests/wave04_workstream_f/__init__.py` — synthetic-only package declaration.
- `backend/tests/wave04_workstream_f/conftest.py` — owned fixtures; no skip, filter or deselection hooks.
- `backend/tests/wave04_workstream_f/support.py` — fixtures, canonical authorization stubs and synthetic identifiers.
- `backend/tests/wave04_workstream_f/adapters/canonical_db_adapter.py` — tenant-scoped in-memory session/query/update/lock simulation.
- `backend/tests/wave04_workstream_f/adapters/domain_event_capture.py` — shared-event capture plus labelled bridge into the canonical kernel bus.
- `backend/tests/wave04_workstream_f/adapters/audit_trace_probe.py` — labelled audit chain and identity-audit correlation.
- `backend/tests/wave04_workstream_f/adapters/offline_replay_probe.py` — tenant-isolation facade over canonical replay primitives.
- `backend/tests/wave04_workstream_f/adapters/gateway_failure_probe.py` — canonical gateway/shared circuit primitives with synthetic faults.
- `backend/tests/wave04_workstream_f/test_identity_linkage.py` — MPI link lifecycle and real citizen event emission.
- `backend/tests/wave04_workstream_f/test_authorization_decision_contract.py` — canonical authorization allow/deny reasons and audit references.
- `backend/tests/wave04_workstream_f/test_event_audit_replay_contract.py` — emission bridge, inbox dedup, recovery, audit correlation and replay conflicts.
- `backend/tests/wave04_workstream_f/test_gateway_failure_contract.py` — breaker, rate limit, validation, routing and notification failure paths.
- `backend/tests/wave04_workstream_f/test_cross_domain_journey.py` — one synthetic journey across all national surfaces plus provider-registry check.

## Run commands

From the repository root:

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/wave04_workstream_f -q
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/wave03_functional -q
/home/samertts/.cache/gula-int-py312/bin/python -m ruff check backend/tests/wave04_workstream_f
```

No skips, xfails, warning filters, deselections or weakened assertions are used.
The full command transcript, exact counts, warnings, hashes and residuals are in
`docs/integration/WAVE04_F_NATIONAL_INTEGRATION_EVIDENCE_2026_11_29.md`.

## Explicit limits

- No real database, row lock, broker, durable log, deployment endpoint, HTTP client, mobile device or push service is contacted.
- No real PHI, Iraqi identity data, government credential or production setting is used.
- The two event systems present in the repository are selected explicitly: national services emit through `shared.events`, while delivery/inbox/recovery assertions use `app.kernel.event_bus` through a labelled bridge.
- Public-health declaration creation and pharmacy-specific kernel/offline protocols are not claimed; their absence is recorded in the evidence record.
- No canonical module, migration, workflow, governance document or pre-existing dirty/untracked file is modified by this workstream.
