# Wave 03 Synthetic Functional Slices — Evidence Record

Date: 2026-11-29
Mission: `GULA-MASTER-EXECUTION-2026-001` Wave 03
Program posture: `HOLD` — this record provides synthetic development evidence only. It does **not** award a gate and makes **no** production, clinical, legal, government, certification or regulatory-approval claim.

## 1. Scope and ownership

Work was performed only under the authorized paths:

- New test package: `backend/tests/wave03_functional/`
- New evidence document: `docs/integration/WAVE03_FUNCTIONAL_SLICES_2026_11_29.md`

No production file, workflow, manifest, migration, ledger, security document, pharmacy document, dependency document or pre-existing dirty/untracked path was modified. No production change was needed; no ownership escalation or STOP was triggered for this work. Nothing was committed or pushed.

Baseline verification before edits:

```text
HEAD: ff194e057e1a63d803ee36fc155b1c4d99912d2b
backend/tests/wave03_functional: MISSING
docs/integration/WAVE03_FUNCTIONAL_SLICES_2026_11_29.md: MISSING
```

The baseline HEAD was saved to `/tmp/opencode/wave03_status_baseline.txt` outside the repository. The volatile whole-repository status count is intentionally not recorded here.

Final ownership verification:

```bash
git rev-parse HEAD
git status --short --untracked-files=all -- backend/tests/wave03_functional docs/integration/WAVE03_FUNCTIONAL_SLICES_2026_11_29.md | wc -l
```

```text
ff194e057e1a63d803ee36fc155b1c4d99912d2b
12
```

HEAD did not change. The exact owned-path count is `12`: eleven test-package files plus this evidence document.

## 2. Files created

Test-local files under `backend/tests/wave03_functional/`:

| File | Role |
|---|---|
| `__init__.py` | Synthetic-only package declaration |
| `conftest.py` | Function-scoped synthetic fixtures; canonical authorization fixture for slices 4–8 |
| `support.py` | Canonical authorization guard, hash-chained authorization audit, thin DB/audit/sync/event-boundary fakes, and shared assertions |
| `test_platform_core.py` | Platform Core slice and in-memory persistence-fake semantics test |
| `test_lims.py` | LIMS slice |
| `test_ehr.py` | EHR slice |
| `test_national_identity_mpi.py` | National identity / MPI slice |
| `test_pharmacy.py` | National pharmacy / e-prescription slice |
| `test_public_health.py` | Public Health slice |
| `test_interoperability.py` | Interoperability slice |
| `test_citizen_mobile.py` | Citizen / mobile slice |

Evidence file:

- `docs/integration/WAVE03_FUNCTIONAL_SLICES_2026_11_29.md`

## 3. Verification commands, exits, counts and warnings

### 3.1 Ruff

Command:

```bash
/home/samertts/.cache/gula-int-py312/bin/python -m ruff check backend/tests/wave03_functional
```

Result:

```text
All checks passed!
```

Exit code: `0`

### 3.2 Pytest

Command:

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/wave03_functional
```

Result:

```text
collected 9 items
9 passed, 2 warnings in 1.81s
```

Exit code: `0`

Counts: `9` collected, `9` passed, `0` failed, `0` errors, `0` skipped, `0` xfailed, `2` warnings.

Warnings emitted, not filtered:

1. `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.`
   Source: installed `fastapi/testclient.py:1`. Pre-existing third-party dependency warning.
2. `DeprecationWarning: datetime.datetime.utcnow() is deprecated and scheduled for removal in a future version. Use timezone-aware objects to represent datetimes in UTC: datetime.datetime.now(datetime.UTC).`
   Source: canonical `app/national/services/citizen_service.py:75`, reached by the synthetic citizen-registration workflow. No warning filter was added.

### 3.3 No skip, xfail, filter or weakening check

Command:

```bash
grep -R -n -E 'skip|xfail|filterwarnings|pytest\.mark|or True|>= 0' backend/tests/wave03_functional --include='*.py' || true
```

Result: no output. No skip marker, xfail marker, warning filter, `or True` tautology or `>= 0` tautological commit assertion exists in the owned test package.

## 4. Independent-review disposition

Starting disposition: `NOT VERIFIED`.

Final disposition: `VERIFIED WITH RESIDUALS` for synthetic, in-memory functional evidence only. This is **not** a gate award. The residual and blocked items in section 7 remain open for independent review, and the governing `HOLD` posture is unchanged.

| Review criterion | Disposition |
|---|---|
| Owned paths only, HEAD unchanged, exact count `12` | VERIFIED |
| Ruff and pytest rerun with exact commands, exits, counts and warnings recorded | VERIFIED |
| Slices 4–8 use canonical `AuthorizationService`, not Health Core `AuthorizationEngine`, as authority | VERIFIED |
| Authorization is enforced at the owned slice boundary before protected operations | VERIFIED |
| Negative, unauthenticated, foreign-tenant and tenant-isolation tests present | VERIFIED WITH RESIDUALS (tenant checks are synthetic/in-memory) |
| Domain decisions come from canonical `app` modules; fakes are seam-only | VERIFIED WITH RESIDUALS |
| Event assertions use real domain emissions bridged through the canonical bus/store, or assert actual absence | VERIFIED WITH RESIDUALS |
| Fake persistence has meaningful in-memory ordering, lock, commit and rollback semantics | VERIFIED for in-memory behavior only; no database claim |
| Pharmacy requested behaviors covered | VERIFIED WITH RESIDUALS (generic offline boundary only) |
| Public-health alert vs declaration boundary covered | BLOCKED for declaration creation; alert behavior VERIFIED WITH RESIDUALS |
| No skip, xfail, warning filter or weakening assertion | VERIFIED |
| Gate, production, clinical, legal, government, certification or regulatory claim | NOT MADE |

## 5. Per-slice coverage matrix

| # | Slice / evidence path | Authority path | Canonical surfaces and domain decisions | Negative / isolation evidence | Event evidence | Residual / status |
|---|---|---|---|---|---|---|
| 1 | Platform Core — `test_platform_core.py` (two tests) | Health Core `AuthorizationEngine` inside its declared synthetic boundary | `AuthorizedHealthCore`, authorization audit chain, `EventBus`/`EventStore`, `OfflineOutbox`, `ReplayJournal`, in-memory `order_by`/`with_for_update`/commit/rollback semantics | Denied decision, foreign-tenant replay journal, rollback restores committed snapshot | Actual Health Core `DomainEvent` records bridged to canonical bus/store; tenant-scoped assertions | VERIFIED WITH RESIDUALS: in-memory only; Health Core authority is not used for slices 4–8 |
| 2 | LIMS — `test_lims.py` | Health Core `AuthorizationEngine` inside its declared synthetic boundary | Health Core lab workflow, tenant/resource contexts, authorization audit | Denied action and tenant-scoped resource context | Actual Health Core `DomainEvent` records bridged to canonical bus/store | VERIFIED WITH RESIDUALS: synthetic lab data only |
| 3 | EHR — `test_ehr.py` | Health Core `AuthorizationEngine` inside its declared synthetic boundary | Clinical record workflow, FHIR-shaped aggregation, authorization audit | Denied action and foreign tenant | Actual Health Core `DomainEvent` records bridged to canonical bus/store | VERIFIED WITH RESIDUALS: synthetic record data only |
| 4 | National identity / MPI — `test_national_identity_mpi.py` | Canonical `AuthorizationService.has_permission` guard before protected operations | `normalize_national_id`, `hash_national_id`, `nid_hash_candidates`, `NationalIdentityGateway` in `STUB`/`NON_CRITICAL`, canonical MPI `find_or_create_canonical`/`link_citizen`, `CitizenService.register_citizen` | Unauthenticated and foreign-actor denial; conflicting canonical link raises `ConflictError`; denied actor emits no event and performs no citizen mutation | Two real `CitizenService.register_citizen` shared-bus events bridged into canonical kernel bus/store; tenant-scoped | VERIFIED WITH RESIDUALS: no official verification grant; STUB policy preserved |
| 5 | National pharmacy / e-prescription — `test_pharmacy.py` | Canonical `AuthorizationService.has_permission` guard before each protected operation | `PharmacyService` prepare/verify/complete/partial/cancel/renew, distinct verifier, `ClinicalCommandGuard.require_expected_version`, `ExpiryMonitoringService`, `RecallService`, `DispensingConfirmation`, `PharmacyAuditTrail`, generic `OfflineOutbox`/`ReplayJournal` | Unauthenticated and foreign-actor denial; foreign lab cannot load queue; same-person verification denied; stale version, expired and quarantined batches fail closed; replay duplicate detected | No canonical pharmacy bus emission exists; `assert_no_events` records actual absence | VERIFIED WITH RESIDUALS: canonical bus emission BLOCKED; pharmacy-specific offline protocol BLOCKED (generic boundary exercised); no legal schedule, dose or official API invented |
| 6 | Public Health — `test_public_health.py` | Canonical `AuthorizationService.has_permission` guard before each protected operation | `PublicHealthService.analyze_surveillance`, `detect_outbreak_cluster`, `raise_alert`, `update_alert_status`, `report_case`, `publish_report`, list/stat queries; AI-fabric surveillance and outbreak detection with five synthetic cases | Unauthenticated, foreign-actor and foreign-region negatives; automation principal denied `public_health.outbreak.declare`; `declared_by` remains empty after a `declared_over` status transition | `PublicHealthService` has no `_emit` call sites; `assert_no_events` records actual absence | BLOCKED for declaration creation: no canonical workflow writes `declared_by`; investigating/outbreak alerts are not declarations. Alert/signal behavior VERIFIED WITH RESIDUALS |
| 7 | Interoperability — `test_interoperability.py` | Canonical `AuthorizationService.has_permission` guard before adapter calls | `AdapterBase`, `TrustDomain`, `InteropPrincipal`, `CircuitBreaker`, `SyntheticFHIRReadOnlyExchange`, canonical `InteropAuditEvent` shape, read-only synthetic FHIR bundle | Missing principal permission, outside-manifest capability, tenant mismatch and circuit-open failures; opaque input/output hashes only | Seven real adapter `InteropAuditEvent` emissions bridged to canonical bus/store; audit metadata and dispositions matched | VERIFIED WITH RESIDUALS: test-local leaf adapter; no institutional endpoint; bridge envelope is synthetic but every payload value comes from the emitted audit record |
| 8 | Citizen / mobile — `test_citizen_mobile.py` | Canonical `AuthorizationService.has_permission` guard before each protected operation | `ConsentEngine`, `PrivacyDashboard`, `DataSharingControls`, `AccessLogs`, `EmergencyBreakGlass`, `CitizenOfflineService`, `OfflineSyncEngine`, `FailingSyncService` seam | Unauthenticated and foreign-actor denial; revocation removes access; foreign citizen has no consent/cache/offline state; injected sync failure remains pending | No canonical citizen-platform bus emission exists; `assert_no_events` records actual absence | VERIFIED WITH RESIDUALS: no mobile device, network, push service or kernel event |

## 6. Boundary and safety controls

- Health Core `AuthorizationEngine` is used only inside its declared synthetic Health Core boundary (slices 1–3). Slices 4–8 use canonical `app/identity/services/authorization_service.py`. Wave 03 test capabilities come from an explicit test-local permission fixture; production PHI decisions are bound to the canonical NIAM registry by `AuthorizationDecisionService`.
- The canonical authorization guard denies missing organization/facility scope, inactive assignments, mismatched policies and foreign tenant scope. Denials are hash-chained in a test-local authorization audit sink.
- Domain decisions come from canonical `app` modules. Fakes replace only DB/session, audit-writer, sync and event-boundary seams.
- Persistence fakes implement deterministic in-memory ordering, explicit lock tracking and commit/rollback snapshots. They do not claim database row-lock or durable transaction semantics.
- Events are never invented as workflow results. Where real domain/shared emissions exist, the bridge carries their identifiers, timestamps and payload values into the canonical kernel bus/store. Where no canonical emitter exists, absence is asserted.
- All identifiers are synthetic `SYN-` values or canonical synthetic FHIR ids. No real patient, citizen, national identifier, prescription, disease report, government record or PHI is used.
- No network call, database connection, external API credential, secret, mobile device or push service is activated.
- The NID gateway remains in original `NON_CRITICAL` STUB local-validation mode; no government verification grant or duplicate citizen database is created.
- The pharmacy slice invents no drug schedule, legal rule, dose or official API. Controlled custody assertions use canonical primitives only.
- Public-health automation is denied declaration authority. No investigation alert, `declared_over` status or synthetic actor is represented as a legal declaration.
- The interoperability adapter is a test-local leaf using canonical policy primitives; FHIR data is synthetic and read-only.
- Tests are deterministic: fixed timestamps, fixed synthetic ids, process-local stores and injected failures.

## 7. Residuals and explicit blockers

1. `BLOCKED` — Public-health declaration creation: canonical `PublicHealthService` has `declared_by` and `declared_over_at` fields, but no canonical service method writes `declared_by`. The test proves owner fields remain empty and automation cannot obtain declaration authority; it does not claim that a declaration occurred.
2. `BLOCKED` — Public-health kernel event emission: no `_emit` call sites exist in the canonical public-health workflow. The test asserts the bus/store are empty.
3. `BLOCKED` — Pharmacy kernel event emission: `PharmacyService` emits no canonical bus event. The test asserts the bus/store are empty.
4. `BLOCKED` — Pharmacy-specific offline safeguards: no canonical pharmacy-specific offline protocol was found. The slice exercises the generic `OfflineOutbox`/`ReplayJournal` boundary and records this limitation rather than claiming a pharmacy protocol.
5. Residual — Event bridges in slices 1–4 and 7 translate actual domain/adapter emissions into kernel `Event` envelopes. They are test-boundary adapters, not production wiring.
6. Residual — All persistence evidence is in-memory only; no database, row-lock or cross-process transaction claim is made.
7. Residual — The owned package is unwired from production routes, factories and startup paths. Future integration would require separate ownership and review.
8. Standing program blocker — The platform remains at `HOLD`; certification/gate award remains blocked by the governing ledger. This document does not change that status.

## 8. Independent review required before any future gate discussion

- Confirm that the test package remains unwired from production routes, factories and startup paths.
- Confirm that the canonical authorization guard is the only authority used for slices 4–8 and that no Health Core authority leaked into them.
- Review that every helper-created kernel envelope corresponds to a real domain/adapter emission, and that slices with no canonical emitter assert absence.
- Review that declaration authority, owner fields and automation denial are understood as `BLOCKED` for declaration creation, not as evidence of a declaration.
- Confirm the pharmacy slice stays within synthetic workflow scope and introduces no legal, scheduling, dosing or official-API rule.
- Confirm that fake persistence semantics are understood as in-memory behavior only.
- Confirm the two emitted warnings are acceptable under the applicable dependency policy; neither was suppressed.
- No gate should be awarded on this evidence alone.
