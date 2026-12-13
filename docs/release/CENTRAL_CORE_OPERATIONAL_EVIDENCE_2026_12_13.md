# Central-Core Operational Evidence — 2026-12-13

**Baseline commit:** `553276ad95c3b21e7d9d355d9c1e33cfd2f3643a` (`main`, after PR #341 and PR #342)
**Scope:** identity/auth, tenant isolation, audit persistence, health, migrations, backup/restore
**Status:** evidence recorded. This is **not** a production-readiness certification and it does not deploy anything.

No reviewer outside the executing agent has examined these results. Independent
review is unavailable and is not claimed.

---

## 1. Automated tests

Environment: Python 3.12.13, `RUNTIME_MODE=test`, in-memory SQLite,
`FEATURE_BACKGROUND_TASKS=false`.

Suites: F-APP-003/F-APP-004 wiring, Wave 04 allowlists, `tests/identity`,
`wave03_functional`, `wave04_workstream_f`, parity analyzer, NIAM v2.

Result: **379 passed, 9 skipped, exit 0** in 93.4 s.

## 2. Migrations

`alembic upgrade head` → `downgrade -1` → `upgrade head` on an empty database,
from a single head.

| Server | Database | upgrade | downgrade | re-upgrade | current |
| --- | --- | --- | --- | --- | --- |
| PostgreSQL 17 | `gula_merge` | 0 | 0 | 0 | `20260909_0001 (head)` |
| PostgreSQL 16 | `gula_merge16` | 0 | 0 | 0 | `20260909_0001 (head)` |

## 3. Runtime health

API started with `uvicorn app.main:app` against the migrated PostgreSQL 17
database (`RUNTIME_MODE=api`, one worker).

| Endpoint | Status | Observed |
| --- | --- | --- |
| `/health` | 200 | basic liveness |
| `/health/live` | 200 | process alive |
| `/health/ready` | 200 | `{"status":"ready"}` |
| `/health/status` | 200 | database and Redis connected, circuits closed, `degraded_mode=false` |
| `/health/deep` | 200 | `grade: GREEN`, no issues, database latency 1.1 ms |
| `/metrics` | 401 | JSON dashboard requires authentication by design |
| `/metrics/prom` | 200 | Prometheus exposition, `gula_up 1` |

## 4. Audit persistence

Five synthetic (non-PHI) entries were written through
`app.services.audit_service.log_action`, then verified with
`verify_audit_chain`:

```json
{"status": "intact", "verified": true, "entries_checked": 5, "broken_entries": [],
 "last_verified_hash": "af6dd74434769e325f28c3c83afd256e5c59e99b29a322e602dcdb1d4eec0164"}
```

## 5. Backup and restore

- `scripts/backup.sh daily` produced a 132 KB dump and SHA-256 sidecar;
  `scripts/backup.sh verify` reported `VERIFY OK`.
- `scripts/restore-test.sh` (after the PR #342 fix) reported
  `RESTORE TEST RESULT: PASS`, restore time 17 s, 5 audit rows, 0 missing
  `chain_hash`, and wrote an HMAC-signed result.
- An independent restore into a second PostgreSQL 17 container was verified
  with `verify_audit_chain`: `status: intact`, 5 entries, terminal chain hash
  byte-identical to the source database.

The tamper-evident audit chain therefore survives backup and restore without
losing ordering or hashes.

## 6. Dependency audit

`pip-audit -r backend/requirements-lock.txt --strict` → **No known
vulnerabilities found**, exit 0.

## 7. Reproduce

From a checkout of the baseline commit:

```bash
# tests
RUNTIME_MODE=test ENV=test DATABASE_URL=sqlite:///:memory: \
FEATURE_BACKGROUND_TASKS=false PYTHONPATH="$PWD:$PWD/backend" \
python -m pytest -q backend/tests/identity backend/tests/wave03_functional \
  backend/tests/wave04_workstream_f backend/tests/test_niam_v2.py

# migrations (against a disposable database)
cd backend && DATABASE_URL=postgresql://... alembic upgrade head
DATABASE_URL=postgresql://... alembic downgrade -1
DATABASE_URL=postgresql://... alembic upgrade head

# backup and restore
BACKUP_DIR=/tmp/gula-backups PG_CONTAINER=<postgres-container> \
DB_NAME=<database> ./scripts/backup.sh daily
BACKUP_DIR=/tmp/gula-backups DB_NAME=<database> ./scripts/restore-test.sh
```

## 8. Known limitations

- Independent review is unavailable; this is direct agent verification only.
- `master_admin` / `ministry_admin` have no supported NIAM provisioning path:
  no role seeds and no role-creation API. Legacy superusers intentionally
  receive 403 until an operator provisions role, membership and assignment.
- `/metrics/prom` returns 503 in production when `METRICS_BEARER_TOKEN` is not
  configured. That is fail-closed and is not counted as a pass.
- `Foundation Gate` and `Deploy Jekyll with GitHub Pages dependencies
  preinstalled` are long-standing red workflows on `main`, unrelated to this
  evidence set.
- No deployment, release tag or production-readiness claim is made.
