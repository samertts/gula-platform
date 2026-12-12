# Wave 04 D — Migration Approval Request (Forward Revision after `20261119_0003`)

**Date:** 2026-11-29
**Repository:** `/home/samertts/workspace/projects/gula-integration`
**HEAD (context):** `7f87ba2bd419ee63f26aa01502ea6c9525bc026b`
**Requested approvers:** **Migration/Database owner + Program Director** (both required). **No approval is inferred.**

## Purpose
Request formal approval to plan/apply **one new forward Alembic revision after `20261119_0003`** (worktree/head context noted below) to address schema parity disposition outcomes from Wave 04 D analysis. This request is **documentation-only** in this workstream step; **no migration/schema/DDL/DB changes have been made**.

## Current graph facts (evidence-bound)
- Repo Alembic graph: **101 revisions**, one head **`20260908_0001`**, one root **`20250322_0000`**, **4 merges**, **0 `depends_on`**.
- Worktree graph (provided): **111 revisions**, one head **`20261119_0003`**, **1 root**, **4 merges**, **0 `depends_on`**, **no duplicates**.
- Key edges (provided): `20260819_0001` parents (`20260815_0023`,`507ea11c820a`); `20260908_0001` parents (`20260819_0004`,`20260820_0005`,`20260908_0002`).
- `20260815_0023` (committed): fails fresh PG16 with `DatatypeMismatch` on `pharmacy_drug_substitution_rules_original_drug_catalog_id_fkey`. Dirty working-tree repair passed disposable PG16 but remains **NOT_VERIFIED** for operational legacy integer IDs.

## Evidence inputs (do not collapse counts)
- **RUNTIME_DISPOSABLE_PG16 (authoritative runtime):** `/tmp/opencode/wave03_db/parity/SCHEMA_PARITY_REPORT.json` (summary `/tmp/opencode/wave03_db/parity_summary.json`). Reproduced runtime diffs include (non-exhaustive): **27** pharmacy tables all DIFF; missing ORM cols **216**; DB-only cols **218**; type mismatches **88**; nullability mismatches **13**; default mismatches **116**; PK mismatch **0**; ORM FK unresolved **8** (notes `MISSING_DATABASE_FK=16`, `UNRESOLVED_EXTERNAL_FK=8`, DB FK unresolved **0**); index-count mismatch tables **22**; unique-constraint diff tables **23**; check-constraint diff tables **4** (`pharmacy_drug_substitution_requests`, `pharmacy_drug_substitution_rules`, `pharmacy_sale_lines`, `pharmacy_sales`).
- **STATIC_SOURCE_BASELINE:** `docs/pharmacy-platform/DB_DRIFT_FORENSIC_REPORT.md` (prior static baseline counts **104 type / 35 FK / 33 default** in that snapshot/method) — **different method/snapshot; do not merge with runtime counts.**
- **HEURISTIC_CLASSIFICATION:** `docs/pharmacy-platform/DB_DRIFT_016_PARITY_DIFFERENCE_ANALYSIS.json` — heuristic per-table classification, **not per-column authority.**
- **Stale copy warning:** `docs/pharmacy-platform/SCHEMA_PARITY_REPORT.json` is **stale/incomplete** (missing required runtime diff keys / unstable default reprs in that copy) and must **not** be treated as current parity authority.
## Explicit approval requests (checklist)
Approvers must explicitly approve or reject each item. **Silence is not approval.**

1. **New forward revision after `20261119_0003` (scope-bounded)**
   - Approve creation of a new Alembic revision **only after** `20261119_0003` (exact parent to be confirmed at implementation time against the live graph), limited to **documented, reviewed parity dispositions** from Wave 04 D.
   - **Not approved by default.**

2. **NR-012 legacy default/sequence decision (explicit)**
   - Decide and record approval for the NR-012 legacy default/sequence handling strategy (as referenced in Wave 04 D artifacts). Any change touching defaults/sequences requires explicit sign-off in this decision record.
   - **Not approved by default.**

3. **DB-DRIFT-001 scope (explicit)**
   - Approve the bounded scope for DB-DRIFT-001 remediation work tied to this request (what is in/out).
   - **Not approved by default.**

4. **Baseline pin provisioning OR explicit pin-change authorization**
   - Either (a) provision/authorize use of the required baseline pins for validation (`127.0.0.1:55434` referenced by protected tests context) **or** (b) provide explicit written authorization to change those pinned assumptions (protected tests must not be edited).
   - Current loopback probes noted in constraints: **55434/55435/55440 refused connections** (environment state) — provisioning/authorization required before any validation that depends on them.
   - **Not approved by default.**

5. **MyPy tooling approval**
   - Approve any MyPy/tooling changes required to validate migration-adjacent Python changes (if any) under project policy.
   - **Not approved by default.**

## Protected files note (F6)
- Protected files listed in Wave 04 D analysis were verified unchanged by SHA-256 in-session; review noted **three untracked files absent from a prior baseline manifest** — this approval request references the in-session hash verification and that baseline-gap caveat.

## Constraints reaffirmed (must hold)
- **No dirty historical migration may be rewritten.** `20260815_0023` and related protected/dirty history are out of scope for rewrite.
- **No DB/schema/DDL/DML changes** performed under this request document.
- No connection to production/shared systems; disposable/approved local validation only if later separately approved.
- Protected files listed in Wave 04 D analysis must remain untouched unless a separate approved change request covers them.

## What this request does NOT grant
- No permission to apply migrations to any database.
- No permission to edit protected migrations/tests/scripts listed above.
- No gate, no production claim, no “verified in production.”

## Sign-off
- [ ] Migration/Database owner: ____________________ Date: __________
- [ ] Program Director: _____________________________ Date: __________

**Recorded decision (fill after review):** (approved / rejected / deferred) with rationale and links to reviewed artifacts (`WAVE04_D_SCHEMA_DISPOSITION_ANALYSIS_2026_11_29.md`, `/tmp/opencode/wave04_d/disposition.json`).
