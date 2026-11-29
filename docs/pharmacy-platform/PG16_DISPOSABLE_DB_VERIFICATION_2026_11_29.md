# Disposable PostgreSQL 16 Verification — 2026-11-29

**Mission:** `GULA-MASTER-EXECUTION-2026-001`
**Branch:** `execution/gula-master-security-and-parity-20261129`
**Release posture:** `HOLD`; no gate closure, no certification, no production-readiness claim.

## 1. Scope and environment

This workstream provisioned a **disposable, offline** PostgreSQL 16 container solely for migration/parity verification. No production or shared database was contacted, no repository migration/schema file was edited, and no workflow/manifest/gate file was changed.

| Item | Verified value |
|---|---|
| Image | cached `postgres:16`, `sha256:a026aff735540e…`, `PG_VERSION=16.16-1.pgdg13+1` |
| Provisioning | `docker run --pull never --rm -d --name gula_dbdrift_verify_20261129 -e POSTGRES_PASSWORD=parity_only -e POSTGRES_DB=gula_parity_verify -p 127.0.0.1:55435:5432 postgres:16` |
| Server | `PostgreSQL 16.16 (Debian 16.16-1.pgdg13+1)` |
| Databases | `gula_parity_verify`, `gula_parity_fresh_verify`, `gula_parity_cycle_verify` |
| Preconditions | container name absent; port 55435 free; `--pull never` prevented network pulls |
| Migrations used | working-tree revisions, including the two pre-existing uncommitted repairs to `20260716_0003` and `20260815_0023` and the untracked `20261119_0003` head |

Redis was unavailable during Alembic startup; the application logged degraded in-memory mode. This affected no DDL result and is recorded as an environment condition, not a pass.

## 2. Migration chain and fresh/upgraded schema parity

| Check | Exact command (abridged common `env`: `PGPASSWORD=parity_only`, `PYTHONPATH=.:backend` plus `ENVIRONMENT=development`, `REFRESH_TOKEN_SECRET=dummy-drift-002-secret`, `AUDIT_ANCHOR_KEY=dummy`, `REDIS_URL=redis://localhost:6379/0`, `BASE_URL=https://localhost`, `ALLOWED_ORIGINS=http://localhost`, `DATABASE_URL=postgresql://postgres:parity_only@127.0.0.1:55435/<db>`) | Result |
|---|---|---|
| Migration heads | `python -m alembic heads` | `20261119_0003 (head)`, exit 0 |
| Historical upgrade | `python -m alembic upgrade head` on `gula_parity_verify` | exit 0; **111** `Running upgrade` steps through all branches/merges to head |
| Second fresh upgrade | `createdb gula_parity_fresh_verify`; `python -m alembic upgrade head` | exit 0; **111** upgrade steps; `alembic current` = `20261119_0003 (head)` |
| Parity auditor, upgraded DB | `python scripts/parity_audit_dbdrift002.py --output-dir /tmp/opencode/db_verify/parity_upgrade` | exit 0; `tables: 27`, `diff_tables: 27`, `missing_in_db: []`, `extra_pharmacy_in_db: []` |
| Parity auditor, fresh DB | same with `parity_fresh` output dir | exit 0; identical 27-table result |
| Raw schema diff | `docker exec … pg_dump --schema-only --no-owner --no-privileges` on both DBs, then `diff -u` | exit 1 with only pg_dump's random `\restrict`/`\unrestrict` tokens (18 diff lines) |
| Normalized schema diff | same dumps after removing `\restrict`/`\unrestrict` lines | **exit 0, 0 diff lines**; both dumps 52,554 lines |
| Legacy sequence drift | `grep -c pharmacy_drug_catalog_id_seq` on both normalized dumps | `0` in both; the previously documented `nextval('pharmacy_drug_catalog_id_seq')` fresh-vs-upgrade residue is absent with these working-tree repairs |

## 3. Rollback, re-upgrade, and data preservation

| Check | Command | Result |
|---|---|---|
| Full upgrade | `alembic upgrade head` on `gula_parity_cycle_verify` | exit 0 |
| Full downgrade | `alembic downgrade base` | exit 0; **111** `Running downgrade` steps ending at base |
| Re-upgrade | `alembic upgrade head` | exit 0; `alembic current` = `20261119_0003 (head)` |
| Synthetic data insertion | `insert into audit_logs (action, resource_type, details) values ('DB_VERIFY_SYNTHETIC','parity','cycle-preservation-test')` | id `1`, `INSERT 0 1`; no real PHI |
| Intermediate downgrade | `alembic downgrade 20261118_0001` | exit 0; synthetic row count still `1` |
| Re-upgrade with data | `alembic upgrade head` | exit 0; row verified as `1|DB_VERIFY_SYNTHETIC|cycle-preservation-test` |

No partial downgrade was used: the accepted policy remains full downgrade/re-upgrade or snapshot restore.

## 4. Live Inspector classification

An independent read-only harness at `/tmp/opencode/db_verify/live_inspector_check.py` used SQLAlchemy `inspect()` against `gula_parity_verify`; it performs no DDL/DML and does not alter the repository's baseline-pinned Inspector test.

| Item | Result |
|---|---|
| Tables | **497** |
| `pharmacy_*` tables | **27** |
| Foreign keys read | **1,068** |
| Classifications | `RESOLVED_INTERNAL_FK: 1068`; no unresolved, external or invalid FKs |
| Harness exit | 0 |

A first run without normalization classified all 1,068 FKs as `INVALID_FK_DEFINITION`. Cause: `classify_orm_fk_dict()` expects the canonical auditor keys `column` and `referred_column`, while SQLAlchemy Inspector returns `constrained_columns` and `referred_columns` lists. The harness normalized the first element of each list before classification. **This shape mismatch is a real live-classification gap** (DB-DRIFT-007/008/010/011/012): the pure-helper tests do not currently exercise Inspector-shaped input.

## 5. Not verified / open

- The repository test `backend/tests/test_parity_inspector_integration_db.py` intentionally refuses any URL other than its hardcoded `127.0.0.1:55434/gula_parity`; it was **not** modified or substituted, and remains BLOCKED/SKIPPED in this environment.
- `backend/tests/test_parity_audit_subprocess.py` likewise remains `SKIPPED`/BLOCKED for the same hardcoded baseline; the disposable DB was not silently substituted.
- MyPy remains blocked by the missing `sqlalchemy.ext.mypy` plugin; no config was weakened.
- Global NR-012 sequence/default/orphan checks, existing-database rehearsal (`MIG-EXISTING`), production data, concurrent writes, and partial-downgrade rollback are not established by this run.
- The migration repairs used here are pre-existing uncommitted user work. This evidence does not commit, certify, or assert ownership of them.
- No gate was awarded; `HOLD` is unchanged.

## 6. Cleanup

Cleanup executed: `docker rm -f gula_dbdrift_verify_20261129` → printed `gula_dbdrift_verify_20261129`, exit `0`. Follow-up `docker ps -a --filter name='^/gula_dbdrift_verify_20261129$'` returned no rows. `--rm` would also have removed it on stop. No other container, database, port or production asset was modified.
