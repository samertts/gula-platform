# GULA LIS Stable Pilot 1.0 — Readiness Assessment

**Date:** 2026-12-14
**Baseline:** `main` at `2be02b3a`
**Work branch:** `execution/gula-stable-pilot-1.0-recovery` at
`/home/samertts/workspace/projects/gula-pilot1` (isolated worktree, changes uncommitted)
**Status:** pilot candidate assessed locally. **No PR was opened, nothing was merged, and
nothing was deployed.** This document is not a certification and does not claim
production readiness.

No reviewer outside the executing agent examined these results. Independent
review was unavailable and is not claimed.

---

## 1. What was assessed

One operational laboratory on the multi-lab architecture, the full laboratory
workflow through the HTTP API, tenant/facility isolation, audit integrity,
backup/restore, dependency-failure behaviour, and measured latency on the
reference host. The authoritative stack was used throughout:

| Layer | Component |
| --- | --- |
| API | `backend/app/` (FastAPI, single service) |
| Database | PostgreSQL 17.10 (disposable container `pilot1-postgres`) |
| Cache/queue | Redis 7 (`pilot1-redis`), required for login and rate limits |
| Frontend | `frontend-v3/` (React + Vite, Node 24) |
| Packaging | `docker-compose.yml`, `backend/Dockerfile`, `frontend-v3/Dockerfile` |
| Contract | OpenAPI emitted by the running API |

No second backend, second frontend, or additional microservice was introduced.

### Reference environment

| Item | Value |
| --- | --- |
| CPU | 2 vCPU |
| RAM | 3.8 GiB |
| Kernel | `6.6.87.2-microsoft-standard-WSL2` |
| Docker | 29.1.3 (`overlay2`) |
| Python | 3.12.13 |
| Node / npm | 24.18.0 / 11.16.0 |
| PostgreSQL server | 17.10 (Alpine container) |
| Backend process | `uvicorn app.main:app --workers 1`, `RUNTIME_MODE=api`, background tasks off |

All timings below were measured on this 2-core host against PostgreSQL 17; no
SQLite result is presented as PostgreSQL performance.

---

## 2. Verified

### 2.1 Deployment shape

- `docker compose config -q` exits 0.
- The disposable pilot stack (`pilot1-postgres`, `pilot1-redis`) reaches
  `healthy` and the API reaches `GET /health/ready` → `{"status":"ready"}`.
- Both images build with `DOCKER_BUILDKIT=0` on this host and pass a smoke test:
  - `gula-backend:pilot1-test` (477 MB) joins the pilot network, reports
    `healthy`, and `GET /health/ready` → 200 `{"status":"ready"}`.
  - `gula-frontend-v3:pilot1-test` (63.6 MB) serves the SPA index (200, root
    element present) and its hashed JS asset (200) and reports `healthy`.
  - With no reachable PostgreSQL the backend image stays **unready** and rejects
    traffic (`503 startup_in_progress`) instead of serving; the startup guard
    retries the database and then reports a 120 s validation timeout.
- `backend/Dockerfile` healthcheck now uses exec form (`CMD`). With the previous
  `CMD-SHELL` invocation the container did not report healthy while the API was
  serving traffic, so the image healthcheck could not be used as a gate.
- Compose pins `PORT=8000` for the API so the image default (`10000`, chosen for
  Railway) cannot disagree with the compose healthcheck.
- `frontend-v3/Dockerfile` now uses `node:24-alpine` with deterministic
  `npm ci`, and sets fetch retries/timeouts so a slow or rate-limited registry
  retries instead of failing the build with `EIDLETIMEOUT`.

### 2.2 Database and migrations

- Fresh database from zero: `alembic upgrade head` succeeds from a single head
  `20260909_0001`.
- Startup bootstrap failure on a fresh database is non-fatal and does not block
  serving; it is logged (national bootstrap seeds reference to a column absent
  from the current schema) and is listed under "Known defects".

### 2.3 Explicit, audited tenant provisioning (NIAM separation)

`scripts/provision_pilot_tenant.py` provisions the **laboratory-scoped**
operational tenant only:

- lab `GULA Pilot Lab` (`lab_id=1`, growth subscription, clinical capabilities),
- users `pilot-admin@example.org` (`lab_admin`), `pilot-reviewer@example.org`
  (`doctor`), `pilot-tech@example.org` (`technician`),
- isolation tenant `Isolation Lab` (`lab_id=2`) with its own admin.

It is idempotent, prints no secrets, and **cannot** grant NIAM control-plane
authority. NIAM privileges remain organization-scoped and must be granted
through the audited NIAM access APIs.

### 2.4 Full laboratory workflow (HTTP acceptance)

`scripts/pilot_e2e_acceptance.py` → **29/29 passed** on the final code state,
and again after the formatting/log-hygiene fixes (audit chain 144 entries,
`a84d4614…`).
It runs against the live API and PostgreSQL, using synthetic (non-PHI) data.

Covered:

| Area | Assertion |
| --- | --- |
| Authentication | admin/technician/doctor login, role and lab context |
| Registry | patient registration with generated `health_id`, gender normalisation, health-ID search |
| Orders/results | technician creates order, enters results, order completes |
| Review gate | public JSON **and** PDF blocked (403) before validation |
| Authorization | technician denied validation, verification, and staff administration |
| Unauthenticated | order read → 401 |
| Approval | admin validation → `status=validated`, `locked=true` |
| Results workspace | `GET /test-results` returns the order's rows |
| Public issuance | result token returns patient full name and tests |
| Public audit | public view is audited (`total_views` increments) |
| PDF | 33 KB `application/pdf`, content text and Arabic presentation forms verified |
| Assignment | order assigned to doctor (`doctor_user_id`) |
| Doctor scope | doctor sees assigned order; denied unassigned order (404); verifies result |
| Critical values | critical result raises an alert, alert appears in workspace |
| Isolation | cross-lab patient and order reads → 404 |
| Capability link | public token grants access independent of lab session |
| Statistics | summary counts derive from the real database |

Evidence: `pilot1_evidence/e2e_summary.json`, `pilot1_evidence/e2e_run.log`.

### 2.5 Security and data integrity controls

- Public result/PDF issuance is **fail-closed**: only orders with
  `status == "validated"` are issued.
- Doctors are scoped to orders where `LabOrder.doctor_user_id == current_user.id`;
  other lab roles are scoped to `lab_id`.
- Cross-tenant reads return 404, not 403 (no existence oracle).
- Rate limits are enforced server-side per user and per public IP.
- Redis outage fails **closed** with HTTP 503 rather than bypassing the limiter.
- No secret is committed, printed, or written to evidence; credentials live in a
  mode-600 file outside the repository.

### 2.6 Audit chain integrity (including a concurrency defect that was found and fixed)

The audit log is a SHA-256 hash chain. Verification uses
`scripts/audit_verifier.py`, which reuses `verify_audit_chain` and imports every
model package before querying.

**Defect found during load probing:** appending reserved the serial id, then read
the previous chain hash, with no serialization. Under 12-way concurrency this
forked the chain: 21 of 100 entries (ids 61–97) linked to the wrong predecessor,
and verification correctly reported `status: tampered` even though nothing had
been tampered with. The chain is a legal artifact; a false "tampered" verdict is
itself a pilot blocker.

**Fix:** `log_action` now takes a transaction-scoped PostgreSQL advisory lock
(`pg_advisory_xact_lock(0x47554C41)`) *before* reserving the id, so id
reservation, previous-hash read, hash computation and insert share one order and
the lock releases at commit/rollback. Non-PostgreSQL dialects are unchanged.
Regression test: `backend/tests/test_audit_chain_append_order.py` pins lock →
`nextval` → previous-hash ordering and asserts SQLite takes no PostgreSQL lock.

Post-fix results (fresh database, sequential E2E then 40-request × 8-concurrency load):

| Checkpoint | Entries | Result | Terminal hash |
| --- | --- | --- | --- |
| After E2E | 37 | intact | `0e1b6b80…` |
| After concurrent load | 66 | intact | `22550ef9…` |
| Restored copy of that backup | 66 | intact, byte-identical | `22550ef9…` |
| After second E2E run | 86 | intact | `c9295a04…` |
| Final state after PDF/image probes | 92 | intact | `6aae340a…` |
| After E2E re-runs on the final commit (formatting + log hygiene) | 144 | intact | `a84d4614…` |

### 2.7 Backup, restore and audit after restore

- `pg_dump` (17.10) → gzip, 148,355 bytes, SHA-256
  `82b33daf0c79ab880c76d75cab73d4917aac463aa5011548a83aa60eddde3be8`.
- Restore into a disposable database `labdb_restore_check`: exit 0 in **55.9 s**
  (148 KB dump piped as `gunzip | docker exec psql`).
- Row counts identical before/after: `patients=1`, `lab_orders=3`,
  `lab_results=4`, `audit_logs=66`.
- `verify_audit_chain` on the restored database: `intact`, 66 entries, terminal
  hash identical to the source.
- Evidence: `pilot1_evidence/backup_restore_evidence.json`, `.sql.gz`,
  `.sql.gz.sha256`.

**Pilot RPO/RTO (pilot-scoped, not the national DR targets):**

| Objective | Pilot target | Measured / basis |
| --- | --- | --- |
| RPO | ≤ 24 h (one nightly `pg_dump`; no WAL archiving) | Data loss window equals the interval since the last dump; no continuous archiving is configured or claimed |
| RTO (single pilot lab) | ≤ 1 h | Logical restore of the current 148 KB dump took 55.9 s; service start adds seconds. Larger datasets scale roughly with dump size and host I/O and were not measured |

The higher national targets (RPO ≤ 5 min / RTO ≤ 15–60 min) in
`docs/sovereign/phase17-operational-infrastructure/01-dr-readiness.md` require
streaming replication and WAL archiving. Those are **not** implemented or
verified here and must not be inferred from this pilot exercise.

### 2.8 Dependency failure and recovery

| Scenario | Observed | After restart |
| --- | --- | --- |
| Redis stopped | `POST /login` → 503 `{"detail":"Service temporarily unavailable.","detail_ar":"…"}` | `/health/ready` → 200 |
| PostgreSQL stopped | `GET /health/ready` → 503 `{"status":"not_ready","reason":"database_unavailable"}` | `/health/ready` → 200 `{"status":"ready"}` |

Both fail closed. No request was served from stale cache in the failure window.

### 2.9 Measured latency and throughput

Probe: `scripts/pilot_load_probe.py`, 40 requests per scenario at 8-way
concurrency (public endpoints 20 and 8 requests at 4-way), 61 s pause between
scenarios so route-level minute limits measure latency instead of the limiter.
No 429s occurred in this run.

| Scenario | ok | mean | p50 | p95 | p99 | max |
| --- | --- | --- | --- | --- | --- | --- |
| `GET /health/ready` | 40/40 | 154 ms | 139 ms | 249 ms | 368 ms | 368 ms |
| `GET /patients?search=` | 40/40 | 226 ms | 203 ms | 420 ms | 472 ms | 472 ms |
| `GET /orders?limit=10` | 40/40 | 257 ms | 200 ms | 530 ms | 623 ms | 623 ms |
| `GET /test-results?limit=10` | 40/40 | 251 ms | 210 ms | 603 ms | 649 ms | 649 ms |
| `GET /stats/summary` | 40/40 | 299 ms | 245 ms | 554 ms | 565 ms | 565 ms |
| `GET /alerts?hours=24` | 40/40 | 440 ms | 205 ms | 1263 ms | 1548 ms | 1548 ms |
| `GET /r/{token}` (public) | 20/20 | 257 ms | 115 ms | 869 ms | 896 ms | 896 ms |
| `GET /r/{token}/pdf` (public) | 8/8 | 657 ms | 745 ms | 919 ms | 919 ms | 919 ms |

Serial PDF probe on an idle host (5 requests, 7 s apart, respecting the 10/min
limit): 52 ms / 99 ms / 57 ms / 72 ms / 56 ms → p50 57 ms, p95 94 ms,
max 99 ms. PDF size stable at 33,652 bytes. (An earlier probe taken while the
host was also running an image build and a Redis restart showed 74–954 ms; the
idle-host numbers are the representative ones.)

These numbers describe a 2-core reference host with one API worker and a small
synthetic dataset. They are not a capacity plan for production.

Resource use during the probes (steady state, idle apart from the load):

| Component | Observed |
| --- | --- |
| API process (1 worker) | ~456 MiB RSS / ~772 MiB virtual |
| `pilot1-postgres` container | ~60 MiB RAM, 0% CPU idle |
| `pilot1-redis` container | ~6 MiB RAM |
| Database size | 40 MB (dev container limit 896 MiB) |

### 2.10 Rate-limit scoping fix

Public JSON view, PDF download and history lookup previously shared one
per-IP bucket, so a patient refreshing the JSON view could lock themselves out
of the PDF. Each public surface now has its own scope
(`result-json` / `result-pdf` / `result-history`) while keeping the reviewed
per-surface limits (30 / 10 / 5 per minute).

---

## 3. Partially verified

### 3.1 Frontend operational screens

- `npm ci` and `npm run build` (`tsc -b` + Vite) succeed on the host (Node 24).
- The two synthetic workspaces (`LabOperationsWorkspacePage`,
  `PatientManagementWorkspacePage`) now render a safe-empty, explicitly gated
  surface in live sessions instead of fabricated patients/results. Demo data is
  only reachable in demo mode. This is a safety fix, not an operational UI.
- The live operational screens (patients/orders/results) are wired to the
  governed `/api/v1/clinical/*` gateway. That gateway requires a `NiamActor`
  session and the account → identity → assignment → facility chain, plus the
  `GULA_CLINICAL_GATEWAY_MODE` rollout allowlist. The pilot's legacy lab-scoped
  login cannot satisfy it, so those screens show their intended blocked state
  in the pilot. **The pilot is verified at the API level, not through a working
  browser UI.**
- Client-side read barriers deliberately block legacy `/patients` and
  `/lims/orders` REST reads.

### 3.2 Contract parity

- The live OpenAPI document (1,795 paths) contains all 14 workflow routes the
  acceptance script uses, each with the expected HTTP method
  (`pilot1_evidence/openapi_contract_check.json`).
- Three API-client methods have **no backend route** and are unused by pages:
  `GET /api/ai/export`, `GET /ehr/clinical-notes/search`,
  `GET /ehr/attachments/{id}/download`. They are confirmed absent from the
  OpenAPI document, so they are dead client surface today; they are recorded
  rather than silently removed.

### 3.3 Static analysis

- `scripts/quality_changed_files_gate.py` (Ruff 0.16.2): **PASS** — no per-file
  regression against the `main` baseline. The new pilot tooling is clean.
  Remaining diagnostics are pre-existing in files that were already flagged at
  HEAD (Arabic-literal `RUF001/003`, `SIM102/108`, unused imports).
- `Ruff Format` (0.16.2) and `Prettier` (3.9.6) check changed files only. Both
  edited pages and several touched backend files were already unformatted at
  HEAD, so touching them failed the check regardless of the change. A
  formatting-only commit applies the repository formatters to exactly those
  files; unrelated files are untouched and no logic changed (verified by
  `tsc -b`, the frontend build, and `py_compile`).
- MyPy 2.3.0 cannot run repo-wide (internal error on the full import graph).
  The changed-files gate reports no MyPy regression; the new provisioning
  script is fully annotated.

---

## 4. Not verified

- No browser-driven end-to-end test of the live operational UI (blocked by the
  NIAM gateway requirement, see 3.1).
- No independent reviewer or second environment reproduced these results.
- No production-scale dataset, multi-worker deployment, or multi-node database
  was measured. All latency numbers are single-worker, 2-core, synthetic data.
- No CI run of the changed branch: the work is uncommitted, and no PR exists.
- NIAM control-plane administration from a browser: the control plane has no
  supported provisioning path for `master_admin`/`ministry_admin`, and legacy
  superusers receive 403 by design.
- WAL archiving / point-in-time recovery was not exercised; only logical
  `pg_dump` restore.
- No penetration test or external scan was performed on this branch.

---

## 5. Blocked (needs owner decision)

1. **Merge / PR / deployment.** No branch was pushed and no PR was opened.
   Merging and deploying require explicit owner approval.
2. **Production secrets and deployment credentials.**
3. **NIAM provisioning policy** for control-plane roles and the canonical
   clinical gateway allowlist — a policy decision, not a code fix.
4. **Schema/migration workstreams** (`W1-*`, `NR-011`, `P2-01`) that need
   database sign-off. Per-user maker-checker likely needs an `entered_by`
   schema change.
5. **Unsafe clinical offline sync** remains disabled: `apply_batch` has no HTTP
   route caller and must stay that way until server-authoritative timestamps,
   idempotency and conflict handling are designed and approved.

---

## 6. Known defects and limitations

| Item | Impact | State |
| --- | --- | --- |
| Audit chain forked under concurrency | False `tampered` verdict on a legal artifact | **Fixed** (advisory lock + regression test), verified intact under load |
| National bootstrap seeds fail on fresh DB (`organizations.org_id`) | Logged error, startup continues, no seed data | Open (pre-existing, non-blocking for pilot) |
| Startup log noise from bootstrap | Operational confusion | Open |
| Dead frontend API methods (3 routes) | Unused client surface | Recorded |
| `master_admin` / `ministry_admin` cannot be provisioned | NIAM control plane not administrable end-to-end | Blocked on policy |
| Live operational UI blocked by NIAM gateway | Pilot UI shows gated state, API is verified | Blocked on policy |
| Docker image build on this host | Registry downloads are slow/interrupted; BuildKit plugin is broken locally | **Verified** with `DOCKER_BUILDKIT=0`; both images built and smoke-tested; frontend `npm ci` hardened with retry/timeout flags |
| `Foundation Gate` / Pages workflows are red on `main` | Pre-existing repository state | Unrelated to this work |

---

## 7. Evidence index

Stored outside the repository at `/home/samertts/.venvs/pilot1_evidence`:

| File | Content |
| --- | --- |
| `e2e_summary.json`, `e2e_run.log` | 29-step acceptance run, final state |
| `load_probe.json`, `load_probe.log` | Latency/throughput measurement |
| `pdf_serial_probe.json` | Serial PDF timings under the 10/min limit |
| `pilot_result.pdf`, `.sha256`, `pilot_result_pdf_text.txt` | Issued PDF and extracted text |
| `pilot_backup_20261214T082615Z.sql.gz`, `.sha256` | Logical backup and checksum |
| `backup_restore_evidence.json` | Restore time, row counts, chain hash comparison |
| `docker_build_backend.log`, `docker_build_frontend.log` | Image build logs |
| `docker_image_smoke.json` | Backend/frontend image smoke test (health, readiness, fail-closed startup) |
| `openapi_contract_check.json` | Workflow route presence/method check against the live OpenAPI document |

Credentials are **not** in this evidence set; they live in a mode-600 file
outside the repository and were never printed.

---

## 8. Reproduce (high level)

```bash
# disposable services
docker run ... postgres:17-alpine   # pilot1-postgres, host port 55450
docker run ... redis:7-alpine       # pilot1-redis, host port 56379

# images (local buildx is broken on this host; force the legacy builder)
DOCKER_BUILDKIT=0 docker build -t gula-backend:pilot1-test -f backend/Dockerfile .
DOCKER_BUILDKIT=0 docker build -t gula-frontend-v3:pilot1-test -f frontend-v3/Dockerfile frontend-v3

# database
cd backend && DATABASE_URL=... alembic upgrade head

# tenant provisioning (lab-scoped only)
DATABASE_URL=... python scripts/provision_pilot_tenant.py \
  --lab-name "GULA Pilot Lab" --admin-email ... --admin-password ... \
  --reviewer-email ... --reviewer-password ... \
  --technician-email ... --technician-password ...

# API (one worker, from backend/)
DATABASE_URL=... REDIS_URL=... uvicorn app.main:app --host 127.0.0.1 --port 8000

# acceptance, load, integrity
PYTHONPATH="$PWD:$PWD/backend" python scripts/pilot_e2e_acceptance.py
PYTHONPATH="$PWD:$PWD/backend" python scripts/pilot_load_probe.py
DATABASE_URL=... PYTHONPATH="$PWD:$PWD/backend" python scripts/audit_verifier.py
```

---

## 9. Gate status

| Gate | Result |
| --- | --- |
| Lab workflow acceptance (API) | **29/29** |
| Tenant/facility isolation | **pass** (404 cross-lab) |
| Review/approval separation | **pass** |
| Fail-closed public issuance | **pass** |
| Audit chain integrity under concurrency | **pass** after fix |
| Backup + restore + chain after restore | **pass** |
| Redis/PostgreSQL failure behaviour | **pass** (fail closed, recovers) |
| Backend targeted regression suite | **83 passed** (6 files, incl. new audit-order test) |
| Ruff changed-files non-regression | **pass** (gate reports no per-file regression) |
| Ruff Format / Prettier on changed files | **pass** after a formatting-only commit on the touched files |
| Frontend typecheck/build | **pass** on host |
| Backend/frontend images | **pass** (built with `DOCKER_BUILDKIT=0`, smoke-tested) |
| Frontend live operational UI | **blocked** on NIAM gateway policy |
| Independent verification | **unavailable** |
| Merge / deploy | **not performed — awaiting owner approval** |
