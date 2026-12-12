# WAVE04 C — Public Health Workflow (2026-11-29)

## Scope (strict)
- Owned new files (as specified by task) plus the test fixture file added for execution:
  - `backend/app/public_health/application/wave04_workflow.py`
  - `backend/app/public_health/application/wave04_lab_contract.py`
  - `backend/tests/wave04_public_health/__init__.py`
  - `backend/tests/wave04_public_health/support.py`
  - `backend/tests/wave04_public_health/test_surveillance_workflow.py`
  - `backend/tests/wave04_public_health/test_declaration_boundary.py`
  - `backend/tests/wave04_public_health/conftest.py` (required for Wave04 tests; listed here as owned-in-practice for this workstream correction)
  - `docs/integration/WAVE04_C_PUBLIC_HEALTH_WORKFLOW_2026_11_29.md`
  - `docs/integration/WAVE04_C_APPROVAL_REQUESTS_2026_11_29.md`
- No modifications to pre-existing dirty/tracked/untracked files outside this owned set (except the explicit addition of `backend/tests/wave04_public_health/conftest.py` noted above).

## Canonical reuse proof (no duplicate engine/DB/event bus/auth/audit/outbox)
- Workflow service composes existing `PublicHealthService` (`backend/app/public_health/application/service.py`) and existing domain enums/models/events patterns; no second surveillance engine/database created.
- Authorization: `authorization_checker` injection point (caller supplies canonical decision primitive usage context); tests use injected checker (`tests/wave04_public_health/support.py`) to validate deny paths.
- Audit: workflow service accepts an injectable audit writer (`audit_writer`, default `app.services.audit_service.log_action`) and invokes it per modeled transition with no suppression in `wave04_workflow.py` (`_audit` does not catch exceptions). In Wave04 tests, a `Wave04AuditWriter` adapter (`backend/tests/wave04_public_health/support.py`) captures calls and tests assert **exact audit action lists per scenario** (including duplicate ingest, blocked decision boundary, alternative closure path, and notification dedupe suppression). Persistence semantics are **test-adapter capture only**; this does **not** prove canonical SQLAlchemy `AuditLog` row insertion or hash-chain persistence.
- Outbox/events: uses injectable outbox writer (`outbox_writer`, default `app.services.outbox_service.emit_to_outbox`) for workflow/domain and notification dispatch events (no suppression in the workflow’s outbox/event emit paths shown above); domain envelope uses `app.national.events.base.NationalDomainEvent`. Tests can assert dispatch calls via injected fakes.
- Lab linkage contract: synthetic versioned contract in `backend/app/public_health/application/wave04_lab_contract.py` (`wave04.labref.v1`) with provenance fields (`source_event_id`, `source_system`, `source_version`, `observed_at`, `received_at`, `lab_result_id` and related linkage fields). No schema migration, no network/credentials.

## Exact workflow coverage matrix (state machine)
Implemented explicit states/transitions in `Wave04PublicHealthWorkflowService`:
- `signal_received` -> `validated` | `rejected`
- `validated` -> `classified` | `rejected`
- `classified` -> `investigating` | `rejected`
- `investigating` -> `escalated` | `closed`
- `escalated` -> `decision_boundary` | `closed`
- `decision_boundary` -> `notified` | `closed`
- `notified` -> `closed`
- `closed` terminal; `rejected` terminal.

Coverage:
- Event-based and indicator-based signal ingestion via injected `policy` (`Wave04Policy`, provenance-bearing). Missing policy => `Wave04BlockedError` (BLOCKED/NOT APPROVED).
- Validation uses allowlisted input fields and explicit checks; unknown fields/status/transitions rejected.
- Lab result linkage via synthetic v1 contract (`attach_lab_result_reference`), provenance recorded on workflow record and audit/event emitted.
- Duplicate signal detection via injected `DuplicateSignalRepository` (fingerprint). Duplicate => rejected path + `Wave04DuplicateSignalError` on repeat ingest attempt (deterministic).
- Every modeled transition emits an audit entry via the injected audit writer and emits outbox-backed domain events (`_emit_event`) (tested with injected writers/adapters).
- Notification: `notify` enforces allowlisted payload, records `dedupe_key`, maintains `notification_log` with attempt counts and `suppressed_duplicate_dispatch`. First dispatch emits one outbox `public_health.wave04.notification.dispatch_requested` (with `attempt`, `dedupe_key`, `attempt_policy`). A second `notify` call with the **same** `dedupe_key` does **not** emit a second dispatch (dedupe suppression) and increments `attempts` / records suppression (tested). No external delivery.
- Investigation/contact workflows not directly implemented as separate entities beyond role-authorized transitions in this slice; no real person data. (Marked PARTIALLY VERIFIED at workflow-step level.)
- Authorized Decision boundary: `reach_decision_boundary` may be reached only with valid transitions/authorization. If no `Wave04LegalAuthorityApproval` injected => BLOCKED/NOT APPROVED and emits blocked boundary event; no `declared_by` written, no legal declaration created, no external submission. If approval object injected, boundary reached with explicit audit noting `legal_declaration_created=false`, `external_submission=false`; still no `declared_by`, no external submission.
- Closure requires reason, authorized actor, valid prior states (`escalated|decision_boundary|notified` -> `closed`), audit + event. `declared_over` remains distinct from legal declaration (no declaration fields set).

## Root causes / rationale (Wave03 gaps addressed)
- Wave03 `PublicHealthService` had no workflow state machine, no validation schema beyond `hasattr` filtering, no lab linkage, no duplicate detection, no transition audit/outbox-driven workflow events, no policy/provenance gates, no declaration boundary governance.
- Wave04 adds a canonical-composition workflow layer on top of existing service + canonical primitives, with strict allowlists, injected policy/provenance, injected dedupe repo, and explicit legal/declaration boundaries.

## Test commands, exits, counts, warnings (executed, strict closure correction)
1. `cd /home/samertts/workspace/projects/gula-integration && PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/wave04_public_health -q`
- Exit: 0
- Evidence: `/tmp/opencode/wave04_c/pytest_wave04_public_health_final.txt`
- Result: `14 passed, 1 warning` (Starlette/FastAPI TestClient deprecation from transitive deps; no skips/xfails)

2. `cd /home/samertts/workspace/projects/gula-integration && PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/wave03_functional/test_public_health.py -q`
- Exit: 0
- Evidence: `/tmp/opencode/wave04_c/pytest_wave03_public_health_final.txt`
- Result: `1 passed, 1 warning` (unchanged)

3. Ruff (owned files, including `conftest.py`):
- Command: `cd /home/samertts/workspace/projects/gula-integration && /home/samertts/.cache/gula-int-py312/bin/ruff check backend/app/public_health/application/wave04_workflow.py backend/app/public_health/application/wave04_lab_contract.py backend/tests/wave04_public_health/__init__.py backend/tests/wave04_public_health/support.py backend/tests/wave04_public_health/test_surveillance_workflow.py backend/tests/wave04_public_health/test_declaration_boundary.py backend/tests/wave04_public_health/conftest.py`
- Exit: 0 (`All checks passed!`)
- Evidence: `/tmp/opencode/wave04_c/ruff_wave04_owned_final.txt` (final clean output; replaces prior auto-fix notes)

4. Pre-commit on exactly the nine owned files:
- Command: `cd /home/samertts/workspace/projects/gula-integration && pre-commit run --files backend/app/public_health/application/wave04_workflow.py backend/app/public_health/application/wave04_lab_contract.py backend/tests/wave04_public_health/__init__.py backend/tests/wave04_public_health/support.py backend/tests/wave04_public_health/test_surveillance_workflow.py backend/tests/wave04_public_health/test_declaration_boundary.py backend/tests/wave04_public_health/conftest.py docs/integration/WAVE04_C_PUBLIC_HEALTH_WORKFLOW_2026_11_29.md docs/integration/WAVE04_C_APPROVAL_REQUESTS_2026_11_29.md`
- Final rerun exit: 0; all hooks passed or skipped as configured.
- Evidence: `/tmp/opencode/wave04_c/precommit_owned_final.log`. The first pass exited 1 only because `end-of-file-fixer` normalized the two owned docs; the final rerun after those auto-fixes exited 0. One pre-existing configuration deprecation warning remains (`forbid-edit-existing-migrations` stage name), unmodified by this workstream.

## Evidence artifact paths and hashes (under /tmp/opencode/wave04_c)
- `/tmp/opencode/wave04_c/pytest_wave04_public_health_final.txt`
- `/tmp/opencode/wave04_c/pytest_wave03_public_health_final.txt`
- `/tmp/opencode/wave04_c/ruff_wave04_owned_final.txt`
- `/tmp/opencode/wave04_c/hashes_final.txt` (SHA-256 of owned files listed below + full SHA-256 of protected samples)

Owned file SHA-256 (from `/tmp/opencode/wave04_c/hashes_final.txt`):
- `backend/app/public_health/application/wave04_workflow.py`: `42d3d99c91689b31d2bf538608690c5edb069b0d9a284ce0de9d9bf037cef4ec`
- `backend/app/public_health/application/wave04_lab_contract.py`: `2bf9ed88a5f7d1f3b4a0d7dd1b2dcf11b4c714cd347fc13986e047c5d400d3ca`
- `backend/tests/wave04_public_health/__init__.py`: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
- `backend/tests/wave04_public_health/support.py`: `4df3a521d1d68436504b96865e0f469bf4c0b3beab289f2b41fc770cf1ccc09b`
- `backend/tests/wave04_public_health/test_surveillance_workflow.py`: `778cd41de721b2d31e93c5e0b6c1748fcdf26ba124f54f63a00bb6fe124b06cf`
- `backend/tests/wave04_public_health/test_declaration_boundary.py`: `94f71a9c603b8119f6e57c6d601fa957b0565d934154787f3dfde3fa7710853b`
- `backend/tests/wave04_public_health/conftest.py`: `a672f5d0b1afc2d4c72f7fc50345a5f0478219a68b892a898d9d8b4287f781ee`
- `docs/integration/WAVE04_C_PUBLIC_HEALTH_WORKFLOW_2026_11_29.md`: recorded in `/tmp/opencode/wave04_c/hashes_final.txt` after final write (self-referential literal intentionally omitted)
- `docs/integration/WAVE04_C_APPROVAL_REQUESTS_2026_11_29.md`: `4063e2012512ffab8b4b33837c8361b1720da32df14c3b38c58b21c4ca8799a9`

Protected sample SHA-256 (full; unchanged):
- `backend/app/public_health/application/service.py`: `0541baef0f78bcbae8c8df39ab24da308fda9e7cca25ce05c3402591affcb285`
- `backend/tests/wave03_functional/test_public_health.py`: `5d322b3c0f8f05bfc9acfcb9b6a340f89a59eb9b43b25a6e0dfb273cf47a758d`
- `backend/tests/wave03_functional/support.py`: `21f645fad9e281d9a70c3268b7a3cac8d1a983674dcb1c1da7cc74fd848a7a7d`
- `backend/app/public_health/domain/enums.py`: `3b35b868f674536b977c36be92f58d2ff99aa1a2e533955626b5c5131f09c1d2`
- `backend/app/public_health/infrastructure/models.py`: `135f13de7a3dfd602984ce1e95a9457a6f36e1919cef7e56a23f721dd0e7dee5`

## Status matrix (only allowed terms)
- Wave04 workflow state machine (core transitions): TESTED
- Event-based + indicator-based ingestion with injected provenance policy: TESTED
- Lab result linkage + provenance contract (v1): TESTED
- Duplicate signal detection (deterministic, injected repo): TESTED
- Negative validations (unknown fields/status/transition, unauthorized actor, cross-tenant, missing policy, automation declaration attempt): TESTED
- Indicator deterministic gate (threshold exceeded / within baseline / invalid/missing baseline): TESTED
- Audit emission via injected adapter + assertions (no silent suppression in tested path): TESTED (test-adapter semantics; labeled honestly)
- Notification dedupe + attempt accounting (no second dispatch on same dedupe_key): TESTED
- Investigation/contact workflows (role-authorized, synthetic): PARTIALLY VERIFIED (transitions covered; dedicated contact entity workflow not implemented)
- Declaration boundary governance (no declared_by, no external submission, approval object required): TESTED (boundary behavior) / NOT APPROVED for any legal declaration action
- Official declaration creation / legal authority binding: NOT APPROVED
- Government/MoH external submission/delivery: BLOCKED (not implemented; no external calls)
- Real PHI/real identifiers/external delivery/network calls: NOT IMPLEMENTED by design (enforced in scope/tests)
- Gate/release/certification decision: NOT APPROVED / HOLD

## Residuals
- No integration with real MoH connector/external delivery (intentionally not wired).
- No persistent workflow store beyond in-memory records in this slice (by design).
- Contact tracing/investigation domain objects not expanded beyond transition-level workflow.
- Audit assertions use `Wave04AuditWriter` adapter (test harness) rather than asserting rows in the full `audit_service` DB chain for this slice; labeled honestly above.
- Pre-commit was run on exactly the nine owned files after final edits; the final rerun exited 0 after two owned docs were normalized by `end-of-file-fixer`.

## HOLD / No gate / No legal declaration
- HOLD: Wave04C correction applied to owned files only; no gate awarded.
- No legal outbreak declaration was made; `declared_by` not written by automation; declaration remains NOT APPROVED without named legal authority + approval object and external legal process.
