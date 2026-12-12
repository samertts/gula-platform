# Final Decision — GULA Stable v1.0.0 Unification

**Program:** GULA Stable v1.0.0 — Repository Unification + GLOSI Master Registry
**Branch:** `integration/gula-unification-v1` @ `2827c1ff`
**Date:** 2026-11-16
**Decision basis:** executed tests, generated artefacts and runtime probes only — no claim in this
document is inherited without a matching artefact (§2)

---

## 1. Decision

> **HOLD — do not release to production.**
>
> The unified tree is **technically coherent**: one backend, one repository, one API contract, one
> frontend, and a green full test suite with no failing tests. It is **suitable for internal
> integration testing** and for the next remediation cycle.
>
> It is **not releasable** because independent security review is outstanding and one release risk
> remains unmeasured. Since this decision was first recorded, remediation for **S-01…S-12 has been
> implemented in the working tree** and the auth-coverage gap is closed (91 → 0 real gaps; the 69
> remaining unguarded endpoints are the documented public-by-design set, each reviewed handler-by-
> handler in `GOVERNANCE/PUBLIC_ENDPOINT_REGISTER.md` with residuals R-01…R-11 tracked). The
> independent verification pass additionally found and fixed **S-13** (self-service verification
> could activate a professional account without licence approval) and closed the **kill-switch
> fail-open** residual (unreadable shared state now fails closed in production/staging). Those
> changes are **uncommitted and not yet independently reviewed**, so they do not by themselves lift
> the hold. A second, independent blocker is that **no upgrade from a real existing database has been
> rehearsed** (`MIG-EXISTING`): only fresh disposable PostgreSQL instances were exercised. **Update
> 2026-11-17 (Phase C):** the forward upgrade **and** the full-teardown rollback have now been
> executed against a disposable clone of the prior snapshot (`20260815_0022`, 405 tables, 51 rows),
> with data checksums reconciled and a deterministic schema fingerprint (`PHASE_C_DATABASE_REHEARSAL_REPORT.md`).
> `MIG-EXISTING` nevertheless remains **NOT MET**: table ownership is unowned (ADR-B), the rollback
> procedure is not yet a recorded decision (partial rewind is proven unsafe), the snapshot is
> 51 rows rather than production-like, and **NR-011** blocks `alembic check`. The overall verdict is
> unchanged: **HOLD**.

| Dimension | Verdict |
|---|---|
| Backend unification (services, routes, tests) | **PASS — with one measured wiring gap (§5.1)** |
| Frontend unification + contract alignment | **PASS with classified drift** |
| GOC discovery/design package | **PASS (deliverable complete)** |
| Database portability (fresh install) | **PASS** |
| Database portability (existing install) | **PARTIAL — forward upgrade + full-teardown rollback PASS on a disposable clone of `20260815_0022`; `MIG-EXISTING` still NOT MET (ownership, rollback decision, 51-row snapshot, NR-011)** |
| Authorization coverage | **REMEDIATED (uncommitted, unreviewed) — 0 unguarded gaps; 11 residuals open (register §5)** |
| Security certification | **NOT CERTIFIED** |
| Release candidate | **HOLD** |

---

## 2. Evidence base

All commands below were executed on the working tree in its current, uncommitted state.

| # | Area | Command / artefact | Result |
|---|---|---|---|
| E-1 | Backend test suite | `pytest tests/ -q` (full tree, **after** S-13 + kill-switch + stale-mock fixes) | **3 447 passed / 0 failed / 27 skipped, exit 0, 731.46 s** (`/tmp/opencode/remediation/full_suite_final_post_s13.log`) — prior post-remediation run: 3 431 passed / 0 failed / 621.43 s (`full_suite_final_postfix.log`); baseline pre-remediation: 3 313 passed (`/tmp/opencode/full_suite_final.log`) |
| E-2 | Frontend typecheck | `npm run typecheck` (re-run this cycle) | exit 0 (`fe3_typecheck.log`) |
| E-3 | Frontend lint | `npm run lint` (`--max-warnings 0`, re-run this cycle) | exit 0 (`fe3_lint.log`) |
| E-4 | Frontend unit tests | `npm test` (vitest, re-run this cycle) | **16 files / 56 tests passed** (30.90 s, `fe3_vitest.log`) |
| E-5 | Frontend build | `npm run build` (re-run this cycle) | exit 0, **2.66 s** (`fe3_build.log`) |
| E-6 | Frontend supply chain | `npm audit --omit=dev` (re-run this cycle) | **0 vulnerabilities** (`fe3_audit.log`) |
| E-7 | Integration boundary | `node scripts/verify-integration-boundary.mjs` | exit 0 |
| E-8 | Frontend unification | `node scripts/verify-frontend-unification.mjs` | exit 0 |
| E-9 | Contract governance | `node scripts/verify-contract-governance.mjs` | exit 0 |
| E-10 | Data-source inventory | `node scripts/data-source-inventory.mjs` | exit 0, 94 surfaces, **JSON byte-identical** |
| E-11 | Data-source governance | `node scripts/verify-data-source-governance.mjs` | exit 0 |
| E-12 | Auth coverage walk (**baseline, pre-remediation**) | live route graph (2 132 endpoints) | 1 974 guarded / **158 unguarded → 91 real gaps** |
| E-13 | Security probes | 40 core + 10 supplementary runtime probes | **50 / 50 passed** |
| E-14 | Migration round trip (fresh) | `upgrade head → downgrade base → upgrade head` on PG16 | PASS (433 tables); `DATABASE_COMPATIBILITY_REPORT.md` §9 |
| E-15 | Migration rehearsal (existing DB) | — | **NOT RUN** |
| E-16 | GOC package | `docs/goc/README.md` + `01`–`08`, `docs/adr/ADR-026` | complete, link check 0 broken |
| E-17 | Auth coverage walk (**post-remediation**, reconstructed walker) | live route graph (2 133 endpoints) | 2 064 guarded / **69 unguarded = public-by-design only (0 real gaps)**; `/tmp/opencode/remediation/auth_coverage_after.json` |
| E-18 | Unguarded-set classification | 11 categories over 69 endpoints | **69/69 partitioned, 0 residual gaps**; `unguarded_classification.json` |
| E-19 | Remediation regression tests | 8 files (control plane, NIAM, national governance, audit, governance reads, Redis/cookies, AI, LIMS) | 21+21+29+11+8+12+8+5 = **115 tests pass** |
| E-20 | S-13 professional-verification fix | `tests/test_professional_verification_authorization.py` | **7 passed** (77.39 s) + adjacent auth suites **44 passed** (92.38 s) |
| E-21 | Kill-switch fail-closed (S-06 residual) | `tests/test_kill_switch_fail_closed.py` + `tests/test_control_layer.py` | **64 passed** (9 new fail-closed tests incl. policy-engine proof) |
| E-22 | Per-endpoint evidence register | `GOVERNANCE/PUBLIC_ENDPOINT_REGISTER.md` | 91 → 0 closure map + all 69 public endpoints (handler, control, residual); **residuals R-01…R-11 open** |

Logs: `/tmp/opencode/remediation/full_suite_final_post_s13.log` (E-1, current), `fe3_*.log`
(E-2…E-6, re-run this cycle — typecheck/lint/vitest/build/audit all exit 0), walk JSONs in
`/tmp/opencode/remediation/` (E-17/E-18). *Evidence note:* a tmp-directory cleanup removed the
earlier `fe_*.log`, `gov_*.log`, `security_probe*.log` and `full_suite_after_s12.log` artifacts
mid-cycle; E-2…E-6 were therefore **re-executed** (all exit 0, results above), E-13's probe logs are
superseded by the recorded 50/50 result, and the walk scripts were reconstructed from
`SECURITY_REVIEW_REPORT.md` §1/§9.1 (numbers reconciled in `PUBLIC_ENDPOINT_REGISTER.md` §1).

### 2.1 Backend suite result

| Metric | Value (current, post-S-13) |
|---|---|
| Passed | **3 447** |
| Failed | **0** |
| Skipped | **27** |
| Warnings | 464 |
| Duration | 731.46 s (12 m 11 s) |
| Exit code | **0** |

Command (log `/tmp/opencode/remediation/full_suite_final_post_s13.log`):

```bash
cd backend
SECRET_KEY=test APP_ENV=development ENV=development BASE_URL=http://localhost:8000 \
REDIS_URL="redis://:testpass@127.0.0.1:6379/0" \
DATABASE_URL="postgresql://postgres:<DEV_DB_PASSWORD>@172.18.0.3:5432/gula" \
PYTHONPATH=/home/samertts/workspace/projects/gula-integration \
  <venv>/bin/python -m pytest tests/ -q -p no:cacheprovider
# → 3447 passed, 27 skipped, 0 failed, exit 0, 731.46s
```

Delta since the pre-remediation baseline (3 313): **+134 tests, 0 failures at every intermediate
run** — remediation regression files (E-19, 115), kill-switch fail-closed (+9), professional
verification (+7), and +3 from adjacent-suite adjustments in this cycle. This is the **same tree** the
whole report describes, re-run after each change set (stale mock fix → 3 431; +S-13/+kill-switch →
3 447), so every change is accounted for. It does **not** certify the security findings: the suite
never exercises the missing authorization paths.

---

## 3. What the unification actually achieved

| Work package | Scope | Evidence | Status |
|---|---|---|---|
| Local service extraction | 9 service modules promoted into the canonical layer; **5 of 9** routes now delegate to them (`dashboard` 28 LOC, `stats` 88, `quality_control` 130, `metrics` 343, `mobile` 426); **4 of 9 not wired** (`admin` 1 037, `test_results` 731, `labs` 231, `samples` 217) — see §5.1 | `tests/unit/*` + `test_system_improvements.py` | **PARTIAL** |
| Route↔service shadowing bug | `stats.py` self-recursion removed (module-qualified calls) | `test_system_improvements.py` 113 passed | PASS |
| Metrics fail-closed | `/metrics` requires a token; timing middleware feeds metrics | suite | PASS |
| Workflow runtime consolidation | single `/workflows` mount; broken national runtime archived | `test_identity_workflows_canonical.py` | PASS |
| Search / PDF / notifications promotion | canonical `capabilities/search_service`, `shared/pdf`, `notifications` | suite | PASS |
| Domain platform + governance engine | 11/11 domains certified, isolation PASS | `test_domain_platform.py` 71 tests | PASS |
| NIAM double-prefix defect | 60 paths moved `/niam/niam/*` → `/niam/*`, 0 remaining | runtime OpenAPI | PASS |
| Frontend `/api` convention | exactly one strip per hop (Vite / nginx / Vercel) | `FRONTEND_INTEGRATION_REPORT.md` §2 | PASS |
| Frontend dead wrappers | 3 invalid wrappers removed | same report | PASS |
| Frontend dependencies | axios 1.18.1→1.21.1, follow-redirects 1.16.0→1.16.3 | `npm audit` = 0 | PASS |
| PWA workflow base URL (F-01) | `VITE_API_BASE_URL` now includes `/api` | `.github/workflows/frontend-pwa.yml` | FIXED (awaiting review) |
| GOC design package | discovery + design only, no runtime code | 10 documents + ADR-026 | PASS |

**Not attempted, by design:** rewriting the ~30 frontend pages whose calls are malformed or point at
surfaces that do not exist. They are classified (7 categories) and reported, not silently "fixed" —
guessing URLs would have been fiction.

---

## 4. Blocking defects

### 4.1 P0 — cannot ship

| ID | Defect | Evidence | Status (working tree) |
|---|---|---|---|
| **S-01** | Control plane requires a token but performs **no authorization** — a `citizen`-role account can read the registry/topology/KPIs/audit-log, rewrite global configuration, and create policies | 15 probes, all `200` | **REMEDIATED** — reads admin-only, writes `master_admin`; 21/21 |
| **S-02** | `/control-plane/releases/deploy` takes the actor **and approver** from the request body (`user`, `approve_first`) — any authenticated user can deploy as `master_admin` and self-approve | runtime probe `200` + `deployed` | **REMEDIATED** — explicit approve step, two-person rule, body identity fields rejected |
| **S-03** | NIAM `persons` / `sessions` / `devices` routers have **no auth dependency**: anonymous PII create/read, session termination, device register/trust/revoke | 6 probes reached the SQL layer | **REMEDIATED** — registry reader/writer gates; 21/21 |
| **S-04** | Lifecycle, pilot-platform, certification and contracts routers are **fully open**: anonymous release approval, go/no-go gate writes, component registration | probes + router inspection | **REMEDIATED** — shared read/write policy; 29/29 |
| **S-05** | `POST /governance/audit-events` is anonymous and accepts an attacker-chosen `actor_id` → audit-trail forgery | write + list readback proven | **REMEDIATED** — authenticated, server-derived actor, forgery `403`; 11/11 |

Full detail, CWE identifiers, false-positive register and remediation order:
**`GOVERNANCE/SECURITY_REVIEW_REPORT.md`**.

### 4.2 P1 — must be fixed before a pilot

| ID | Defect | Status (working tree) |
|---|---|---|
| **S-06** | Redis loss in production silently downgrades revocation / rate limits / idempotency to **per-worker memory** (`CWE-636`) | **REMEDIATED** — `security_store()` fail-closed boundary; 12/12. **Kill-switch residual closed this cycle:** unreadable shared kill-switch state ⇒ treated ACTIVE in production/staging (CRITICAL log, `shared_state_readable:false`); 9/9 (E-21). Residual R-06 open |
| **S-07** | `USE_SECURE_COOKIES = IS_PRODUCTION or DEMO_MODE` → staging/pilot over HTTPS emits cookies without `Secure` | **REMEDIATED** — HTTPS-derived flag + one cookie helper |
| **S-08…S-12** | 86 further unguarded endpoints (governance org/personnel reads, AI internals, contracts export, LIMS, certification) — table in §3 of the security report | **REMEDIATED** — S-08 8/8, S-09 8/8, S-12 5/5, S-10/S-11 via S-04 |
| **S-13** | Self-service verification could set `is_verified` on a **professional** account (`doctor`) — licence approval bypassed, `CWE-863` (found in the independent pass) | **REMEDIATED** — `SELF_VERIFIABLE_ROLES=("citizen",)`; activation only via `PUT /admin/doctors/{id}/approve`; 7/7 (E-20). Residual R-07 open |
| **Public-endpoint residuals** | 11 documented residuals from the 69-endpoint review (health diagnostics disclosure, `/health/kernel` `str(e)`, docs gating, password-reset coverage/delivery, OAuth introspect/revoke client auth, flag-dependent surfaces) | **OPEN** — `GOVERNANCE/PUBLIC_ENDPOINT_REGISTER.md` §5 (R-01…R-11); none is a data-exposure or unauthenticated-mutation gap at default config |
| **MIG-EXISTING** | Existing-database upgrade path not yet proven closed (was `NOT VERIFIED`) | **PARTIAL — not closed.** Phase C (2026-11-17) proved the mechanics on a disposable clone of the only available prior snapshot (`20260815_0022`): forward `upgrade head` exit 0 (17 s, 20 revisions, 405→433 tables) with all 50 business rows checksum-identical, and `downgrade base` → `upgrade head` exit 0 reproducing a **byte-identical** schema fingerprint. Still NOT MET: (a) ADR-B table ownership, (b) rollback procedure not a recorded decision — `downgrade 20260815_0022` is a silent partial reversal (exit 0, 2 version rows, 7 residual tables), (c) 51-row snapshot, not production-like, (d) **NR-011** blocks `alembic check`. |
| **NR-011** | `alembic check`/autogenerate **cannot run** — `NoReferencedTableError: ehr_allergies.encounter_id → national_encounters`; `migrations/env.py:38` imports only `app.national.base`, and the table exists in no migration and no migrated DB | **OPEN — proven (exit 1 in 9 s)**; ADR-A prerequisite. Mechanical cause of the 426-table gap being un-closeable by autogenerate |
| **NR-012** | Upgrading a real `0022` DB preserves `DEFAULT nextval('pharmacy_drug_catalog_id_seq')` on `pharmacy_drug_catalog.id` after it becomes `varchar(26)`; fresh builds never create the sequence | **OPEN — documented debt**; 2-line structural delta, not an upgrade defect (ORM supplies ULIDs) |
| **Ownership ambiguity** | 3 downgrade-residual reference tables (`facilities`, `organizations`, `national_facilities`) have no clear owner | **OPEN** (ADR-B) |
| **Mypy** | 71 scoped pre-existing errors (domain_platform 32, communication 35, workflows 4) | **OPEN** |
| **Backend dependency advisories** | **Scan run: 55 known vulnerabilities in 6 runtime packages** — `pillow` 12.3.0 (42, fix 13.0.0), `pyasn1` 0.6.4 (4, fix 0.6.5), `urllib3` 2.7.0 (3, fix 2.8.0), `joserfc` 1.7.4 (2, fix 1.7.6), `dnspython` 2.8.0 (2, fix 2.9.2), `certifi` 2026.6.17 (2, fix 2026.10.18) — `pip-audit 2.10.1` against `requirements-lock.txt`, exit 1 (`/tmp/opencode/remediation/pip_audit_backend.log`) | **RESOLVED → criterion 11 MET.** All six packages raised to their minimum fix version (+ `idna` 3.20); lock audit, fresh-resolution audit and installed-set audit all **exit 0 "No known vulnerabilities found"**; 72-pin resolution byte-identically reproducible (`DEPENDENCY_VULNERABILITY_REPORT.md` §6.1) |

---

## 5. Non-blocking, tracked debt

1. **Frontend contract drift** — 101 unresolved calls: 21 malformed (`//`), 20 missing path params,
   15 namespace drift, 14 behind a disabled flag (financial engine), 10 no backend counterpart
   (placeholder capability pages), 9 extra segment, 4 retired surface; plus 28 HTTP-verb mismatches
   (15 inside dead `ehrApi`/`resultsApi`). Classified in `FRONTEND_INTEGRATION_REPORT.md` §4–§5.
2. **Ruff** — 35 pre-existing findings in `app/routes/` (baseline maintained, not worsened).
3. **GLOSI** — registry is structurally validated and export-stable, but **no human security, legal
   or technical review** has occurred and **no project is approved**.
4. **Docs in Arabic** — GOC/ADR deliverables are English-only; Arabic-first is a platform rule that
   the documentation set does not yet satisfy.
5. **`hospital_*` ORM↔migration coverage report** — not produced.

### 5.1 Service-extraction wiring gap (measured, uncommitted)

Nine service modules were ported and each has tests, but **only five routes actually call them**.
The other four route modules still contain the original inline implementation, and their service twins
are imported by nothing outside their own test file:

| Service | Delegating route? | Route LOC | Route inline? |
|---|---|---:|---|
| `dashboard_service` | **yes** (`routes/dashboard.py`) | 28 | no |
| `stats_service` | **yes** (`routes/stats.py`) | 88 | no |
| `quality_control_service` | **yes** (`routes/quality_control.py`) | 130 | no |
| `metrics_service` | **yes** (`routes/metrics.py`) | 343 | no |
| `mobile_service` | **yes** (`routes/mobile.py`) | 426 | no |
| `admin_service` | **no** (`routes/admin.py`) | 1 037 | **yes** |
| `test_result_service` | **no** (`routes/test_results.py`) | 731 | **yes** |
| `lab_service` | **no** (`routes/labs.py`) | 231 | **yes** |
| `sample_service` | **no** (`routes/samples.py`) | 217 | **yes** |

Why it matters: the unit tests for those four services prove the *service* is correct, not that the
*deployed route* uses it. `admin_service.toggle_lab` and `routes/admin.py:toggle_lab` are currently
byte-identical, so behaviour matches today — but any future fix applied to one will silently miss the
other. 2 216 LOC of business logic is duplicated live, which is precisely the `NR-006-dupe` risk that
was recorded as *resolved*. Not fixed in this cycle because it is a refactor of live admin/results
paths and must be verified route-by-route against OpenAPI, not rushed.

---

## 6. What remains unverified (explicit)

| Not verified | Why it matters |
|---|---|
| Upgrade from a real existing database | **Partially addressed (Phase C, 2026-11-17):** the forward path and the full-teardown rollback are proven on a disposable clone of the only available prior snapshot (`20260815_0022`, 405 tables, 51 rows) — 20 revisions applied, 0 rows lost, checksums identical, byte-identical schema after round trip. **Still unproven:** upgrade of *production-like data volume* (the snapshot holds 51 rows), the ownership of three ambiguous tables (ADR-B), and a partial-revision rewind (which is now known to be **unsafe**). |
| Multi-worker behaviour under Redis loss | S-06 predicts token revocation and rate limits break per-worker; only the single-process test harness was exercised. |
| Real reverse-proxy end-to-end (`/api` strip, CSP, HSTS, cookies) | Verified by configuration reading and unit-level checks, not by an end-to-end HTTPS deployment. |
| Penetration test / fuzzing / injection | Probes are logic-level only. |
| Backend Python dependency advisories | **CLOSED — 0 known advisories.** Six packages were raised to their minimum fix version and all three audits (lock, fresh resolution, installed set) are exit 0. Frontend tree is audit-clean (`npm audit` 0) |
| Performance / load / soak | Not in scope of this cycle; no benchmarks were taken. |
| Disaster recovery | Not re-run in this cycle. |
| Infrastructure (TLS, WAF, network policy, secret manager, KMS) | Out of scope. |

---

## 7. Exit criteria to promote to RC-1

A release candidate may be declared only when **all** of the following hold:

1. S-01 and S-02 closed — control-plane authorization model implemented (role + capability), actor
   and approver derived exclusively from the authenticated principal, two-person rule enforced
   server-side. — **MET in working tree (unreviewed)**: role-gated reads/writes, explicit approve
   step, `approved_by != actor`, body identity rejected.
2. S-03…S-05 closed — `persons`/`sessions`/`devices` guarded; lifecycle/pilot/governance writes
   admin-gated; `/governance/audit-events` authenticated and actor taken from the token. — **MET in
   working tree (unreviewed)**.
3. The 91 unguarded endpoints reduced to the documented public-by-design set, with the
   remainder explicitly allow-listed and reviewed. — **MET in working tree (unreviewed)**: 69/69
   classified across 11 categories, 0 residual gaps (E-17/E-18); per-endpoint handler/control/
   residual evidence in `GOVERNANCE/PUBLIC_ENDPOINT_REGISTER.md` (E-22). The 69 = the original 67
   plus `POST /oauth2/token` and `POST /auth/refresh`, both reviewed as credential-validating
   (register §2).
4. S-06 and S-07 closed — Redis loss fails closed (or hard-fails readiness); cookies carry `Secure`
   on every HTTPS deployment. — **MET in working tree (unreviewed)**, including the kill-switch
   fail-closed follow-up (E-21); residual R-06 open.
5. `MIG-EXISTING` executed against a supported prior snapshot, with row-count and checksum
   reconciliation, and the three ambiguous tables assigned an owner. — **NOT MET** (forward and
   rollback paths now **proven**; closure still blocked on four items). Phase C evidence
   (`GOVERNANCE/PHASE_C_DATABASE_REHEARSAL_REPORT.md`, `DATABASE_COMPATIBILITY_REPORT.md` §10):
   forward upgrade from `20260815_0022` (405 tables / 51 rows) → head **exit 0**, 17 s, 20 revisions
   across 3 branches, 433 tables; **all 50 business rows identical with identical per-table MD5**
   (only `alembic_version` changed); structural delta vs a fresh build = **exactly 2 lines**
   (NR-012, an inherited legacy sequence default — no table/column/type/index/constraint
   difference); full-teardown rollback (`downgrade base` → `upgrade head`) **exit 0** and
   **byte-identical** to a fresh build. Still open: **(a)** `facilities` / `organizations` /
   `national_facilities` remain unowned (**ADR-B**); **(b)** the rollback procedure must be a
   recorded decision — `downgrade 20260815_0022` is a **silent partial reversal** (exit 0 but 2
   version rows + 7 residual tables) and must never be the runbook; **(c)** the only available
   snapshot holds **51 rows**, so production-like data is not proven; **(d)** **NR-011** —
   `alembic check`/autogenerate abort (`ehr_allergies → national_encounters` missing from metadata)
   — must be fixed before any 426-table backfill can be authored.
6. Full backend suite re-run green **after** the security changes. — **MET**: see E-1 (§2.1),
   re-run after S-13 + kill-switch + stale-mock fixes.
7. Human security review sign-off against `SECURITY_REVIEW_REPORT.md` **and the remediation diff**.
   — **NOT MET**.
8. Frontend drift reduced or formally accepted per page (no page silently pointing at a
   non-existent endpoint). — **NOT MET** (classified; acceptance is a product decision).
9. The four unwired service extractions connected (§5.1) **or** the duplicated route bodies deleted in
   favour of the services, with OpenAPI diffed before/after to prove no contract change. — **NOT MET**
   (gated on explicit API-contract + exception/response mapping: `DomainError` → `build_error_payload`
   vs `HTTPException` → `public_http_detail`, payload shapes and Arabic/English messages differ).
10. S-13 closed with no privilege-escalation path to a professional role, and every residual from
    the endpoint review (R-01…R-11) either fixed or explicitly accepted by the owner. — **MET in
    working tree (unreviewed)** for the fix (E-20); **residuals open** → acceptance is part of
    criterion 7/9 sign-off.
11. Backend Python dependency audit completed with 0 known advisories (or a documented risk
    acceptance). — **MET (evidence: `GOVERNANCE/DEPENDENCY_VULNERABILITY_REPORT.md` §6.1,
    `GOVERNANCE/UNIFICATION_BLOCKERS.md` DEP-AUDIT-BACKEND, `/SECURITY_REMEDIATION_REPORT.md`
    addendum A1–A3)**: the earlier **55 vulnerabilities in 6 packages**
    (pillow/pyasn1/urllib3/joserfc/dnspython/certifi) were each raised to their minimum fix
    version; the lock re-audit is **exit 0 "No known vulnerabilities found"**, the fresh
    CI/Docker-equivalent resolution (`uv pip compile` on the manifests CI and Docker install) is
    **exit 0, 72 pins, byte-identically reproducible**, and `pip-audit` on that freshly resolved set
    is **exit 0**. All 7 packages resolve at or above their floors. Method disclosure: the two
    `pip` wheel-download attempts failed **only** at the network layer (throttling,
    `ReadTimeoutError`, exit 2) and that path is recorded as **BLOCKED by network throttling**, not
    as a resolution failure. **This does not lift the HOLD** — criteria 5, 7, 8 and 9 remain NOT MET.

---

## 8. Explicit non-claims

- **No commit and no push were made.** `git status --porcelain` = **169 entries** (73 modified,
  **20 staged renames** — the pre-existing CR-1 `git mv` to `archive/legacy/workflow_runtime/`,
  0 insertions/deletions, present in the baseline too — 76 untracked, **0 staged content changes**)
  *after* the security remediation; HEAD `2827c1ff` is **0 ahead / 0 behind `origin/main`**, and the
  branch `integration/gula-unification-v1` does **not** exist on `origin` (148 heads checked) —
  nothing was pushed. The `GOVERNANCE/` package (except the two pre-existing files) is untracked, as
  are `docs/goc/` and `docs/adr/ADR-026-*`. The **12 new untracked files attributable to this
  remediation** are 10 regression test files (`test_control_plane_authorization`,
  `test_niam_registry_authorization`, `test_national_governance_authorization`,
  `test_governance_audit_authorization`, `test_governance_anonymous_access`,
  `test_security_store_policy`, `test_ai_platform_authorization`,
  `test_lims_quality_authorization`, `test_professional_verification_authorization`,
  `test_kill_switch_fail_closed`) plus `app/identity/api/access.py` and
  `app/security/platform_access.py`; `GOVERNANCE/PUBLIC_ENDPOINT_REGISTER.md` is a new document.
  All other untracked paths pre-date this remediation cycle (unification port work).
- **Nothing was deployed.** No production database, no main worktree, no Platform-Core was touched.
- **`GOC` is design only** — no runtime code, no migration, no service, no route, no deployment
  change was created for it.
- **GLOSI was treated as read-only** — its registry and tests were not modified. `GLOSI/` is
  untracked in this clone, so git cannot prove it; instead every one of its 42 files still carries a
  modification time of `2026-11-15 12:58–12:59`, i.e. before any work in this cycle (2026-11-16).
- **Security controls were modified only where S-01…S-12 require it** (see §4); no unrelated
  authorization, audit, encryption or DB control was changed. The temporary probe files remain
  removed after evidence capture.
- **The original review probe file asserted the defective behaviour on purpose.** Each assertion
  inverts when the corresponding fix lands; the fixes are now covered by the new regression files
  (E-19), not by that probe file.
- **Remediation is uncommitted and unreviewed.** Nothing in §4.1/§4.2 is claimed as *closed* in the
  certification sense; criterion 7 (human security sign-off) is explicitly **NOT MET**.

---

## 9. Sign-off required

| Role | Decision needed |
|---|---|
| Program Director | Accept or reject **HOLD**; review the implemented S-01…S-13 remediation, the kill-switch fail-closed change and `PUBLIC_ENDPOINT_REGISTER.md` (incl. residuals R-01…R-11), and authorise commit |
| Security lead | Human review of `SECURITY_REVIEW_REPORT.md` **and of the remediation diff**; confirm severity, policy scope, residual acceptance and that no legitimate workflow regressed |
| Database owner | Authorise `MIG-EXISTING` against a real snapshot; assign the 3 ambiguous tables |
| Frontend owner | Accept, schedule or reject the 101 classified contract drifts |

Until those signatures exist, the correct state of this branch is: **integration candidate, not a
release.**

---

## 10. W1 strict-schema update (2026-11-17) — HOLD unchanged

New evidence, appended after the original decision: the backend suite was run against a disposable
PostgreSQL 16 clone whose schema was created **only** by Alembic migrations, with no `create_all()`
and no test-side DDL. It produced **753 passed / 119 failed / 0 skipped** (872 tests); the identical
modules under the repository's SQLite conftest produced **872 passed / 0 failed**. The migrated
schema is missing **340** ORM table slots (per-base) and **664** ORM columns across **82** tables;
four P0 patient-workflow modules fail. NR-011's root cause was corrected to a two-part fix
(metadata registration **plus** merged `MetaData`), still unimplemented.

This **strengthens** the hold; it does not modify the verdict. Release criterion 5 (`MIG-EXISTING`)
remains **NOT MET** with a fifth outstanding condition, and ADR-A / ADR-B plus the rollback-procedure
decision remain **PENDING** (`GOVERNANCE/ADR_DECISION_REQUEST.md`). No test, fixture, migration or
production module was changed to obtain a pass. Evidence:
`GOVERNANCE/W1_CHECKPOINT.md`, `GOVERNANCE/DATABASE_COMPATIBILITY_REPORT.md` §11,
`GOVERNANCE/PHASE_C_DATABASE_REHEARSAL_REPORT.md` §13.

> **HOLD — do not release to production.**

---

_Generated from executed evidence on 2026-11-16. W1 addendum 2026-11-17. All changes remain uncommitted._
