# Wave 04 D — Schema Parity Disposition Analysis (2026-11-29)

## Scope and constraints (enforced)
- Repository: `/home/samertts/workspace/projects/gula-integration`
- HEAD: `7f87ba2bd419ee63f26aa01502ea6c9525bc026b`
- Real implementation, strictly scoped. **No migration/schema/DDL/DML changes. No DB connections. No Alembic execution. No git add/commit/reset/checkout/clean/stash. No network writes.**
- Protected files unchanged (verified by SHA-256 before/after analyzer runs):
  - `backend/migrations/versions/20260815_0023_drug_substitution.py`
  - `backend/migrations/versions/20260716_0003_pharmacy_platform.py`
  - `backend/tests/test_parity_inspector_integration_db.py`
  - `backend/tests/test_parity_audit_subprocess.py`
  - `scripts/parity_audit_dbdrift002.py`
- Python used: `/home/samertts/.cache/gula-int-py312/bin/python`
- Evidence (this run) written only under: `/tmp/opencode/wave04_d/`

## Method (offline)
- Analyzer: `scripts/parity_disposition_analyzer.py` (stdlib-only; imports `scripts/parity_audit_core.py` for FK/classification reuse patterns where applicable; **does not reimplement FK logic**).
- Inputs (labeled separately; counts never collapsed):
  1. **RUNTIME_DISPOSABLE_PG16 (authoritative runtime)**: `/tmp/opencode/wave03_db/parity/SCHEMA_PARITY_REPORT.json` (also summarized by `/tmp/opencode/wave03_db/parity_summary.json` context).
  2. **STATIC_SOURCE_BASELINE**: `docs/pharmacy-platform/DB_DRIFT_FORENSIC_REPORT.md` (different method/snapshot; prior static baseline counts such as 104 type / 35 FK / 33 default must not be merged with runtime).
  3. **HEURISTIC_CLASSIFICATION (not per-column authority)**: `docs/pharmacy-platform/DB_DRIFT_016_PARITY_DIFFERENCE_ANALYSIS.json`.
- Normalization: replaced Python memory-address reprs (`0x...`) in default-like unstable strings with stable token `<MEMADDR>` in analyzer outputs; index/constraint arrays sorted before comparison/aggregation where applicable.
- Stale/incomplete detection: analyzer flags `docs/pharmacy-platform/SCHEMA_PARITY_REPORT.json` as **stale/incomplete** (missing required runtime diff keys / incomplete shape for this workflow). It is **never overwritten**.

## Authoritative runtime counts (reproduced from RUNTIME_DISPOSABLE_PG16)
From `parity_summary.json` / runtime report aggregation (disposed PG16 snapshot context):
- Tables scanned (pharmacy): **27**; all statuses **DIFF** (27).
- Missing ORM columns (total): **216**
- DB-only columns (total): **218**
- Type mismatches (total): **88**
- Nullability mismatches (total): **13**
- Default mismatches (total): **116**
- PK mismatches: **0** (no tables listed)
- ORM FK unresolved (total): **8**
- DB FK unresolved (total): **0**
- FK note kinds: `MISSING_DATABASE_FK=16`, `UNRESOLVED_EXTERNAL_FK=8`
- Index-count mismatch tables: **22**
- Unique-constraint diff tables: **23** (per runtime summary list)
- Check-constraint diff tables: **4**: `pharmacy_drug_substitution_requests`, `pharmacy_drug_substitution_rules`, `pharmacy_sale_lines`, `pharmacy_sales`

## Stale source caveat (critical)
- **F3 (explicit):** The **authoritative runtime report** `/tmp/opencode/wave03_db/parity/SCHEMA_PARITY_REPORT.json` was also flagged in analysis as containing memory-address defaults (e.g. `0x...` reprs in ORM default fields) and is handled as **PARITY_REPORT_STALE_DEFAULT_REPRS** in detection; the analyzer normalizes these to `<MEMADDR>` for stable artifacts. Reproduced counts are unaffected by normalization. `docs/pharmacy-platform/SCHEMA_PARITY_REPORT.json` (repo copy) is **stale/incomplete** for Wave 04 D authority and must not be used as current parity truth.

## Disposition classifications (per group)
Unless proven by source, groups are labeled **Unresolved** (no invented clinical/legal authority).
| Group | Classification | Rationale (summary) | Sources |
|---|---|---|---|
| Runtime schema diffs (overall) | Unresolved | Evidence-backed counts from runtime snapshot; group intent/defect/legacy not proven by report alone. | RUNTIME_DISPOSABLE_PG16 |
| Type mismatches (88) | Unresolved | Observed in runtime; requires model/DB design authority. | RUNTIME_DISPOSABLE_PG16 |
| Default mismatches (116) | Unresolved | May involve legacy/server-default semantics; no explicit proof here. | RUNTIME_DISPOSABLE_PG16 |
| Nullability mismatches (13) | Unresolved | Requires domain/contract review. | RUNTIME_DISPOSABLE_PG16 |
| FK notes: UNRESOLVED_EXTERNAL_FK (8) | Unresolved | External/unresolved references require owner clarification. | RUNTIME_DISPOSABLE_PG16 |
| FK notes: MISSING_DATABASE_FK (16) | Unresolved | Could be defect or intentional omission; not proven here. | RUNTIME_DISPOSABLE_PG16 |
| Index-count mismatches (22 tables) | Unresolved | Needs migration/model intent review. | RUNTIME_DISPOSABLE_PG16 |
| Unique-constraint diffs (23 tables) | Unresolved | Needs intent review. | RUNTIME_DISPOSABLE_PG16 |
| Check-constraint diffs (4 tables) | Unresolved | Needs intent/defect review (`pharmacy_drug_substitution_requests`, `pharmacy_drug_substitution_rules`, `pharmacy_sale_lines`, `pharmacy_sales`). | RUNTIME_DISPOSABLE_PG16 |
| PK mismatches (0) | Unresolved (no runtime defect flagged) | Runtime shows no PK mismatch tables; disposition context only. | RUNTIME_DISPOSABLE_PG16 |

## Migration graph facts (from provided evidence)
- Repo HEAD context: `7f87ba2bd419ee63f26aa01502ea6c9525bc026b`
- Alembic graph (repo): 101 revisions, one head `20260908_0001`, one root `20250322_0000`, 4 merges, 0 `depends_on`.
- Worktree note (provided): 111 revisions, one head `20261119_0003`, 1 root, 4 merges, 0 `depends_on`; no duplicates.
- Key edges: `20260819_0001` parents (`20260815_0023`,`507ea11c820a`); `20260908_0001` parents (`20260819_0004`,`20260820_0005`,`20260908_0002`).
- `20260815_0023` (committed): fails fresh PG16 with `DatatypeMismatch` on `pharmacy_drug_substitution_rules_original_drug_catalog_id_fkey`. Dirty working-tree repair passed disposable PG16 but remains **NOT_VERIFIED** for operational legacy integer IDs.

## Commands run (exact) and exits
1. Analyzer generation:
   - Command:
     `PYTHONPATH=/home/samertts/workspace/projects/gula-integration /home/samertts/.cache/gula-int-py312/bin/python /home/samertts/workspace/projects/gula-integration/scripts/parity_disposition_analyzer.py --runtime-report /tmp/opencode/wave03_db/parity/SCHEMA_PARITY_REPORT.json --static-baseline-doc /home/samertts/workspace/projects/gula-integration/docs/pharmacy-platform/DB_DRIFT_FORENSIC_REPORT.md --heuristic-report /home/samertts/workspace/projects/gula-integration/docs/pharmacy-platform/DB_DRIFT_016_PARITY_DIFFERENCE_ANALYSIS.json --repo /home/samertts/workspace/projects/gula-integration --out-dir /tmp/opencode/wave04_d`
   - Exit: **0** (wrote `/tmp/opencode/wave04_d/disposition.json`, `/tmp/opencode/wave04_d/disposition.md`)

2. Focused tests:
   - Command:
     `PYTHONPATH=/home/samertts/workspace/projects/gula-integration /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_parity_disposition_analyzer.py -q`
   - Exit: **0** (6 passed, 1 warning)
3. Ruff (new Python files):
   - Command:
     `PYTHONPATH=/home/samertts/workspace/projects/gula-integration /home/samertts/.cache/gula-int-py312/bin/python -m ruff check scripts/parity_disposition_analyzer.py backend/tests/test_parity_disposition_analyzer.py`
   - Exit: **0** (All checks passed)

4. Protected files SHA-256 unchanged before/after analyzer runs: verified by test `test_protected_files_hashes_unchanged_before_after` (pass). Baseline hashes captured in this session:
   - `3b462c79c1474656e0cb82d81db7642afb7aa1f8c9ceed09e20a05a1dffeb61d  backend/migrations/versions/20260815_0023_drug_substitution.py`
   - `3ae6c22…6fc6e76  backend/migrations/versions/20260716_0003_pharmacy_platform.py`
   - `36ce3ce0986d7226061195bd5b9a25a358586fee9f3c3e5d583c150760b588b4  backend/tests/test_parity_inspector_integration_db.py`
   - `000d349…56ec724a  backend/tests/test_parity_audit_subprocess.py`
   - `e0aa249…422fb3  scripts/parity_audit_dbdrift002.py`

## Protected files — hashes and baseline-gap caveat (F6)
- Verified unchanged by SHA-256 in this session (before/after analyzer + test runs):
  - `3b462c79c1474656e0cb82d81db7642afb7aa1f8c9ceed09e20a05a1dffeb61d`  `backend/migrations/versions/20260815_0023_drug_substitution.py`
  - `3ae6c22cf41da52999a6634e365fed6c5d850e56bb64d7c7ce38c27416fc6e76`  `backend/migrations/versions/20260716_0003_pharmacy_platform.py`
  - `36ce3ce0986d7226061195bd5b9a25a358586fee9f3c3e5d583c150760b588b4`  `backend/tests/test_parity_inspector_integration_db.py`
  - `000d3493685f4a12f9cd3e505f027585aa28e19527f4393757f4233f56ec724a`  `backend/tests/test_parity_audit_subprocess.py`
  - `e0aa249c303d072a68ecfe3c586ef18a5085fb851dfa006d200925d17b422fb3`  `scripts/parity_audit_dbdrift002.py`
- **Baseline-gap caveat (F6):** Per review note, **three of these protected files are untracked and absent from the prior baseline manifest** in that context; this document records their **before/after hashes as verified in this worktree session** (unchanged). Treat this as an explicit gap record rather than implying a pre-existing manifest entry.

## Evidence artifact hashes (regenerated after host restart)

The original `/tmp/opencode/wave03_db/` and `/tmp/opencode/wave04_d/` evidence
roots were destroyed by an OpenCode host server restart. To avoid a false
claim, the current run rebuilds a **test fixture**, not a new database scan:
`/tmp/opencode/wave03_db/reconstruct_parity_report.py` reproduces the exact
reviewed Wave 03 disposition counts from this document and the focused analyzer
tests using synthetic column labels. It is explicitly labeled
`RECONSTRUCTED_FROM_COMMITTED_WAVE04_D_EVIDENCE_AFTER_TEMP_ROOT_LOSS`; it is not
original report bytes and is not a fresh PG16 observation. The committed
`docs/pharmacy-platform/SCHEMA_PARITY_REPORT.json` remains stale/incomplete and
was not overwritten.

Regenerated artifacts and current SHA-256 values:

| Artifact | SHA-256 |
|---|---|
| `/tmp/opencode/wave04_d/disposition.json` | `52f6259a2101630160a527016c969365463ea908b5e1b4f98c7694b28dc30146` |
| `/tmp/opencode/wave04_d/disposition.md` | `eded18964c84c218a26a5abb1ffde8ea713a9f5be0ab26f58f4725e5267e6af4` |
| `/tmp/opencode/wave03_db/parity/SCHEMA_PARITY_REPORT.json` (reconstructed fixture) | `eb461a9a15eac7adebfeeeaa19124d4ca02174be55fe8672555d9d8556875dec` |
| `/tmp/opencode/wave04_integration/pytest_de_final.log` | `c197e5a2e41d033808e634421400d3f7f08fb5da8beda29a126146edc3a0e225` |

Verified properties of the regenerated disposition: all 13
`counts_match_provided_context` flags are `true`; note-level FK classifier
consistency is `true` for both kinds and totals; the reconstructed runtime
fixture is detected as `PARITY_REPORT_STALE_DEFAULT_REPRS`; the repository copy
is detected as `PARITY_REPORT_INCOMPLETE`. Both are stale-detection facts, not
approvals. The `B108` script fixes (`tempfile.gettempdir()`) were rechecked with
Bandit `-ll -q` exit `0`, central Ruff exit `0`, and focused D/E pytest
`11 passed, 1 warning, exit 0`.

## Residuals / risks
- Dispositions are conservative (**mostly Unresolved**) by design; no clinical/legal intent inferred.
- Static baseline and heuristic artifacts are **not** per-column runtime authority; do not merge counts.
- The authoritative runtime fixture was reconstructed after temp-root loss; no new PG16 connection was made and no original byte-for-byte evidence is claimed.
- `20260815_0023` operational legacy integer-ID behavior remains **NOT_VERIFIED** beyond disposable PG16 repair notes.
- No production claim, no gate awarded.

## Status
**IMPLEMENTED / TESTED / PARTIALLY VERIFIED / BLOCKED (no approval)**
- Implementation: done (owned new files only).
- Tests: focused pytest pass.
- Verified: runtime count reproduction against authoritative report + stale detection + protected-hash invariants (tested).
- Blocked from approval/gate: migration/DB approval not granted; analysis is HOLD.
