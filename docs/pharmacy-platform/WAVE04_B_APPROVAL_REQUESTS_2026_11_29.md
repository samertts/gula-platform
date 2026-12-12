# Wave 04 Workstream B — Approval Requests (2026-11-29)

**Program status:** HOLD.
**Request status:** `PROPOSED` / `BLOCKED` / `NOT APPROVED`.
**Effect:** This document requests decisions. It grants none. No gate, release, clinical approval, legal approval or regulatory approval is awarded.

## 1. Purpose

Wave 04 Workstream B delivered a synthetic lifecycle orchestration slice and a synthetic KIMADIA v1 contract shape. Every clinical, legal, regulatory, integration and release decision was deliberately left with its named owner. The table below is the formal request for those decisions.

No request in this document may be satisfied by the passing synthetic tests, by source inspection, by this document, or by silence. Only a recorded decision from the named authority changes status.

## 2. Approval requests

| ID / item | Named authority requested | Decision required | Wave 04 B evidence supplied | Current status |
|---|---|---|---|---|
| D-021 | Clinical Safety Owner | Decide whether any clinical rule, dose boundary or prescribing-privilege representation may be approved; decide source/version/ambiguity policy for clinical rules | Fail-closed `SyntheticPolicy`; no clinical fact, dose table or privilege grant in code; blocked-domain tests; `PHARMACY_TEST_EVIDENCE.md` §10 root cause | `BLOCKED` / `NOT APPROVED` |
| F-083 | Architecture owner + Security lead + EHR/data owner | Rule on pharmacy-to-EHR write ownership and the ADR-D/ADR-B service/event boundary; no direct EHR write may be added or left sanctioned without this decision | Wave 04 B writes only through canonical `PharmacyService`; F-083 direct write at `backend/app/pharmacy/services.py:14`, `:959-995` remains unchanged | `BLOCKED` / `NOT APPROVED` |
| Migration / NR-003 | Migration/Database owner + Program Director | Approve one reviewed forward revision after working-tree head `20261119_0003`; resolve catalog identity drift; no edit to already-applied revisions and no operational DDL | No migration created/executed; prior source evidence records committed-head `FAIL`, uncommitted repair `PARTIALLY VERIFIED`, existing-database work `BLOCKED` | `BLOCKED` / `NOT APPROVED` |
| NR-012 | Migration/Database owner | Approve explicit legacy sequence/default cleanup or documented acceptance for `pharmacy_drug_catalog.id` | No sequence/default change made; prior evidence records missing `DROP DEFAULT` | `BLOCKED` / `NOT APPROVED` |
| ADR-J / D-012 | Architecture owner + named offline authority | Decide durable offline queue/outbox design, crash durability, conflict semantics and whether `CRDT_MERGE` may be renamed or remain gated | Synthetic replay uses canonical inbox fields, duplicate rejection, deterministic conflicts and no LWW overwrite; canonical in-memory queue/LWW remains unchanged | `BLOCKED` / `NOT APPROVED` |
| Controlled medicines | Pharmacy regulator + Clinical Safety Owner + Audit owner | Approve any schedule classification, custody witness rule, signature/ledger design and regulator reporting contract | Audit/event metadata only; no custody port, custody row, schedule, legal status, dose or signature rule invented; blocked-domain test present | `BLOCKED` / `NOT APPROVED` |
| Stock balance reconciliation | Inventory/Migration owner + Pharmacy quality owner | Approve expected-vs-observed rule, canonical balance-write ownership and audit threshold before any balance adjustment | `RECONCILE_STOCK` inserts a canonical `StockMovement` only; `StockLevel` is unchanged and audit records `balance_reconciled=false` | `BLOCKED` / `NOT APPROVED` |
| Cold chain | Pharmacy quality/clinical owner + device contract owner + Audit owner | Approve temperature thresholds, excursion disposition, device contract and durable record model | No cold-chain rule or threshold implemented; no device or regulator contract assumed | `BLOCKED` / `NOT APPROVED` |
| Recall | Pharmacy + Clinical + Legal + Privacy owner and regulator | Approve tenant-scoped resolution, affected-patient lookup, notification contract and status vocabulary | Synthetic recall trace requires tenant/catalog/batch and rolls back on failure; canonical unscoped behavior remains unchanged | `BLOCKED` / `NOT APPROVED` |
| Event contract owner | National event contract owner / Architecture | Approve canonical event name, producer, versioning and aggregate-ID semantics for dispense/lifecycle events | `NationalDomainEvent` and `emit_to_outbox()` reused; Wave 04 emits `pharmacy.wave04.*`; no claim that this replaces `pharmacy.dispense.completed` | `BLOCKED` / `NOT APPROVED` |
| KIMADIA / external contracts | Named KIMADIA/external contract owner + Legal + Privacy + Security + Architecture | Confirm whether any real contract exists; approve field semantics, transport, credentials, identifier policy and replaceability before implementation | `WAVE04_B_KIMADIA_ADAPTER_CONTRACT_2026_11_29.md` defines a transport-free synthetic v1 shape only | `BLOCKED` / `NOT APPROVED` |
| Program Director release | Program Director (sole) | Decide whether HOLD may be lifted after all named authorities and gates independently pass | Synthetic suites pass; PostgreSQL/migration evidence remains `PARTIALLY VERIFIED`; no gate awarded | `BLOCKED` / `NOT APPROVED` |

## 3. Evidence boundary of this request package

- Focused synthetic suite: `39 passed`, `1 warning`, exit `0`; log `/tmp/opencode/wave04_b/focused_tests.log`.
- Existing unmodified pharmacy modules: `7 passed`, `1 warning`, exit `0`; log `/tmp/opencode/wave04_b/existing_tests.log`.
- Ruff on owned Python files and pre-commit on exactly the ten owned files: exit `0`; logs `/tmp/opencode/wave04_b/ruff_final.log` and `/tmp/opencode/wave04_b/precommit_owned_final.log`.
- Evidence boundary: in-memory control harness with snapshot/commit/rollback counts and source review only. Those counts are not PostgreSQL transaction, row-lock, isolation or durability proof. No migration-built PostgreSQL transaction, production database, deployment, real PHI, real Iraqi identity data or external network operation was used.
- The warning in both pytest logs is the third-party `StarletteDeprecationWarning` from `fastapi.testclient`; pre-commit reported one existing configuration deprecation warning. No configuration was edited.

## 4. Required owner actions before any status change

1. Record a named decision for each row in §2, including authority, date, scope and reversal conditions.
2. For migration items, require a reviewed forward revision, disposable-PG16 rehearsal and strict unchanged test suite results before any commit or operational DDL.
3. For clinical, controlled, cold-chain and recall items, require explicit rule provenance and regulator/quality basis; do not infer any Iraqi legal schedule, dose, privilege or official identifier from synthetic code.
4. For F-083 and event ownership, require an ADR defining the single writer and event boundary before any route exposure or EHR write.
5. For offline durability, require ADR-J/D-012 disposition; do not treat deterministic synthetic conflict detection as crash durability.
6. For KIMADIA, require a real written contract and replaceable adapter design; do not add endpoint, credential or transport from this document.
7. Program Director may consider release only after the above decisions and all independent gates pass.

## 5. Preservation statement

Only the ten owned files listed in `WAVE04_B_PHARMACY_FUNCTIONAL_COMPLETION_2026_11_29.md` §1 were created or edited by this work. No protected dirty/tracked/untracked source, test, migration or governance file was modified by Wave 04 B. The final baseline recheck in `/tmp/opencode/wave04_b/protected_baseline_final.log` reports `523` checked, `523` identical, `0` changed, `0` missing and `0` malformed; the three restored documentation files match their baseline hashes byte-for-byte and are not approval evidence. No `git add`, commit, checkout, reset, clean, stash, hook bypass, force-push, deploy or network write occurred. Nothing is staged or committed.

## 6. Hold declaration

All requests remain `BLOCKED` / `NOT APPROVED`. **HOLD remains in force; no gate is awarded; no clinical, legal, regulatory, integration or release approval is claimed.**
