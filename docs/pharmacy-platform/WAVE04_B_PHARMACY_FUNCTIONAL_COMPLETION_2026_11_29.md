# Wave 04 Workstream B — Pharmacy Functional Completion Evidence (2026-11-29)

**Program status:** HOLD.
**Approval status:** `BLOCKED / NOT APPROVED`.
**Gate:** No gate, release, clinical approval or legal approval is awarded by this work.
**Scope:** Synthetic, owner-gated application slice only. No production data, real identity, real prescription, deployment, network integration or KIMADIA connection is present.

## 1. Delivered scope

This work adds a thin orchestration layer that sequences the 18 mandated pharmacy behaviors inside one fail-closed transition function. It does **not** add a second pharmacy kernel, drug catalog, identity system, authorization system, audit system, event bus or adapter framework. Every pharmacy row is written through the existing canonical `PharmacyService`; every event is emitted through the canonical outbox; every identity/decision object reuses canonical types.

Clinical schedules, doses, prescriber privileges, official identifiers, regulator decisions and controlled-medicine rules are **not implemented as facts**. They are injected through `SyntheticPolicy` rule boundaries only. There is no custody port, custody row, stock-balance adjustment rule or regulator report in this code. With no approved policy, the result is `BLOCKED / NOT APPROVED`.

Owned files:

- `backend/app/pharmacy/wave04_lifecycle.py`
- `backend/app/pharmacy/wave04_kimadia_adapter.py`
- `backend/tests/wave04_pharmacy/__init__.py`
- `backend/tests/wave04_pharmacy/support.py`
- `backend/tests/wave04_pharmacy/test_prescription_lifecycle.py`
- `backend/tests/wave04_pharmacy/test_inventory_recall_control.py`
- `backend/tests/wave04_pharmacy/test_offline_replay_events.py`
- `docs/pharmacy-platform/WAVE04_B_PHARMACY_FUNCTIONAL_COMPLETION_2026_11_29.md`
- `docs/pharmacy-platform/WAVE04_B_KIMADIA_ADAPTER_CONTRACT_2026_11_29.md`
- `docs/pharmacy-platform/WAVE04_B_APPROVAL_REQUESTS_2026_11_29.md`

## 2. Canonical reuse proof

| Canonical primitive | Reused by Wave 04 B | Evidence |
|---|---|---|
| `app.pharmacy.services.PharmacyService` | All prescription, dispense, batch, movement, recall and cancellation writes | `_apply_canonical_persistence()` and `_write_dispense()` call `create_prescription`, `get_prescription`, `update_prescription_status`, `cancel_prescription`, `renew_prescription`, `create_dispense_record`, `create_batch`, `create_movement` and `create_recall`. No duplicate write path was added. |
| `app.clinical.command_guard.ClinicalCommandGuard` | Idempotency key and expected-version validation | `transition()` calls `require_expected_version()` and `require_idempotency_key()`; `fastapi.HTTPException` is translated to a domain error. |
| `app.identity.services.authorization_decision.AuthorizationDecision` | Authorization result shape and reason code | `AuthorizationPort` returns the canonical decision type; denial is fail-closed and changes nothing. |
| `app.identity.services.authorization.AuthorizationService` / policy evaluator semantics | Production authorization adapter path | Test harness builds a canonical service and checks tenant/facility/role decisions; a foreign tenant is denied. |
| `app.national.events.base.NationalDomainEvent` | Event envelope | `_envelope()` returns the canonical envelope; synthetic IDs are in the payload, not invented as canonical aggregate IDs. |
| `app.services.outbox_service.emit_to_outbox()` | Transactional event emission | Every successful transition calls `emit_to_outbox()` in the same unit of work; tests never inject events manually. |
| `app.models.integration_inbox.IntegrationInboxEvent` | Offline replay field contract | `_EXPECTED_INBOX_FIELDS` is checked against the canonical table columns at import time. |
| `app.services.audit_service.log_action()` | Production audit writer | `CanonicalAuditAdapter` delegates to canonical `log_action()`; a dedicated test proves the delegation. Tests use a hash-chained recording port plus canonical audit-call capture. |
| `app.identity.professional_registry.authorization.scope_matches` | Synthetic identity scope checks | `_verify_assertion()` reuses the canonical scope matcher. |
| `app.health_core.common.ids.is_synthetic_id` | Synthetic identifier allowlist | Actor, patient, prescriber, pharmacy, verifier and prescription identifiers must be `SYN-` prefixed. |

No new kernel, catalog, identity store, authorization engine, audit store, broker or generic adapter framework was created.

## 3. Root causes contained, not silently fixed in production

| Root cause from prior evidence | Wave 04 B containment | Residual |
|---|---|---|
| `update_prescription_status()` has no legal transition map, expected version or idempotency guard | Explicit `_TRANSITIONS` map, canonical version guard, idempotency claim and rollback wrapper | Canonical method remains unchanged; owner decision required. |
| Renewal/substitution omit state and version guards | `RENEW_PRESCRIPTION` accepts only `DISPENSED` or `CANCELLED` and requires an approved policy and canonical `renew_prescription()` | Substitution rules are not invented. |
| POS route guarded only by `payments:write` (F-083) | No POS route is exposed by this work; dispensing requires an injected operation permission and canonical authorization | F-083 direct EHR write remains open. |
| Pharmacy writes EHR-owned dispense rows directly (`services.py:959-994`) | Wave 04 B calls only the canonical `PharmacyService` dispense path and emits an event; it does not add another EHR write | Ownership/event boundary requires ADR-D/ADR-B. |
| `remove_stock()` fails open | Only a canonical `StockMovement` row is inserted after synthetic policy, quantity and tenant checks; no `StockLevel` balance is changed by this slice | Balance reconciliation is `BLOCKED / NOT APPROVED`; canonical `remove_stock()` remains unchanged. |
| Recall resolution and patient lookup are unscoped | Synthetic recall trace requires tenant, drug catalog and batch; tests reject cross-tenant and missing fields | Canonical recall descendants remain unscoped. |
| Offline queue is in-memory and defaults to last-write-wins | Replay uses canonical inbox fields, deterministic conflict detection, duplicate rejection and no overwrite | Durable broker/ADR-J decision remains open. |
| Migrated clinical rule tables lack `lab_id` | No clinical rule table or selector is created; clinical rule decisions must be injected and are blocked by default | Migration/Database owner decision required. |
| `pharmacy.dispense.completed` has no producer or catalog | Wave 04 B emits `pharmacy.wave04.*` envelopes through the canonical outbox only | Event contract owner must rule on canonical naming and production mapping. |

These are **containments inside the new synthetic slice**. They do not repair the canonical files and do not close any blocker.

## 4. Exact 18-behavior coverage matrix

Status values in the matrix use only `IMPLEMENTED`, `TESTED`, `PARTIALLY VERIFIED`, `PROPOSED`, `BLOCKED` and `NOT APPROVED`. `TESTED` means the synthetic test suite passed on the control harness; it is not production or clinical certification.

| # | Mandated behavior | Operation | Legal prior state(s) → target | Injected rule domain(s) | Canonical persistence / proof | Test(s) | Status |
|---:|---|---|---|---|---|---|---|
| 1 | Create prescription | `CREATE_PRESCRIPTION` | `NEW` → `PRESCRIPTION_CREATED` | `clinical`, `official_id` | `PharmacyService.create_prescription()` | `test_behaviors_1_to_7_full_lifecycle_with_canonical_persistence` | `TESTED` |
| 2 | Verify prescriber | `VERIFY_PRESCRIBER` | `PRESCRIPTION_CREATED` → `PRESCRIBER_VERIFIED` | `privilege`, `official_id` | Synthetic assertion checked with canonical `scope_matches()`; no prescription row written | `test_behaviors_1_to_7_full_lifecycle_with_canonical_persistence`, `test_unapproved_rule_domains_are_blocked` | `TESTED` |
| 3 | Validate clinical | `VALIDATE_CLINICAL` | `PRESCRIBER_VERIFIED` → `CLINICALLY_VALIDATED` | `clinical`, `dose` | No clinical fact stored; injected `RulePort` decision only | `test_behaviors_1_to_7_full_lifecycle_with_canonical_persistence`, `test_unapproved_rule_domains_are_blocked` | `TESTED` |
| 4 | Link patient | `LINK_PATIENT` | `CLINICALLY_VALIDATED` → `PATIENT_LINKED` | `official_id` | Synthetic linkage map; no patient/citizen row written | `test_behaviors_1_to_7_full_lifecycle_with_canonical_persistence` | `TESTED` |
| 5 | Verify pharmacy | `VERIFY_PHARMACY` | `PATIENT_LINKED` → `PHARMACY_VERIFIED` | `official_id`, `regulator` | Synthetic facility/license assertion with canonical scope matching | `test_behaviors_1_to_7_full_lifecycle_with_canonical_persistence` | `TESTED` |
| 6 | Verify prescription | `VERIFY_PRESCRIPTION` | `PHARMACY_VERIFIED` → `PRESCRIPTION_VERIFIED` | `legal_schedule` | `PharmacyService.get_prescription()` and `update_prescription_status()` | `test_behaviors_1_to_7_full_lifecycle_with_canonical_persistence`, `test_unapproved_rule_domains_are_blocked` | `TESTED` |
| 7 | Dispense full | `DISPENSE_FULL` | `PRESCRIPTION_VERIFIED` or `PARTIALLY_DISPENSED` → `DISPENSED` | `legal_schedule`, `dose`, `controlled` | `PharmacyService.create_dispense_record()` and status completion; distinct verifier required | `test_behaviors_1_to_7_full_lifecycle_with_canonical_persistence`, `test_distinct_verifier_is_required`, `test_failed_write_rolls_back_all_side_effects` | `TESTED` |
| 8 | Partial dispensing | `DISPENSE_PARTIAL` | `PRESCRIPTION_VERIFIED` or `PARTIALLY_DISPENSED` → `PARTIALLY_DISPENSED` | `legal_schedule`, `dose`, `controlled` | `PharmacyService.create_dispense_record()` without completion | `test_behavior_8_partial_dispensing` | `TESTED` |
| 9 | Cancellation | `CANCEL_PRESCRIPTION` | Seven pre-dispense/partial states → `CANCELLED` | `legal_schedule` | `PharmacyService.cancel_prescription()` | `test_behavior_9_cancellation` | `TESTED` |
| 10 | Duplicate prevention | `PREVENT_DUPLICATE` | Any known state → unchanged state | `legal_schedule` | Synthetic number checked against canonical `Prescription` query; idempotency conflict proven | `test_behavior_10_duplicate_prescription_and_idempotency`, `test_missing_idempotency_key_and_unknown_properties_are_rejected` | `TESTED` |
| 11 | Renewal | `RENEW_PRESCRIPTION` | `DISPENSED` or `CANCELLED` → `RENEWED` | `privilege`, `dose`, `legal_schedule` | `PharmacyService.renew_prescription()` creates a distinct canonical prescription | `test_behavior_11_renewal_creates_distinct_canonical_prescription` | `TESTED` |
| 12 | Batch and expiry tracking | `TRACK_BATCH` | `PRESCRIPTION_VERIFIED` or `PARTIALLY_DISPENSED` → `BATCH_TRACKED` | `official_id` | `PharmacyService.create_batch()` | `test_behavior_12_batch_expiry_tracking_through_canonical_service` | `TESTED` |
| 13 | Stock movement record only (balance reconciliation `BLOCKED / NOT APPROVED`) | `RECONCILE_STOCK` | `PRESCRIPTION_VERIFIED`, `PARTIALLY_DISPENSED` or `BATCH_TRACKED` → `STOCK_MOVEMENT_RECORDED` | `regulator` | `PharmacyService.create_movement()` only; no `StockLevel` balance change; audit records `stock_movement_only` and `balance_reconciled=false` | `test_behavior_13_stock_movement_only_not_balance_reconciliation` | `TESTED` for movement only; balance reconciliation `BLOCKED / NOT APPROVED` |
| 14 | Recall affected-patient traceability | `TRACE_RECALL` | `DISPENSED` or `PARTIALLY_DISPENSED` → `RECALL_TRACED` | `regulator`, `official_id` | `PharmacyService.create_recall()` with tenant, catalog and batch gates | `test_behavior_14_recall_affected_patient_traceability_is_tenant_scoped`, `test_recall_requires_synthetic_batch_and_catalog`, `test_recall_failure_rolls_back_recall_stock_and_event` | `TESTED` |
| 15 | Controlled-custody metadata only (custody ledger/record `BLOCKED / NOT APPROVED`) | `CONTROLLED_CUSTODY` | `PRESCRIPTION_VERIFIED` or `BATCH_TRACKED` → `CUSTODY_METADATA_RECORDED` | `controlled`, `regulator` | Audit/event metadata only; no custody port, custody row, schedule, witness signature ledger or regulator report; synthetic witness/custody references required | `test_behavior_15_controlled_custody_metadata_only`, `test_controlled_rule_not_approved_blocks_custody` | `TESTED` for metadata only; controlled-substance policy `BLOCKED / NOT APPROVED` |
| 16 | Pharmacist accountability and immutable audit | `ATTEST_PHARMACIST` | Any known state → `AUDIT_ATTESTED` | `regulator` | Hash-chained recording audit port; production adapter delegates to canonical `log_action()` | `test_behavior_16_pharmacist_accountability_immutable_audit`, `test_canonical_audit_adapter_delegates_to_canonical_writer`, `test_audit_and_domain_events_are_written_by_transitions` | `TESTED` |
| 17 | Offline replay applies once | `REPLAY_OFFLINE` | `PRESCRIPTION_VERIFIED`, `PARTIALLY_DISPENSED` or `REPLAY_APPLIED` → `REPLAY_APPLIED` | `legal_schedule`, `dose` | Canonical inbox fields, idempotency claim, deterministic conflict, canonical dispense write | `test_behavior_17_offline_replay_applies_once`, `test_duplicate_replay_cannot_double_dispense`, `test_replay_conflict_is_deterministic_not_last_write_wins` | `TESTED` |
| 18 | Domain event envelope emitted by operation, state unchanged | `EMIT_DOMAIN_EVENT` | Any known state → unchanged state (target `None`; no `EVENT_EMITTED` state exists) | `regulator` | `NationalDomainEvent` plus `emit_to_outbox()` inside `transition()`; state and canonical entity unchanged, version advances by one; unknown prior state rejected | `test_behavior_18_emit_domain_event_operation_emits_without_state_change`, `test_audit_and_domain_events_are_written_by_transitions` | `TESTED` |

Representative-state boundary: where a transition map permits multiple legal prior states (rows 7–18 as applicable), the focused suite executes a representative legal prior state for that operation and source-reviews the full mapped set. It does **not** claim exhaustive state-by-state execution of every mapped prior state. Row 18 explicitly tests a legal prior state (`PRESCRIPTION_VERIFIED`), unchanged state after the operation, and rejection of an unknown prior state.

Every rule-dependent behavior also has explicit fail-closed tests: `SyntheticPolicy.blank()` and blocked rule domains return `BLOCKED / NOT APPROVED` before writes, events or audit entries. The parametrization covers `clinical`, `legal_schedule`, `privilege` and `official_id` blocked domains.

## 5. Fail-closed transition mechanics

For each transition the service checks, in order:

1. operation allowlist and tenant match;
2. canonical expected-version guard and version equality;
3. legal prior-state map;
4. deterministic command fingerprint;
5. injected policy/rule approval;
6. canonical authorization decision;
7. replay inbox duplicate/conflict check where applicable;
8. idempotency claim;
9. canonical persistence;
10. synthetic failure injection point;
11. canonical outbox event;
12. audit record;
13. repository and database commit.

Any exception restores the repository snapshot and rolls back the database. Tests prove that an injected `after_write` failure leaves no dispense row, no extra stock movement, no event, no audit entry and the prior lifecycle state. Unknown commands, unknown payload/actor properties, unknown rule outcomes, unknown states, wrong versions and foreign tenants are rejected.

Persistence evidence is `PARTIALLY VERIFIED` only: the tests use an in-memory session/repository with snapshots and explicit commit/rollback counts. These counts prove harness-level call order and restoration only. They are **not** a PostgreSQL transaction, row-lock, isolation-level, durability or migration-built-schema proof, and no such proof is claimed.

## 6. Verification evidence

Environment: Python 3.12.13, pytest 9.2.0, pluggy 1.7.0. Evidence directory: `/tmp/opencode/wave04_b/`.

### 6.1 Ruff

Command:

```bash
RUFF_CACHE_DIR=/tmp/opencode/wave04_b/ruff_cache /home/samertts/.cache/gula-int-py312/bin/python -m ruff check backend/app/pharmacy/wave04_lifecycle.py backend/app/pharmacy/wave04_kimadia_adapter.py backend/tests/wave04_pharmacy/__init__.py backend/tests/wave04_pharmacy/support.py backend/tests/wave04_pharmacy/test_prescription_lifecycle.py backend/tests/wave04_pharmacy/test_inventory_recall_control.py backend/tests/wave04_pharmacy/test_offline_replay_events.py
```

Exit: `0`. Counts: `All checks passed!`. Warnings: `0`. Log: `/tmp/opencode/wave04_b/ruff_final.log`.

### 6.2 Focused synthetic suite

Command:

```bash
ENV=test RUNTIME_MODE=test DATABASE_URL=sqlite:// PYTHONPATH=/home/samertts/workspace/projects/gula-integration/backend:/home/samertts/workspace/projects/gula-integration /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/wave04_pharmacy -q
```

Exit: `0`. Counts: `39 passed`, `0 failed`, `1 warning`, `3.00s`. Warning: `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.` Log: `/tmp/opencode/wave04_b/focused_tests.log`.

### 6.3 Existing unmodified pharmacy modules

Command:

```bash
ENV=test RUNTIME_MODE=test DATABASE_URL=sqlite:// PYTHONPATH=/home/samertts/workspace/projects/gula-integration/backend:/home/samertts/workspace/projects/gula-integration /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_pharmacy_pos.py backend/tests/wave03_functional/test_pharmacy.py backend/tests/test_pharmacy_radiology_workflow_p0.py -q
```

Exit: `0`. Counts: `7 passed`, `0 failed`, `1 warning`, `190.95s (0:03:10)`. Warning: the same third-party `StarletteDeprecationWarning`. Log: `/tmp/opencode/wave04_b/existing_tests.log`. No existing test file was edited, skipped, filtered or weakened. No owned test changed a behavior affecting these modules: the corrections were confined to the synthetic `backend/tests/wave04_pharmacy` harness and its assertions.

### 6.4 Pre-commit (exactly ten owned files)

Command:

```bash
PRE_COMMIT_HOME=/home/samertts/.cache/pre-commit pre-commit run --files backend/app/pharmacy/wave04_lifecycle.py backend/app/pharmacy/wave04_kimadia_adapter.py backend/tests/wave04_pharmacy/__init__.py backend/tests/wave04_pharmacy/support.py backend/tests/wave04_pharmacy/test_prescription_lifecycle.py backend/tests/wave04_pharmacy/test_inventory_recall_control.py backend/tests/wave04_pharmacy/test_offline_replay_events.py docs/pharmacy-platform/WAVE04_B_PHARMACY_FUNCTIONAL_COMPLETION_2026_11_29.md docs/pharmacy-platform/WAVE04_B_KIMADIA_ADAPTER_CONTRACT_2026_11_29.md docs/pharmacy-platform/WAVE04_B_APPROVAL_REQUESTS_2026_11_29.md
```

Exit: `0`. Counts: `11` hook lines reported; `7 passed`, `4 skipped (no files to check)`, `0 failed`. Warning: `1` existing pre-commit configuration deprecation warning about the `commit` stage name for `forbid-edit-existing-migrations`; no configuration file was edited. No hook modified an owned file in this run. Log: `/tmp/opencode/wave04_b/precommit_owned_final.log`.

### 6.5 Hashes

SHA-256 of owned implementation and tests:

- `5f6a1c500c421866776b1bd44a33469274a0c3c7c7161a5d64b963539d5d6e5b` `backend/app/pharmacy/wave04_lifecycle.py`
- `26187f11384ca893b3a1d44a1d7481619da26263ef60a672390622d6e6288726` `backend/app/pharmacy/wave04_kimadia_adapter.py`
- `b734537819e94bebc235b1697e97af871158cf9be6c14cd54b073824348a12b5` `backend/tests/wave04_pharmacy/__init__.py`
- `7bdbd3928d64550fac23d98656ab1da7cf8481c93b650ffaf9b0e4945f5d895f` `backend/tests/wave04_pharmacy/support.py`
- `cc2bf37e8903828fa814d4faefa7ce4f269999baa990d4eb32c75dc256d447df` `backend/tests/wave04_pharmacy/test_prescription_lifecycle.py`
- `e50d4377e9b5c53ebfdbfce832ddb48d9991ee05d0170143113cea04a93d9a9c` `backend/tests/wave04_pharmacy/test_inventory_recall_control.py`
- `c22b14513efa3cd7ee96cc803b4778e45cd9b5cd60901d2ab4b7a14f29c871a7` `backend/tests/wave04_pharmacy/test_offline_replay_events.py`

SHA-256 of evidence logs:

- `7e8e995beb6b942867c80817910cf3a80d4b9cb10974bc60ce55e6e21f00e688` `/tmp/opencode/wave04_b/ruff_final.log`
- `6d6246c4b1dc3c3100cdd233da1d12a0f4e3649c3338278e85bb47de44138c26` `/tmp/opencode/wave04_b/focused_tests.log`
- `8ed32baa34f93a49df16ef521b19b6095e8f9f2a818a5f00f571616b39a6a789` `/tmp/opencode/wave04_b/existing_tests.log`
- `501ed33094e8adc4a225506825ea6fda2c88673c3fc4cbcc277542e712e4ce3d` `/tmp/opencode/wave04_b/precommit_owned_final.log`
- `12c8535a44a70fdfecbc9706efd3d7f2caf62d55ab3c701d5791e96ffde41f4a` `/tmp/opencode/wave04_b/protected_baseline_final.log`
- `58c749ca1b9689176fdacf416e626e1e4018d345f133cbc0ff664f80e5877d66` `/tmp/opencode/wave04_b/baseline_dirty_sha256.txt`

### 6.6 Protected-file hash comparison

Baseline: `/tmp/opencode/wave04_b/baseline_dirty_sha256.txt` (`523` pre-existing dirty/untracked paths). The earlier historical comparison in `/tmp/opencode/wave04_b/protected_hash_compare.log` recorded three concurrently changed untracked documentation files. Those files were restored before this correction; no Wave 04 B command wrote to them.

Final recheck in `/tmp/opencode/wave04_b/protected_baseline_final.log`: `523` checked, `523` identical, `0` changed, `0` missing, `0` malformed. The three restored docs now match the baseline byte-for-byte:

- `bd9e737f8e25d2760077c41ba8af78b16c586dfd765d332892b60c4a82dbea57` `PHARMACY_BLOCKER_REGISTER.md`
- `bc9e47c64a038b1acfe09d5d8f0810168290f87cd366fde52aa41e8a59422272` `PHARMACY_TEST_EVIDENCE.md`
- `5eb0ca09c08e9b03138fa68ad814c06f057ba9e6bdfed8a38b6f0d138dafc45d` `docs/pharmacy-platform/WORK_LOG.md`

They are not Wave 04 B evidence and are not approval evidence.

## 7. Status matrix

| Area | Status | Evidence boundary |
|---|---|---|
| 18 orchestration behaviors | `TESTED` | Synthetic control harness, 39/39 focused tests |
| Canonical primitive reuse | `TESTED` | Import/delegation tests and source review |
| Legal transition / idempotency / version enforcement | `TESTED` | Negative and rollback tests; representative legal prior states only |
| Rule-dependent clinical/legal/controlled decisions | `BLOCKED` / `NOT APPROVED` | Injected synthetic policy only; default policy fails closed |
| Stock balance reconciliation | `BLOCKED` / `NOT APPROVED` | `create_movement()` inserts a movement only; no `StockLevel` adjustment rule |
| Controlled-custody row/ledger | `BLOCKED` / `NOT APPROVED` | Audit/event metadata only; no custody port, row or regulator report |
| Domain-event state semantics | `TESTED` | `EMIT_DOMAIN_EVENT` emits through canonical outbox with unchanged state; no `EVENT_EMITTED` state |
| Canonical audit writer delegation | `TESTED` | Dedicated adapter test; no production audit assertion |
| PostgreSQL transaction and migration-built schema | `PARTIALLY VERIFIED` | In-memory snapshot/commit/rollback counts only; not transaction, row-lock or durability proof |
| Existing pharmacy regression modules | `TESTED` | 7/7 unmodified tests |
| KIMADIA contract | `PROPOSED` / `BLOCKED` / `NOT APPROVED` | Synthetic v1 contract only, no transport |
| Program release | `BLOCKED` / `NOT APPROVED` | HOLD preserved; no gate awarded |

## 8. Residuals

1. D-021 clinical-safety approval is absent; no clinical rule is approved.
2. F-083 pharmacy-to-EHR direct write and the ADR-D/ADR-B ownership boundary remain open.
3. Migration/NR-003 and NR-012 remain owner-gated; no migration was created or executed.
4. ADR-J/D-012 offline durability remains unresolved; canonical offline queue and LWW default are unchanged.
5. Controlled medicines, cold chain and recall require regulator/quality/legal decisions; no schedule, temperature rule, custody row, notification contract or witness ledger was invented. Controlled-custody behavior here is metadata only and remains `BLOCKED / NOT APPROVED` as a controlled-substance control.
6. Stock balance reconciliation is `BLOCKED / NOT APPROVED`: the operation records a canonical movement only and does not change `StockLevel`.
7. Event naming and producer ownership for dispense events require the canonical event contract owner.
8. KIMADIA requires a named external contract owner and Legal/Privacy/Security/Architecture review; no endpoint or credential exists.
9. Production PostgreSQL, row locks, isolation, durability, strict migration-built tests and Program Director release remain `PARTIALLY VERIFIED` or `BLOCKED` as stated above.
10. Exhaustive execution of every mapped prior state is `PARTIALLY VERIFIED`; focused tests use representative legal prior states and source-review the full maps.
11. The three restored documentation files noted in §6.6 are unchanged and are not treated as Wave 04 B approval evidence.

## 9. Final preservation and hold declaration

Final protected-path recheck is recorded in `/tmp/opencode/wave04_b/protected_baseline_final.log`: `523` checked, `523` identical, `0` changed, `0` missing, `0` malformed. No `git add`, commit, checkout, reset, clean, stash, hook bypass, force-push, production connection or network write was performed. Nothing was staged or committed.

The implementation is `IMPLEMENTED` and `TESTED` only as a synthetic engineering slice. It is `BLOCKED / NOT APPROVED` for clinical, legal, regulatory, integration and release purposes. **HOLD remains in force; no gate is awarded; no clinical or legal approval is claimed.**
