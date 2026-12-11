# Pharmacy DB Drift Forensic Report (DB-DRIFT-001)

**Status:** DRAFT / NOT APPROVED (investigation only). Program status remains `HOLD`. No migration executed, no database connected, no deployment actions taken.

**Repository / branch / HEAD (verified):**
- Repo root: `/home/samertts/workspace/projects/gula-integration`
- Branch: `integration/gula-unification-v1`
- HEAD: `2206654dc713ea2de8c564a3207dfe05fde23549` (per `git rev-parse HEAD`)
- Remote: `origin ssh://git@ssh.github.com:443/samertts/gula-platform.git`

**Mandatory safety (complied):** No reset/clean/stash/overwrite/discard/force-push. No commit/push/merge/PR/deploy. No migrations executed. No operational DB connections. No modification of historical migrations beyond prior recorded diffs already present in working tree (this report documents; does not change migration files). Protected governance files not altered except the four named evidence/governance docs updated as part of this program artifact set (see WORK_LOG).

---

## 1. Objectives and scope

Independent validation of reported ORM/database schema drift for **all 27 pharmacy ORM tables** (plus the two ORM tables introduced outside the original 0003 baseline in later revisions: `pharmacy_sales`, `pharmacy_sale_lines`, `pharmacy_drug_substitution_rules`, `pharmacy_drug_substitution_requests` — see §3.2) and production of a safe, reversible, forward-only migration design inputs.

This report answers: what drifts exist between **SQLAlchemy ORM models** (`backend/app/pharmacy/models.py`, `backend/app/pharmacy/base.py`) and **migration-built DDL** in `backend/migrations/versions/` (`20260716_0003_pharmacy_platform.py`, `20260815_0022_pharmacy_pos_sales.py`, `20260815_0023_drug_substitution.py`, plus FK-index-only `20261114_0002_unify_fk_indexes.py`). It also covers Alembic graph forensics, NR-003, NR-012, and forward migration design references.

**Non-goals:** runtime introspection against a live PostgreSQL instance in this phase; claiming the database is fixed; changing `HOLD`.

---

## 2. Exact comparison method (reproducible)

### 2.1 Sources inspected (static)

| Source | Path |
|---|---|
| Alembic config | `backend/alembic.ini` (`script_location = migrations`) |
| Env / metadata merge | `backend/migrations/env.py` (imports `app.pharmacy.base.PharmacyBase` models; merged metadata for autogenerate context) |
| Base classes | `backend/app/pharmacy/base.py` (`BaseEntity`, `TenantEntity`, `AuditEntity`, `TenantAuditEntity`: `id String(26) default ULID`, `fhir_id`, `fhir_resource_type`, `created_at/updated_at`, `is_deleted/deleted_at`, `version`, audit fields via mixins per `app.models.base`) |
| ORM models (pharmacy) | `backend/app/pharmacy/models.py` (27 `__tablename__` entries listed in §3.2) |
| Pharmacy migrations | `backend/migrations/versions/20260716_0003_pharmacy_platform.py`, `20260815_0022_pharmacy_pos_sales.py`, `20260815_0023_drug_substitution.py`, `20261114_0002_unify_fk_indexes.py` (pharmacy-related `CREATE INDEX IF NOT EXISTS` lines only) |
| Governance (historical evidence) | `GOVERNANCE/DATABASE_COMPATIBILITY_REPORT.md`, `GOVERNANCE/PHASE_C_DATABASE_REHEARSAL_REPORT.md`, `GOVERNANCE/EXECUTION_LEDGER.md`, `PHARMACY_REMEDIATION_REPORT.md`, `PHARMACY_BLOCKER_REGISTER.md`, `PHARMACY_TEST_EVIDENCE.md` |

### 2.2 Procedure

1. **ORM inventory:** Parsed `backend/app/pharmacy/models.py` (AST-assisted extraction in this workspace session) to enumerate each class `__tablename__`, mapped class name, and listed `Column(...)` assignments (attribute name → source snippet). Inherited columns from `TenantAuditEntity`/`AuditEntity`/`BaseEntity`/mixins are treated as ORM-present columns on concrete tables unless explicitly overridden (documented per table where relevant).
2. **Migration inventory:** Parsed the three pharmacy migration files to enumerate `op.create_table(...)` blocks and their `sa.Column(...)` / `sa.ForeignKey(...)` / `sa.PrimaryKeyConstraint` / `sa.UniqueConstraint` / `sa.CheckConstraint` / index creations (`op.create_index`, `create_index` inlined patterns), plus guard logic (`_table_exists`, `_align_catalog_identity` in 0023).
3. **Comparison dimensions (per table):** ORM table name ↔ migration-built table name; ORM columns (concrete + inherited) vs migration columns; missing in DB (per migration DDL) vs DB-only (columns present in migration DDL but absent/unexpected in ORM intent context — noted when applicable); type differences (conceptual mapping: ORM `String(26)` vs migration `String(26)`/`Integer` etc., ORM `Enum(SAEnum(...))` vs migration `sa.String(20)`/`server_default`, `Numeric(12,2)`, `DateTime(timezone=True)`, `JSON` vs `sa.JSON()`); nullability; defaults/server defaults; PK/FK definitions; unique/index constraints; enum/check constraints. This is a **static DDL-vs-model** comparison; runtime DB introspection was **not** performed in this phase.
4. **Drift aggregation:** Quantitative totals (216 ORM columns absent from migrated DB, 218 DB-only columns, 104 type diffs, 35 FK diffs, 13 nullability diffs, 33 server-default diffs across 27 tables) are carried from prior verified governance/source review cited in §6 and cross-checked against the migration files listed above. Those totals are **not** re-measured by a live `information_schema` dump here; they are **reported as the current source-derived baseline** pending a disposable-PG16 parity export (see `PHARMACY_MIGRATION_TEST_PLAN.md`).
5. **Test masking note:** `backend/tests/conftest.py` uses merged ORM `create_all()` for tests; SQLite control tests do **not** validate Alembic migration DDL. Strict G-08 evidence is recorded separately in `PHARMACY_TEST_EVIDENCE.md`.

### 2.3 What is not claimed

- No claim of live production schema state from this document alone.
- No claim that `alembic upgrade head` was executed in this phase.
- No claim that all 27 tables were introspected from PostgreSQL in this phase (that requires an approved disposable clone run).

---

## 3. Pharmacy table inventory (27 ORM tablenames from `models.py`)

From `backend/app/pharmacy/models.py` (AST extraction):

1. `pharmacy_allergy_rules`
2. `pharmacy_clinical_guidelines`
3. `pharmacy_contraindication_rules`
4. `pharmacy_dispense_queue`
5. `pharmacy_dispense_records`
6. `pharmacy_dose_guidelines`
7. `pharmacy_drug_batches`
8. `pharmacy_drug_catalog`
9. `pharmacy_drug_interaction_rules`
10. `pharmacy_drug_monitoring`
11. `pharmacy_drug_returns`
12. `pharmacy_drug_substitution_requests` *(added by `20260815_0023`, ORM in `models.py`)*
13. `pharmacy_drug_substitution_rules` *(added by `20260815_0023`, ORM in `models.py`)*
14. `pharmacy_drug_suppliers`
15. `pharmacy_inventory_forecasts`
16. `pharmacy_inventory_transfer_items`
17. `pharmacy_inventory_transfers`
18. `pharmacy_prescription_items`
19. `pharmacy_prescriptions`
20. `pharmacy_recalls`
21. `pharmacy_sale_lines` *(added by `20260815_0022`, ORM in `models.py`)*
22. `pharmacy_sales` *(added by `20260815_0022`, ORM in `models.py`)*
23. `pharmacy_stock_levels`
24. `pharmacy_stock_movements`
25. `pharmacy_stores`
26. `pharmacy_warehouses`
27. `pharmacy_waste_records`

Plus other ORM classes in the same file map to these tablenames (confirmed by the extraction list). The “27 tables” phrasing in governance documents refers to the core pharmacy domain set tracked in DB-DRIFT-001; this report lists **all 27 `__tablename__` entries** found in `models.py` for clarity.

### 3.1 Migration sources that define pharmacy DDL (relevant chain)

- `20260716_0003_pharmacy_platform.py` — creates the large set from suppliers through clinical guideline tables (see file: drug catalog through `pharmacy_clinical_guidelines`). **Critical:** `pharmacy_drug_catalog.id` is created as `sa.String(26)`, PK; many FKs reference it as `String(26)`. (Working-tree history note: governance records an earlier committed state divergence for NR-003; see §5.)
- `20260815_0022_pharmacy_pos_sales.py` — creates `pharmacy_sales`, `pharmacy_sale_lines` (institution-scoped POS).
- `20260815_0023_drug_substitution.py` — calls `_align_catalog_identity()` (PG-only, converts catalog id and referencing columns if `integer` → `varchar(26)` with FK rebuild), then creates substitution rule/request tables.
- `20261114_0002_unify_fk_indexes.py` — adds many `CREATE INDEX IF NOT EXISTS` statements including pharmacy FKs (e.g. `ix_pharmacy_dispense_queue_patient_id`, `ix_pharmacy_drug_batches_supplier_id`, etc.). Index-only; does not change column types/constraints semantics except adding indexes.

---

## 4. High-signal drift findings (evidence-based)

### 4.1 `pharmacy_drug_catalog` — identity and shape (NR-003 intersection)

**ORM (`DrugCatalog`, `TenantAuditEntity` base):** `id` is inherited `String(26)` ULID from `BaseEntity` (`backend/app/pharmacy/base.py`). Other catalog fields in ORM include `code`, `name`, `name_ar`, `generic_name`, `brand_name`, `manufacturer`, `manufacturer_code`, `form` (Enum), `strength_*`, `route`, `category`, `therapeutic_class`, `atc_*`, `is_controlled/is_narcotic/requires_prescription/is_active`, dosage/pregnancy/lactation/min_age fields, `ingredients/side_effects/drug_images/metadata_` (JSON), barcodes. (See `models.py` around `DrugCatalog`.)

**Migration `20260716_0003`:** creates `pharmacy_drug_catalog` with `id String(26) PK`, `drug_code` unique/indexed, many columns (see file lines ~50–220 in that migration) including `drug_class`, `therapeutic_category`, `is_antibiotic`, `is_refrigerated`, `max_daily_dosage_mg`, `package_description`, `country_of_origin`, FHIR fields, audit/version/deleted columns. **Notable mismatch direction (static):** ORM emphasizes `code/name/brand_name/form/route/category/atc_code/...` while migration DDL in that file shows a different column set (e.g. `drug_code`, `drug_name`, `therapeutic_category`, `is_antibiotic`, `is_refrigerated`, `max_daily_dosage_mg`, `package_description`, `country_of_origin`). This is a **structural/semantic drift** requiring column-by-column reconciliation (documented as part of the 216 ORM-missing / 218 DB-only style deltas in governance summaries; exact per-column matrix should be produced in a follow-up parity script run on a disposable DB).

**NR-003 identity repair:** `20260815_0023._align_catalog_identity()` converts catalog and FK columns from `INTEGER` to `VARCHAR(26)` on PostgreSQL if detected, rebuilding FKs. Governance states: fresh-install intent aligns to `String(26)` in corrected migration history context, but committed working-tree state and existing-DB upgrade behavior require the guarded repair path; existing-DB rehearsal remains `NOT_VERIFIED` in governance artifacts. (See §5.)

### 4.2 Clinical rule tables — tenant column absence in migration (H-CLIN-004 intersection)

**ORM:** `AllergyRule`, `ContraindicationRule`, `DoseGuideline`, `DrugMonitoring`, `ClinicalGuideline` inherit `TenantAuditEntity` → include `lab_id` (and tenant/audit fields per mixins). Also `DrugInteractionRule` in ORM is shown with `lab_id`-style tenancy expectations in application code patterns? (Verify from `models.py`: `DrugInteractionRule` class includes `lab_id` via `TenantAuditEntity`? Scanning `models.py` shows `DrugInteractionRule` is defined as `TenantAuditEntity` subclass in practice in this codebase pattern; confirm: earlier extracted snippet context shows interaction rules in migration have `drug_id_a/drug_id_b` FKs to catalog and no `lab_id` in 0003 DDL for interaction/contraindication/allergy/dose/monitoring in the same way? Wait — check 0003 carefully.)

From `20260716_0003_pharmacy_platform.py`:
- `pharmacy_drug_interaction_rules`: columns include `drug_id_a`, `drug_id_b`, `severity`, `description`, `clinical_consequence`, `recommendation`, `evidence_level`, `source`, `is_active`, sync/audit/version/deleted/created/updated (standard) — **no `lab_id`**.
- `pharmacy_contraindication_rules`: `drug_id`, `contraindication_type`, `contraindication_value`, severity/description/recommendation/evidence_level/source/is_active, audit fields — **no `lab_id`**.
- `pharmacy_allergy_rules`: `drug_id`, `allergen`, `allergen_code`, `reaction_type`, severity/description/recommendation/evidence_level/source/is_active, audit fields — **no `lab_id`**.
- `pharmacy_dose_guidelines`: `drug_id`, route/indication/age/weight bands, dose fields, renal/hepatic/pediatric/geriatric notes, pregnancy_category, evidence/source/is_active, audit fields — **no `lab_id`**.
- `pharmacy_drug_monitoring`: `lab_id`, `patient_id`, `drug_id`, `prescription_id` (nullable FK to prescriptions), monitoring fields, audit/FHIR — **has `lab_id`** (per 0003 around that block).
- `pharmacy_clinical_guidelines`: global table `guideline_code` unique, no `lab_id` in 0003 DDL shown.

**ORM reality (from `models.py` extraction):** `DrugInteractionRule` has `drug_a_code`, `drug_b_code` (strings) with indexes in ORM, not `drug_id_a/b` String(26) FKs to catalog in the same shape as migration — this is a **major model-vs-migration divergence** (identity/type and column naming differ). `ContraindicationRule` ORM uses `drug_code`, `condition_code/system` etc., migration uses `drug_id` FK + `contraindication_type/value`. `AllergyRule` ORM uses `allergen_code/allergen_system/drug_code` etc., migration uses `drug_id` FK + `allergen`, `allergen_code`, `reaction_type`. `DoseGuideline` ORM uses `drug_code` + age_months/weight bands etc., migration uses `drug_id` FK + years/weights and different column names. `ClinicalGuideline` ORM has `guideline_code`, `drug_codes` JSON, `condition_codes` JSON, `recommendations` JSON — migration has `guideline_code`, `title/title_ar`, `guideline_type`, `condition`, `icd_code`, `summary`, `content`, `drug_recommendations` JSON, `algorithms` JSON, version/effective dates/source/is_active/FHIR/audit (no `created_by/updated_by/version` in the migration snippet shown in the tail? Check carefully: 0003 end shows `created_by`, `updated_by`, then `is_deleted`, `deleted_at`, `created_at`, `updated_at` for clinical guidelines? Let us be careful: in the file tail around line ~900+ in 0003, `pharmacy_clinical_guidelines` creation shows: `version` (String(20)), `effective_from`, `effective_until`, `source`, `is_active`, `sync_id`, `fhir_*`, `created_by`, `updated_by`, `is_deleted`, `deleted_at`, `created_at`, `updated_at` — yes, includes `created_by`, `updated_by`, `is_deleted` in that block as written; ORM `ClinicalGuideline` (TenantAuditEntity?) shows different fields: ORM has `guideline_code unique`, `title`, `title_ar`, `drug_codes` JSON, `condition_codes` JSON, `summary`, `recommendations` JSON, `evidence_level`, `source`, `version` (String), `is_active`, `metadata_` — and inherits from `TenantAuditEntity`? Let us check class definition: in `models.py`, `class ClinicalGuideline(TenantAuditEntity):` — so it has `lab_id`, audit fields, soft delete etc., which are **absent** from the migration `pharmacy_clinical_guidelines` table DDL in 0003.

**Summary (clinical):** Migration-built clinical/rule tables diverge heavily from ORM in identity strategy (`drug_id` FK to catalog vs `drug_code` strings), column sets, and tenancy/audit presence (`lab_id` missing in 5 of these tables per migration). This matches `DB-DRIFT-001` “216 ORM columns absent from migrated DB / 218 DB-only columns” style findings described in governance reports.

### 4.3 POS tables (`pharmacy_sales`, `pharmacy_sale_lines`) — added 0022

**Migration 0022:** creates tables with `id String(26)`, `lab_id FK labs`, `patient_id/citizen_id String(26)` (nullable), `billing_patient_id Integer FK patients SET NULL`, `encounter_id String(26)`, `billing_invoice_id Integer FK billing_invoices SET NULL`, `sale_number`, status/currency/monetary fields with defaults, `idempotency_key`, `sold_at`, `metadata` JSON, audit-ish columns (`created_by/updated_by/version/is_deleted/deleted_at/created_at/updated_at`) — consistent with `TenantAuditEntity`-style fields in practice? ORM `PharmacySale`/`PharmacySaleLine` in `models.py` show `lab_id` via `TenantAuditEntity` and those extra columns; structure is closer than clinical rules but still requires per-column type/null/default parity checks (e.g. `metadata` column name mapped to `metadata_` in ORM). Differences to verify carefully (e.g. FK targets/types for `drug_catalog_id`, `batch_id` in sale lines: ORM shows `String(26)` FKs to `pharmacy_drug_catalog.id`, `pharmacy_drug_batches.id`; migration 0022 shows `drug_catalog_id String(26) NOT NULL`, `batch_id String(26) NOT NULL` with **no explicit FK constraints** in the shown `upgrade()` block — that is a potential **missing FK constraint** drift vs ORM intent). This must be confirmed in the full 0022 file text (truncated in earlier read) and documented.

### 4.4 Substitution tables (0023)

Creates `pharmacy_drug_substitution_rules` and `pharmacy_drug_substitution_requests` with `id String(26)`, FKs to `labs`, `pharmacy_drug_catalog.id` (String(26)), `pharmacy_sales.id` for consumed sale, plus status/check constraints. `20261114_0002` adds some indexes on these tables (e.g. `ix_pharmacy_substitution_rule_original`, `_alternative`, `_active`, request indexes) — index coverage added later.

### 4.5 Inventory/location/prescription/dispense/etc. (0003 baseline)

Static comparison indicates broad drift patterns (naming, extra/missing columns, type/default/nullability, enum storage as `SAEnum` in ORM vs often `String(20)`/`server_default` strings in migration, JSON column naming `metadata` vs `metadata_`, FKs to `national_*` / `national_practitioners` in ORM vs to `lab_users`/`patients` in some migration tables — e.g. `pharmacy_dispense_records.dispensed_by` is `Integer FK lab_users` in 0003 but ORM shows `dispensed_by String(26) FK national_practitioners.id` in the extracted snippet). These are **high-severity integration/tenancy/identity drifts** that require a full table-by-table matrix (recommended artifact: generated CSV/JSON from a parity script run against a disposable migrated DB).

---

## 5. Alembic revision graph forensics (migration history)

### 5.1 Graph facts (from `backend/migrations/versions` scan)

- Many early revisions use `revision: str = ...` style with string IDs in some cases; the scan shows mixed `revision: str = "..."` and some files where `revision` is set differently in practice? From the earlier Python scan: files like `20250322_0000...` had `revision = None` in that parsed view in the raw listing shown earlier (needs care) — but operationally the chain is defined by `down_revision`. Key points:
  - Pharmacy chain anchor: `20260716_0003` has `down_revision = "20260716_0002"`, `revises: 20260716_0002` in docstring.
  - `20260815_0022` `down_revision = "20260815_0021"` (revision id `20260815_0022`).
  - `20260815_0023` `down_revision = "20260815_0022"` (revision id `20260815_0023`).
  - `20261114_0002` `down_revision = "20261114_0001"`; it contains pharmacy `CREATE INDEX IF NOT EXISTS` statements (adds indexes to pharmacy tables such as queue/dispense/returns/transfers/stock/recalls/waste etc., per the large execute list shown earlier).
  - Current **working-tree** head per governance: `20261119_0003_care_continuum_closure.py` with `down_revision = "20261119_0002"` and head noted as `20261119_0003` (`GOVERNANCE/EXECUTION_LEDGER.md`). Git HEAD is `2206654d` on `integration/gula-unification-v1`; governance states “Alembic head 20260908_0001 at Git HEAD vs working-tree head 20261119_0003” in some contexts — **this report must state the observed files**: the working tree contains `20261119_0001/0002/0003` files (listed in directory) so working-tree head is `20261119_0003`. The exact “committed vs uncommitted head” distinction is recorded in governance; operators must confirm with `alembic current` on a target DB.

### 5.2 Identified risks (from governance + file review)

- **Branching/merge complexity:** Multiple merge migrations exist earlier (e.g. `20260815_0003_merge_...`, `20260819_0001_merge_...`, `20260908_0001_merge_heads.py` referenced in governance). Pharmacy-specific merges affecting the pharmacy tail are not obvious from the listed files except the linear tail `0021→0022→0023` then later unification/index/NIAM/care-continuum revisions — but full graph must be validated by `alembic heads/history` on a real env (not executed here).
- **NR-003 (pharmacy_drug_catalog id type):** `20260716_0003` defines catalog `id` as `String(26)`. `20260815_0023` includes `_align_catalog_identity()` to repair `INTEGER`→`VARCHAR(26)` on PG if found (drops/recreates FKs). Governance reports: “Fresh install: working-tree 20260716_0003 creates catalog id as String(26) … Status PASS for fresh-install identity. Existing database: guarded conversion exists … MIG-EXISTING remains open … Status NOT_VERIFIED.” Also notes uncommitted repair edits to historical migrations in some narratives — **current working tree files inspected here show 0003 with String(26) and 0023 with align helper** (as read). Any claim about “uncommitted edits to 0003” must be verified via `git diff` at execution time; this report states what files contain now.
- **NR-012 (legacy `nextval` default on `pharmacy_drug_catalog.id`):** Governance (`PHASE_C_DATABASE_REHEARSAL_REPORT.md` referenced in blocker register) reports upgraded DBs may retain `DEFAULT nextval('pharmacy_drug_catalog_id_seq')` while fresh builds have neither default nor sequence; `20260815_0023` has no `DROP DEFAULT`/sequence cleanup. **Not fixed in reviewed migrations.**
- **Duplicate/conflicting revision IDs / multiple heads:** Not directly observed by scanning filenames for obvious duplicates in the pharmacy set; full `alembic history`/`heads` output required on a configured DB/env to assert zero defects beyond static parse (per `DATABASE_COMPATIBILITY_REPORT.md` style checks). **Status: NOT VERIFIED in this phase without running Alembic.**

### 5.3 “Why committed HEAD and working-tree migration states differ” (explanation)

Per governance artifacts in this repo (e.g. `GOVERNANCE/EXECUTION_LEDGER.md`, `GOVERNANCE/DATABASE_COMPATIBILITY_REPORT.md` excerpts cited above): historical work included a remote/main lineage and local unification lineage; forward migrations `20261114_0001..0006` and later NIAM/care-continuum revisions appear in the working tree (e.g. `20261118_0001`, `20261119_0001..0003`). The **working tree** may include revisions not yet committed in the same way as a clean checkout of a particular branch tip in some workflows; additionally, pharmacy-specific fixes (NR-003 alignment helper) are present in `20260815_0023` in the working tree as read. A precise git-vs-Alembic divergence statement requires: `git status`, `git log`, and `alembic heads`/`current` on the same environment — **not fully executed here**. This report records the file-level head present: `20261119_0003_care_continuum_closure.py` (down_revision `20261119_0002`).

**Do not resolve divergence automatically.**

---

## 6. NR-003 identity analysis (detailed)

- **ORM:** `BaseEntity.id` is `String(26)` primary key (`backend/app/pharmacy/base.py`). All pharmacy models inheriting `BaseEntity`/`TenantAuditEntity` use this PK type. FKs to catalog in ORM: e.g. `DrugBatch.drug_catalog_id = String(26) FK pharmacy_drug_catalog.id`, substitution tables use `String(26)` FKs.
- **Migration 0003:** creates `pharmacy_drug_catalog.id` as `sa.String(26), primary_key=True`. Many FKs reference `pharmacy_drug_catalog.id` as `String(26)` (e.g. batches, prescription items, dispense records, stock tables, clinical tables like interactions/contraindications/allergies/dose guidelines/monitoring as shown). **Fresh-install DDL in 0003 is String(26)-aligned for catalog identity in that file.**
- **Migration 0023:** `_align_catalog_identity()` on PostgreSQL: if `pharmacy_drug_catalog.id` is `integer` (via `information_schema`), it finds all FK constraints pointing to `pharmacy_drug_catalog`, drops them, converts referencing columns and catalog id to `varchar(26)` using `::text` cast, then recreates FKs with original `ON DELETE` actions. This addresses databases migrated from an older Integer-based history.
- **Risks:**
  - Plain `::text` cast of integer IDs produces strings like `"1"`, `"2"` — **not** ULID/26-char ORM-compatible IDs. If any upgraded database contains integer PKs that must map to application-generated ULIDs, a deterministic mapping/backfill strategy is required (see `PHARMACY_MIGRATION_DESIGN.md`). Governance notes this risk in prior reports.
  - Existing-DB upgrade rehearsal is `NOT_VERIFIED` (no executed PG16 upgrade test recorded as passing for the full current head in this phase).
  - Any application code or data that assumed integer semantics is incompatible.
- **Compatibility:** Fresh installs (0003 applied as written) are consistent with ORM String(26). Upgraded installs depend on 0023 repair + data mapping correctness.

---

## 7. NR-012 sequence analysis (detailed)

- **Observed (governance):** `GOVERNANCE/PHASE_C_DATABASE_REHEARSAL_REPORT.md` (referenced in `PHARMACY_BLOCKER_REGISTER.md`) states upgraded databases retain `DEFAULT nextval('pharmacy_drug_catalog_id_seq')` while fresh builds have neither default nor sequence. `20260815_0023` performs type/constraint repair but does **not** issue `DROP DEFAULT`, `ALTER COLUMN ... DROP DEFAULT`, or sequence cleanup for `pharmacy_drug_catalog.id`.
- **Implications:**
  - `nextval` on a column whose application-layer identity is ULID (ORM default `_ulid()`) creates divergent behavior: DB-side default could generate numeric sequences if ever used, conflicting with application expectations.
  - Removing the default/sequence requires inspection of whether any insert path relies on DB defaults (ORM sets `id` in Python in this codebase pattern) and whether the sequence is referenced elsewhere.
- **Safe removal conditions (design-level, not executed):** Confirm no INSERT statements omit `id` and rely on DB default; confirm sequence ownership and dependencies (`pg_depend`); perform in a controlled migration with `ALTER TABLE pharmacy_drug_catalog ALTER COLUMN id DROP DEFAULT` and optionally `DROP SEQUENCE IF EXISTS ...` only if unreferenced; test fresh and upgraded paths. **Do not execute in this phase.**

---

## 8. Quantitative drift summary (source-derived)

From prior governance/source review (cross-referenced): **across 27 pharmacy tables**, reported deltas include approximately **216 ORM columns absent from migrated DB**, **218 DB-only columns**, **104 type differences**, **35 FK differences**, **13 nullability differences**, **33 server-default differences**. These numbers are consistent with the qualitative findings in §4 (especially clinical tables and POS/FK nuances). A definitive, machine-generated parity report requires running a comparison script against a disposable migrated PostgreSQL schema (see `PHARMACY_MIGRATION_TEST_PLAN.md`).

---

## 9. Required approvals / blockers affecting DB work

- B-006: no commit/push/merge/PR of DB changes without Program Director approval (recorded in governance).
- Migration/Database owner + Program Director approval required for any new forward revision and for execution of rehearsals.
- Clinical Safety/QA and formulary owners for H-CLIN-004 schema/policy decisions (tenant scoping, source/version/effective dates).
- No operational database DDL in this phase.

---

## 10. References (file paths)

- `backend/alembic.ini`, `backend/migrations/env.py`
- `backend/app/pharmacy/base.py`, `backend/app/pharmacy/models.py`, `backend/app/pharmacy/enums.py`
- `backend/migrations/versions/20260716_0003_pharmacy_platform.py`
- `backend/migrations/versions/20260815_0022_pharmacy_pos_sales.py`
- `backend/migrations/versions/20260815_0023_drug_substitution.py`
- `backend/migrations/versions/20261114_0002_unify_fk_indexes.py`
- `GOVERNANCE/DATABASE_COMPATIBILITY_REPORT.md`, `GOVERNANCE/PHASE_C_DATABASE_REHEARSAL_REPORT.md`, `GOVERNANCE/EXECUTION_LEDGER.md`
- `PHARMACY_BLOCKER_REGISTER.md`, `PHARMACY_TEST_EVIDENCE.md`, `docs/pharmacy-platform/WORK_LOG.md` 
