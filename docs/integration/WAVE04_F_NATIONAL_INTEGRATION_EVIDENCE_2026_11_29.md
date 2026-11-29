# Wave 04 Workstream F — National Integration Evidence Record

Date: 2026-11-29
Mission: `GULA-MASTER-EXECUTION-2026-001` Wave 04 Workstream F
Program posture: `HOLD` — this record provides synthetic development evidence only. It does **not** award a gate and makes **no** production, clinical, legal, government, certification or regulatory-approval claim.

## 1. Scope, ownership and disposition

Work was performed only in the owned paths listed below. No canonical module, migration, workflow, governance document, Wave 03 file, security/dependency document or pre-existing dirty/untracked file was edited, staged, committed, reset, cleaned or checked out by this workstream.

Owned files created:

1. `backend/tests/wave04_workstream_f/__init__.py`
2. `backend/tests/wave04_workstream_f/conftest.py`
3. `backend/tests/wave04_workstream_f/support.py`
4. `backend/tests/wave04_workstream_f/adapters/__init__.py`
5. `backend/tests/wave04_workstream_f/adapters/audit_trace_probe.py`
6. `backend/tests/wave04_workstream_f/adapters/canonical_db_adapter.py`
7. `backend/tests/wave04_workstream_f/adapters/domain_event_capture.py`
8. `backend/tests/wave04_workstream_f/adapters/gateway_failure_probe.py`
9. `backend/tests/wave04_workstream_f/adapters/offline_replay_probe.py`
10. `backend/tests/wave04_workstream_f/test_authorization_decision_contract.py`
11. `backend/tests/wave04_workstream_f/test_cross_domain_journey.py`
12. `backend/tests/wave04_workstream_f/test_event_audit_replay_contract.py`
13. `backend/tests/wave04_workstream_f/test_gateway_failure_contract.py`
14. `backend/tests/wave04_workstream_f/test_identity_linkage.py`
15. `docs/integration/wave04_workstream_f/README.md`
16. `docs/integration/WAVE04_F_NATIONAL_INTEGRATION_EVIDENCE_2026_11_29.md`

Starting disposition: `NOT VERIFIED`.

Final disposition: `VERIFIED WITH RESIDUALS` for synthetic, in-memory functional evidence only. Gate disposition: `NOT APPROVED`. The governing `HOLD` posture is unchanged.

## 2. Verification commands, exits, counts and warnings

All commands were run from the repository root
`/home/samertts/workspace/projects/gula-integration` with
`/home/samertts/.cache/gula-int-py312/bin/python`.

### 2.1 Focused Workstream F suite

Command:

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/wave04_workstream_f -q
```

Result: `25 passed, 7 warnings in 2.95s`. Exit code: `0`.

Counts: `25` collected, `25` passed, `0` failed, `0` errors, `0` skipped, `0` xfailed, `7` warnings.

Warnings emitted, not filtered:

1. `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.` Source: installed `fastapi/testclient.py:1`.
2. `DeprecationWarning: datetime.datetime.utcnow() is deprecated ...` Source: canonical `backend/app/national/services/citizen_service.py:75`. Raised in six tests: `test_cross_domain_journey_end_to_end`, `test_citizen_emissions_are_captured_and_bridged_to_kernel_bus`, `test_dedup_absence_and_tenant_assertions_are_real`, `test_audit_reference_correlates_domain_event`, `test_recovery_job_recovers_after_one_synthetic_handler_failure`, `test_citizen_registration_emits_real_event_and_links_citizen`.

Artifact: `/tmp/opencode/wave04_f/focused_pytest.log`.

### 2.2 Wave 03 regression suite

Command:

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/wave03_functional -q
```

Result: `9 passed, 2 warnings in 1.55s`. Exit code: `0`.

Counts: `9` collected, `9` passed, `0` failed, `0` errors, `0` skipped, `0` xfailed, `2` warnings. Wave 03 files were not edited.

Warnings emitted, not filtered:

1. The same installed `fastapi/testclient.py:1` `StarletteDeprecationWarning`.
2. The same canonical `citizen_service.py:75` `DeprecationWarning`, reached by `test_national_identity_mpi_synthetic_slice`.

Artifact: `/tmp/opencode/wave04_f/wave03_regression_pytest.log`.

### 2.3 Ruff

Command:

```bash
/home/samertts/.cache/gula-int-py312/bin/python -m ruff check backend/tests/wave04_workstream_f
```

Result: `All checks passed!`. Exit code: `0`.

Artifact: `/tmp/opencode/wave04_f/ruff.log`.

### 2.4 Pre-commit on exactly the owned files

Command (all fifteen pre-evidence owned files, no `--all-files`):

```bash
/home/samertts/.local/bin/pre-commit run --files \
  backend/tests/wave04_workstream_f/__init__.py \
  backend/tests/wave04_workstream_f/conftest.py \
  backend/tests/wave04_workstream_f/support.py \
  backend/tests/wave04_workstream_f/adapters/__init__.py \
  backend/tests/wave04_workstream_f/adapters/audit_trace_probe.py \
  backend/tests/wave04_workstream_f/adapters/canonical_db_adapter.py \
  backend/tests/wave04_workstream_f/adapters/domain_event_capture.py \
  backend/tests/wave04_workstream_f/adapters/gateway_failure_probe.py \
  backend/tests/wave04_workstream_f/adapters/offline_replay_probe.py \
  backend/tests/wave04_workstream_f/test_authorization_decision_contract.py \
  backend/tests/wave04_workstream_f/test_cross_domain_journey.py \
  backend/tests/wave04_workstream_f/test_event_audit_replay_contract.py \
  backend/tests/wave04_workstream_f/test_gateway_failure_contract.py \
  backend/tests/wave04_workstream_f/test_identity_linkage.py \
  docs/integration/wave04_workstream_f/README.md
```

Result: `check for merge conflicts`, `fix end of files`, `trim trailing whitespace`, `check for added large files`, `detect private key` and `byte-compile changed backend python files` passed; the other repository hooks reported `(no files to check)Skipped`. Exit code: `0`. No hook modified an owned file. The pre-commit run emitted a repository-config warning that hook `forbid-edit-existing-migrations` uses deprecated stage names; this is unrelated to the owned files and was not suppressed.

Artifact: `/tmp/opencode/wave04_f/precommit_owned.log`. The evidence document was checked separately after finalisation; artifact: `/tmp/opencode/wave04_f/precommit_evidence_doc.log`.

### 2.5 No skip, xfail, filter, deselection or weakened assertion

Command:

```bash
grep -R -n -E 'pytest\.mark\.(skip|xfail)|pytest\.skip|pytest\.xfail|filterwarnings|or True|and True|>= 0|assert True|[[:space:]]pass$' backend/tests/wave04_workstream_f --include='*.py'
```

Result: no output (`NO_MATCHES`). Exit code: `0` after the no-match case was normalised in the capture wrapper. No skip/xfail marker, warning filter, `or True`, `and True`, `>= 0`, `assert True` or bare `pass` exists in the owned Python files. `pytest.mark.asyncio` is used only for canonical async service calls.

Artifact: `/tmp/opencode/wave04_f/weak_assertion_scan.log`.

## 3. Independent-review disposition

| Criterion | Disposition |
|---|---|
| Owned paths only; no staging or commit | VERIFIED |
| Focused suite exact command, exit `0`, `25` passed, `7` unsuppressed warnings | VERIFIED |
| Wave 03 regression exact command, exit `0`, `9` passed, `2` unsuppressed warnings | VERIFIED |
| Ruff and pre-commit on owned files | VERIFIED |
| No skip, xfail, filter, deselection or weakened assertion | VERIFIED |
| Canonical `AuthorizationDecisionService`/`AuthorizationService` are the only authorization authorities used | VERIFIED; Health Core authorization engine not used |
| Real citizen emissions captured and explicitly bridged into canonical kernel bus | VERIFIED WITH RESIDUALS (test-local bridge, in-memory bus) |
| Canonical decisions, transitions, mappers and replay verdicts; adapters only at seams | VERIFIED WITH RESIDUALS |
| Tenant isolation, denial, duplicate, stale-version, invalid-transition and failure paths asserted | VERIFIED WITH RESIDUALS |
| Real database, row lock, broker, HTTP endpoint, mobile device or production credential claimed | NOT CLAIMED |
| Gate, production, clinical, legal, government, certification or regulatory approval claimed | NOT CLAIMED |
| Overall gate disposition | `NOT APPROVED`; `HOLD` unchanged |

## 4. Fifteen-surface proof matrix

Status vocabulary: `IMPLEMENTED`, `TESTED`, `PARTIALLY VERIFIED`, `PROPOSED`, `BLOCKED`, `NOT APPROVED`. `TESTED` means canonical behaviour was exercised with strict assertions at the stated simulated boundary; it never means production verification.

| # | Surface | Canonical authority / seam exercised | Owned proof and negative path | Boundary label | Status |
|---|---|---|---|---|---|
| 1 | National identity / MPI | `app.services.mpi.canonical_service` (`find_or_create_canonical`, `link_citizen`, `link_patient`, `merge_canonicals`) | Idempotent canonical creation, link lookup, conflicting duplicate link, rollback, tenant-partitioned rows | `IN_MEMORY_SIMULATION` | TESTED |
| 2 | Citizen registration and event emission | `app.national.services.citizen_service.CitizenService` | Real `national.citizen.created` and `national.health_number.assigned` emissions captured from `shared.events`; payload ids/correlation asserted | `IN_MEMORY_BRIDGE_FROM_REAL_DOMAIN_EMISSION` | TESTED |
| 3 | Authorization decisions | `app.identity.services.authorization_service.AuthorizationService`, `app.identity.services.authorization_decision.AuthorizationDecisionService` | Allow, missing permission, cross-tenant, scope mismatch, internal failure, PHI-permission conflict; canonical audit references asserted | `IN_MEMORY_SIMULATION` | TESTED |
| 4 | EHR clinical read gate | `app.ehr.clinical_read_gate.ClinicalEhrReadGate`, `ClinicalPolicyEvaluator` | Exact legacy-lab/national-facility bridge, assignment and policy allow; facility mismatch denies with `facility_scope_mismatch`; allow/deny audit actions asserted | `IN_MEMORY_SIMULATION` | PARTIALLY VERIFIED |
| 5 | LIMS state machine and result workflow | `app.lims.services.OrderService/SpecimenService/ResultService`, `app.lims.state_machine` | Full `registered → … → validated` specimen path; invalid reverse transition raises canonical HTTP 409; result auto-validation asserted | `IN_MEMORY_SIMULATION` | TESTED |
| 6 | FHIR R4 mapping / read-only exchange | `app.lims.fhir_mappers`, `app.integration.fhir_r4_exchange.SyntheticFHIRReadOnlyExchange` | `Specimen`, `Observation`, synthetic bundle and allow-decision audit asserted; no network FHIR endpoint | `SIMULATED` | TESTED |
| 7 | National pharmacy inventory | `app.pharmacy.inventory.StockAdjustmentService` | Real stock quantity mutation, movement/batch bookkeeping, canonical audit actions; no pharmacy bus emission claimed | `IN_MEMORY_SIMULATION` | PARTIALLY VERIFIED |
| 8 | Public Health case workflow | `app.public_health.application.service.PublicHealthService` | Real case insert and tenant-scoped list query; no declaration or event emission claimed | `IN_MEMORY_SIMULATION` | PARTIALLY VERIFIED |
| 9 | Notification delivery boundary | `app.notifications.service.NotificationService`, `get_sender` seam | Synthetic sender fails once then succeeds; canonical circuit/service result asserted; no SMTP/FCM/SMS/WhatsApp call | `SIMULATED` | PARTIALLY VERIFIED |
| 10 | Kernel event bus / inbox / recovery | `app.kernel.event_bus` (`EventBus`, `InboxPattern`, `RecoveryEngine`) | Captured real emission bridged once, delivered once, duplicate suppressed, tenant assertion rejects foreign scope, recovery succeeds after one synthetic handler failure | `IN_MEMORY_BRIDGE_FROM_REAL_DOMAIN_EMISSION` | PARTIALLY VERIFIED |
| 11 | Audit chain and correlation | `app.services.audit_service.log_action`/`verify_audit_chain`, `app.identity.services.audit_service.AuditService` | Canonical chain verified over EHR/LIMS/pharmacy calls; canonical identity audit reference correlated with test-local chain | `TEST_LOCAL_CHAIN` plus `IN_MEMORY_SIMULATION` | PARTIALLY VERIFIED |
| 12 | Offline replay and conflict decisions | `app.health_core.integration.offline` (`OfflineOutbox`, `ReplayJournal`, `replay`) | `APPLIED`, `DUPLICATE`, stale/gapped `CONFLICT`, event-id reuse rejected, cross-tenant enqueue rejected; no silent last-write-wins | `IN_MEMORY_REPLAY` | TESTED |
| 13 | Gateway failure primitives | `app.kernel.gateway` circuit breaker, rate limiter, router, validator, health router; `shared.circuit_breaker` | Synthetic fault opens/short-circuits breaker, half-open success closes it, rate/validation/route failures fail closed, retry-safe recovery; no HTTP client | `IN_MEMORY_SYNTHETIC_FAULT` | PARTIALLY VERIFIED |
| 14 | Observability | `app.services.metrics_service`, `shared.observability.tracer.Tracer` | Synthetic request/security counters rendered; trace context injected/extracted with fixed synthetic trace id; no scrape endpoint or exporter | `SIMULATED` | PARTIALLY VERIFIED |
| 15 | Citizen mobile offline / consent / emergency | `app.citizen_platform.offline.CitizenOfflineService`, `ConsentEngine`, `EmergencyAccessService` | Offline action queued and synced; consent grant/revoke and emergency grant/revoke flip real in-memory state; no device or push network | `SIMULATED` | PARTIALLY VERIFIED |

## 5. Cross-cutting controls and explicit gaps

| Control / gap | Evidence | Status |
|---|---|---|
| Canonical provider registry checked; no duplicate identity/MPI, authorization, audit, event, notification or gateway namespace created in owned files | `test_shared_core_catalog_proves_no_duplicate_system_was_created`; `SHARED_CORE_CATALOG` providers resolve to existing repository paths | IMPLEMENTED |
| Real database persistence, row locks and cross-process transaction isolation | Deliberately not simulated as real; adapter records lock requests and snapshots only | PROPOSED |
| Public-health declaration creation (`declared_by`) | No canonical service writer exists; Wave 03 residual preserved; alerts are not represented as declarations | BLOCKED |
| Pharmacy kernel event emission and pharmacy-specific offline protocol | No canonical emitter/protocol exists; generic replay boundary only | BLOCKED |
| Overall Wave 04 Workstream F gate | Synthetic in-memory evidence only; independent review required | NOT APPROVED |

Two event systems coexist in the repository and were selected explicitly: national services emit through `shared.events`, while `app.kernel.event_bus` supplies delivery/inbox/recovery primitives. The bridge is test-local, labelled and built only from captured real payloads; it is not production wiring.

## 6. Boundary and safety controls

- All identifiers are opaque `SYN-W04F-*`/`SYN-*` tokens. No real PHI, Iraqi identity data, government credential, patient record, deployment endpoint or production setting is used.
- No network call, database connection, broker, HTTP client, mobile device, push service, SMTP/FCM/SMS/WhatsApp transport or external AI API is activated.
- The canonical `AuthorizationDecisionService` is the sole decision engine in Workstream F. The synthetic Health Core `AuthorizationEngine` is not used.
- `ClinicalEhrReadGate`, LIMS services, MPI services, audit services, replay primitives, pharmacy inventory, public-health case service, notification service and gateway primitives are called directly.
- Fakes replace only session/store, audit-writer seam, sender seam, event bridge and synthetic fault injection boundaries.
- Commit, flush, rollback and lock counts are recorded explicitly; no durable or row-lock claim is made.
- Public-health declaration creation and official verification grants are not claimed.
- The tests are unwired from production routes, factories, migrations and startup paths. No canonical file was changed.

## 7. Checksum evidence

Baseline snapshots were captured before edits; final snapshots were regenerated over the exact baseline path lists. Commands:

```bash
cut -c67- /tmp/opencode/wave04_f/baseline_dirty_sha256.txt > /tmp/opencode/wave04_f/baseline_dirty_paths.txt
cut -c67- /tmp/opencode/wave04_f/baseline_all_sha256.txt > /tmp/opencode/wave04_f/baseline_all_paths.txt
# For each listed path: sha256sum "$path" when present, otherwise MISSING.
diff -u /tmp/opencode/wave04_f/baseline_dirty_sha256.txt /tmp/opencode/wave04_f/final_dirty_sha256.txt
diff -u /tmp/opencode/wave04_f/baseline_all_sha256.txt /tmp/opencode/wave04_f/final_all_sha256.txt
```

Results:

- Baseline dirty snapshot: `528` entries; final dirty snapshot: `528` entries; `5` pre-existing dirty paths have different hashes at final comparison. These paths are `scripts/artifact_integrity_wave04.py`, `scripts/dependency_upgrade_plan_wave04.py`, `scripts/parity_disposition_analyzer.py`, `scripts/tests/test_artifact_integrity_wave04.py`, `scripts/tests/test_dependency_upgrade_plan_wave04.py`. They are outside the owned set and were not edited by this workstream.
- Baseline protected-area snapshot: `3534` entries; final protected-area snapshot: `3534` entries; `14` paths have different hashes at final comparison, all outside the owned set: `backend/app/citizen_platform/identity.py`, `backend/app/core/legacy_bridge.py`, `backend/app/identity/lifecycle/routes.py`, `backend/app/identity/lifecycle/services.py`, `backend/app/notifications/service.py`, `backend/app/services/governance/identity_governance.py`, `backend/tests/test_parity_disposition_analyzer.py`, `scripts/artifact_integrity_wave04.py`, `scripts/dependency_upgrade_plan_wave04.py`, `scripts/parity_disposition_analyzer.py`, `scripts/tests/test_artifact_integrity_wave04.py`, `scripts/tests/test_dependency_upgrade_plan_wave04.py`, `shared/notifications/sender.py`, `shared/notifications/template.py`. These are concurrent non-F changes, not F edits.
- No owned Workstream F path appears in either baseline snapshot. `git status --short --untracked-files=all` over the owned paths reports `16` entries, all untracked (`??`), with no staged entry. No commit was made.

Hash summary:

| Artifact | SHA-256 |
|---|---|
| `HEAD` | `7f87ba2bd419ee63f26aa01502ea6c9525bc026b` |
| `/tmp/opencode/wave04_f/baseline_dirty_sha256.txt` | `24364286acafa119c0351572c0fd7eae13eaf0873fb9d192efa34a756b5d6e9d` |
| `/tmp/opencode/wave04_f/final_dirty_sha256.txt` | `d14454faec570045d3b5fc374359a33aaa36d13aeb2269a5b65e811dc5a024d8` |
| `/tmp/opencode/wave04_f/baseline_all_sha256.txt` | `65bfd48346445d599cd6ccde5863f4d8bf0ccaf17d8953249b449b0ef407728d` |
| `/tmp/opencode/wave04_f/final_all_sha256.txt` | `dd586f1dfcba5fb082d560bfd63794e24fc7e58d27e0a7233d8afbe30aefad3a` |
| `/tmp/opencode/wave04_f/baseline_vs_final_dirty.diff` | `c97df1ccfca9286096aa7cc2caf8346dc29933e9a9ec20fa72dec426303cb2d5` |
| `/tmp/opencode/wave04_f/baseline_vs_final_all.diff` | `c637208e3b8edd86b1ccd85462427e5038597d7172fcc8942d2e06ebed6b90ec` |
| `/tmp/opencode/wave04_f/final_owned_sha256.txt` | `45ae39c6234bafc206183a4c693ee6d931d9dc709b6cd4f03686b4135e9722c2` |

Owned source and README SHA-256 values (also in
`/tmp/opencode/wave04_f/owned_source_sha256.txt`):

| File | SHA-256 |
|---|---|
| `backend/tests/wave04_workstream_f/__init__.py` | `91b5dc3b62287f32163b71e62a684c73dec3f0377ce7518aeb9913d6ff815ff4` |
| `backend/tests/wave04_workstream_f/conftest.py` | `2c68ba2a92a014a25ed41860fe07f07c032d15026ebad965a5993d462ff01343` |
| `backend/tests/wave04_workstream_f/support.py` | `497d565d1fa7dad63c7ee12f66cfd6cf20ae41194ae65c1fb1f1a3d4ed8bb1c9` |
| `backend/tests/wave04_workstream_f/adapters/__init__.py` | `7e5337cf63b297a3f8a352be9e1b8ddf376b2223e4b5cc14e0e4721615d0818c` |
| `backend/tests/wave04_workstream_f/adapters/audit_trace_probe.py` | `159841c961e282a17ce28ccbb80f7cde3bb34966897f4eb2782a33f19db698ba` |
| `backend/tests/wave04_workstream_f/adapters/canonical_db_adapter.py` | `ca41848231a724764d784f61a7dbb47c1608f1d3692e3b85f7a81f5abb083ae7` |
| `backend/tests/wave04_workstream_f/adapters/domain_event_capture.py` | `6973caa21d1306ee95da620e88b16eadbf02e9a961d2c80237519a01c10a9e89` |
| `backend/tests/wave04_workstream_f/adapters/gateway_failure_probe.py` | `88b707772dfaca0ff67a52c29227d443728c89a74fdc51babb4ea6a39c994cdb` |
| `backend/tests/wave04_workstream_f/adapters/offline_replay_probe.py` | `24e4d1e88fc9effe76af04178c7f66772c8f48c829250f5cf3c7b51dc0e25d3d` |
| `backend/tests/wave04_workstream_f/test_authorization_decision_contract.py` | `fc5d8f783c746e4ea6cfafc84cf4abb652a86ea1a1b71f9c72b49e6ee8c7868f` |
| `backend/tests/wave04_workstream_f/test_cross_domain_journey.py` | `0f99d8e5e90de56fe0aff1c5b88c9c395285aa003277e90eac220290129112b8` |
| `backend/tests/wave04_workstream_f/test_event_audit_replay_contract.py` | `cb8a6100600d4d5c3c0fe47f9ae8ee68089402d9698473247a1f71dedd28d2f3` |
| `backend/tests/wave04_workstream_f/test_gateway_failure_contract.py` | `ab00a9fc6a8a3f3600ce2fdd8af7213ba21c81843058b56a5795b8d26c5f9d03` |
| `backend/tests/wave04_workstream_f/test_identity_linkage.py` | `86feaa23fee2c1b41a63eb443530fb8a645a6bb53551e935e3f88036a039d0c8` |
| `docs/integration/wave04_workstream_f/README.md` | `1e083e02c99165122de8a4d051ec5a0076e0e2388aca41dbcddb608179abcc60` |

`/tmp/opencode/wave04_f/final_owned_sha256.txt` is the combined manifest of the owned source/README files and the verification artifacts. The evidence document's own final hash is recorded separately in `/tmp/opencode/wave04_f/final_evidence_sha256.txt` to avoid a self-referential hash claim.

## 8. Residuals and explicit blockers

1. `BLOCKED` — Public-health declaration creation: no canonical workflow writes `declared_by`; this evidence does not claim a declaration.
2. `BLOCKED` — Pharmacy kernel event emission and pharmacy-specific offline safeguards: no canonical emitter/protocol exists; only the generic replay boundary is proven.
3. `PROPOSED` — Real database persistence, row locks, durable event log and cross-process transaction tests require separate ownership and infrastructure.
4. Residual — Event bridges translate real domain emissions into kernel envelopes; they are test-boundary adapters, not production wiring.
5. Residual — All persistence, broker, device and notification behavior is process-local and simulated; no production availability or durability claim is made.
6. Residual — The two event bus systems coexist; this workstream does not merge or migrate them.
7. Residual — The owned package is unwired from production routes, factories and startup paths.
8. Residual — Concurrent non-F checksum diffs are preserved in the artifacts; they were not edited or reverted by this workstream.
9. Standing program blocker — The platform remains at `HOLD`; certification/gate award remains `NOT APPROVED`. This document does not change that status.

## 9. Independent review required before any future gate discussion

- Confirm the exact owned-path count (`16`), untracked status and absence of staged changes or commits.
- Confirm that no canonical, migration, workflow, governance, Wave 03, security/dependency or pre-existing path was modified by F.
- Confirm that authorization verdicts came only from canonical `app/identity` services and that the Health Core synthetic authorization engine was not used.
- Confirm that every bridged kernel event corresponds to a real captured domain emission and that the bridge source is labelled.
- Confirm that `PARTIALLY VERIFIED` rows are understood as canonical behaviour at simulated boundaries, not production proof.
- Confirm the `PROPOSED`, `BLOCKED` and `NOT APPROVED` items remain open.
- Confirm both unsuppressed warning classes are acceptable under the applicable dependency policy.
- Do not award a gate on this evidence alone.
