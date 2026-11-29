# DB-DRIFT-012 — Deterministic FK classification matrix hardening

**Date:** 2026-11-29
**Mission:** `GULA-MASTER-EXECUTION-2026-001`
**Repo:** `gula-integration`, branch `integration/gula-unification-v1`, HEAD `2206654dc713ea2de8c564a3207dfe05fde23549` (unchanged).
**Governance:** `HOLD` unchanged. No commit, push, PR, migration, ORM/Alembic/DDL/DML change, operational database connection, deployment, external call, or release-gate change. All fixtures are synthetic.

## 1) Scope

A focused regression module was added for the canonical FK classification helpers in `scripts/parity_audit_core.py`. It closes the documented pure-helper coverage gap while explicitly **not** claiming the separate live-Inspector FK matrix gap is closed. DB-DRIFT-011 is a separate pre-existing workstream and is not modified by this report.

## 2) Files changed

| File | Change |
|---|---|
| `backend/tests/test_parity_fk_core_classification_matrix.py` | Added deterministic matrix tests for `classify_orm_fk_dict` and `classify_fk_comparison_notes` |

Referenced without modification: `scripts/parity_audit_core.py`, `backend/tests/test_parity_audit_core.py`, `backend/tests/test_parity_fk_classifications.py`, `backend/tests/test_parity_audit_subprocess.py`.

## 3) Coverage added

- `INVALID_FK_DEFINITION` for missing or empty `column`.
- `UNRESOLVED_EXTERNAL_FK` for missing `referred_table` or `referred_column`.
- `RESOLVED_INTERNAL_FK` when the target table is in the supplied internal set.
- `RESOLVED_EXTERNAL_FK` for targets outside the internal set and for an empty internal set.
- Preservation of all eight canonical classification values when a richer source already supplied one.
- Comparison notes for exact internal match, missing database FK, ORM/database referred-column mismatch, external FK, unresolved FK, invalid FK, preclassified `NOT_VERIFIED` fallback to `UNKNOWN`, and mixed internal/external context.
- Non-mutation guarantees for classifier input dictionaries.

## 4) Tests executed

Command:

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest \
  backend/tests/test_parity_fk_core_classification_matrix.py \
  backend/tests/test_parity_audit_core.py \
  backend/tests/test_parity_fk_classifications.py \
  backend/tests/test_parity_audit_subprocess.py -q
```

Historical result with a disposable local test database present: **50 passed, 1 warning in 8.16s, exit 0**. The single warning is the pre-existing `StarletteDeprecationWarning` from FastAPI test client imports.

After a server restart removed that disposable database, `backend/tests/test_parity_audit_subprocess.py::test_parity_audit_subprocess_smoke` fails with `psycopg.OperationalError: connection refused` for `127.0.0.1:55434`. The classification-matrix and core parity tests remain environment-independent; the subprocess smoke test is `NOT REPRODUCIBLE IN CURRENT ENVIRONMENT` and needs an authorized disposable test database before any release-gate use.

## 5) Lint executed

Command:

```bash
/home/samertts/.cache/gula-int-py312/bin/python -m ruff check \
  backend/tests/test_parity_fk_core_classification_matrix.py \
  backend/tests/test_parity_audit_core.py \
  backend/tests/test_parity_fk_classifications.py \
  backend/tests/test_parity_audit_subprocess.py \
  scripts/parity_audit_core.py
```

Result: **All checks passed!**

## 6) Status

| Item | Status | Evidence |
|---|---|---|
| Pure canonical FK classification matrix | `IMPLEMENTED / TESTED` | New module; 50-test run above |
| Existing classification preservation | `TESTED` | Parametrized test over all eight constants |
| Live Inspector FK integration matrix | `NOT VERIFIED` | No live fixture added; prior gap unchanged |
| MyPy | `NOT VERIFIED` | Not executed in this pass |
| Ruff for in-scope core/tests | `PASS` | Command above |
| Security/secret/dependency scans | `NOT VERIFIED` | Separate workstream in progress |
| Release gates / HOLD | `UNCHANGED` | No gate evidence altered |

## 7) Residual risk and next action

This module protects pure helper semantics only. It does not prove PostgreSQL Inspector behavior, migration parity, clinical rule behavior, tenant isolation, or production schema state. The next safe action is to reconcile dependency-security and CI findings from the parallel read-only investigations, then select the next isolated, test-backed remediation.
