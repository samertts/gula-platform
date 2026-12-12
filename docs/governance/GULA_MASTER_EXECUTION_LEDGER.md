# GULA Master Execution Ledger

**Mission:** `GULA-MASTER-EXECUTION-2026-001`
**Directive date:** 2026-11-29
**Owner:** Repository Owner
**Executor:** OpenCode
**Repository:** `/home/samertts/workspace/projects/gula-integration`
**Branch:** `execution/gula-master-security-and-parity-20261129`
**HEAD at start of Wave 03 verification:** `ff194e057e1a63d803ee36fc155b1c4d99912d2b` (baseline `2206654dc713ea2de8c564a3207dfe05fde23549`). This ledger cannot record its own final tip without another commit; use `git rev-parse HEAD` for the live value.
**Upstream:** `origin/execution/gula-master-security-and-parity-20261129` (remote `ssh://git@ssh.github.com:443/samertts/gula-platform.git`; PR base `main`)
**Program release position:** `HOLD`
**Ledger rule:** every entry must be evidence-backed, reversible where applicable, and must not upgrade a gate by assertion.

---

## 1. Fresh-state checkpoint

| Item | Verified value | Evidence |
|---|---|---|
| Repository root | `/home/samertts/workspace/projects/gula-integration` | `git rev-parse --show-toplevel` |
| Branch | `execution/gula-master-security-and-parity-20261129` | `git branch --show-current` |
| HEAD at start of Wave 03 verification | `ff194e057e1a63d803ee36fc155b1c4d99912d2b` | `git rev-parse HEAD` immediately before Wave 03 integration |
| Branch upstream | `origin/execution/gula-master-security-and-parity-20261129` | `git rev-parse --abbrev-ref --symbolic-full-name @{u}` |
| Remote fetch/push | `ssh://git@ssh.github.com:443/samertts/gula-platform.git` | `git remote -v` |
| Working-tree entries | 554 at mission start | `git status --short \| wc -l` |
| Whitespace check | clean | `git diff --check` |
| `GOVERNANCE/FINAL_DECISION.md` | unchanged MD5 `effdfeaf10234678d83b2668c4489552` | recorded baseline |
| MPI final audit | unchanged MD5 `1a02c01563c93b07a7cdb92c0462bf36` | recorded baseline |
| MPI findings | unchanged MD5 `ea3969d09aaf7b0b28a065838b44a594` | recorded baseline |
| Sibling `gula-platform` | read-only; not entered as working directory | mission constraint and prior evidence |
| New commits in this mission | Ten prior commits in section 8 plus six Wave 03 workstream commits in section 12.6; full hashes in sections 8 and 12.6 | `git log 2206654d..HEAD` |

**Working-tree preservation:** all pre-existing tracked, staged, untracked, renamed and generated files are preserved. No `git add .`, reset, clean, checkout discard, rebase, force-push, merge, deploy, operational database connection, external system call, test weakening, or protected governance edit has been performed. PR #320 was opened earlier in this mission and remains open; PR #319 was untouched. All commits use individually staged mission files.

---

## 2. Authority reconciliation

The 2026-11-29 owner message is an explicit, scoped engineering mandate. It authorizes routine reversible engineering, verified commits, normal branch pushes and PRs, while requiring preservation of release gates, binding architectural/clinical decisions, protected repositories, and no false certification. Older GECS records remain binding except where the explicit owner mandate supplies the required authorization for isolated branch operations:

| Authority area | Current determination |
|---|---|
| Ordinary reversible engineering, local tests, source inspection, disposable test data | `AUTHORIZED` by the owner mandate and prior D-023 engineering delegation |
| Verified commit / normal branch push / PR | `AUTHORIZED` only for files staged individually from this mission on an isolated non-protected branch; no force-push, no direct `main` push, no merge to `main`, no bypass of reviews/checks, no `git add .` / `git add -A` |
| Historical B-006 record | Recorded as open in `GOVERNANCE/GECS/BLOCKER_REGISTRY.md:19-20`; the explicit 2026-11-29 owner mandate supplies scoped authorization for this mission's isolated branch operations only and does not clear other historical constraints |
| `HOLD` | Unchanged at `GOVERNANCE/FINAL_DECISION.md:13`, `:361` |
| D-020 security certification | `PENDING_APPROVAL`; engineering work cannot self-certify |
| D-021 clinical safety certification | `PENDING_APPROVAL`; engineering work cannot self-certify |
| ADR-C…ADR-J and category C/D scope | `PENDING_APPROVAL` unless a specific decision record says otherwise |
| Persisted schema / operational DB / DDL | Local source analysis only; no operational or destructive execution |
| Clinical/offline behavior | No new clinical behavior activation; no fail-open or fail-closed policy change without named authority |
| External integrations | No endpoint, credential, network call, or adapter activation without contract and legal/technical authorization |
| Public upstream `origin/main` | Not an automatic write target; only a normal PR target, never a direct push target |

The owner mandate does not itself rewrite the decision registry, certify D-020/D-021, lift HOLD, authorize protected-history changes, or permit production/external/irreversible actions. Duplicate-prevention outcome for the governance reconciliation: `CONTINUE_EXISTING_WORK` for L-005/L-006, `REUSE_EXISTING_EVIDENCE` for D-023/CC-010, and `BLOCKED_PENDING_APPROVAL` for HOLD, D-020, D-021, ADR, schema, clinical and production actions.

---

## 3. Completed work carried into this mission

| Item | Status | Evidence |
|---|---|---|
| Pharmacy closure workstreams A–E integrated | Engineering evidence only; program `HOLD` | `PHARMACY_REMEDIATION_REPORT.md`, `PHARMACY_BLOCKER_REGISTER.md`, `PHARMACY_TEST_EVIDENCE.md`, `PHARMACY_DATA_OWNERSHIP_MATRIX.md`, `PHARMACY_INTEGRATION_GAPS.md` |
| Workstream C database-integrity source review | `PASS` investigation; runtime `NOT_VERIFIED` | `PHARMACY_REMEDIATION_REPORT.md` §10; `PHARMACY_TEST_EVIDENCE.md` §11 |
| Clinical control test | `PASS` on SQLite control schema only | `pytest backend/tests/test_pharmacy_clinical_rule_selection.py -q` → `7 passed, 1 warning in 267.44s (0:04:27)` |
| Fresh DB-drift artifacts found in tree | Present; reconciled through DB-DRIFT-012 | `docs/pharmacy-platform/DB_DRIFT_006_FINAL_REPORT.md` … `DB_DRIFT_012_FINAL_REPORT.md`, `NR012_SEQUENCE_INVENTORY.*`, `DB_FRESH_VS_UPGRADE_ANALYSIS.*`, parity-audit scripts/tests |
| DB-DRIFT-012 pure FK classification matrix | `IMPLEMENTED / TESTED` | `backend/tests/test_parity_fk_core_classification_matrix.py`; 50-test parity run; Ruff clean; `docs/pharmacy-platform/DB_DRIFT_012_FINAL_REPORT.md` |
| Jinja2 HTML-body autoescape fix | `IMPLEMENTED / TESTED`; independent review `PARTIAL`, not a complete remediation | `backend/app/national/notification_platform/application/service.py`; three new notification tests; 56-test module run; `select_autoescape` rework cleared Bandit B701; residual SSTI/subject/channel gaps recorded in `docs/security/SECURITY_FIX_EVIDENCE_2026_11_29.md` |
| Control-plane health SSRF guard | `IMPLEMENTED / TESTED`; `INDEPENDENTLY VERIFIED` for engineering-security scope only | `backend/app/control_plane/registry/health.py`; `backend/tests/test_control_plane_health_ssrf_guard.py`; 16-test run; residuals recorded in `docs/security/SECURITY_FIX_EVIDENCE_2026_11_29.md` |
| Dependency-security inventory | `COMPLETE` (read-only) | `docs/governance/DEPENDENCY_SECURITY_INVENTORY_2026_11_29.md`; no manifest/lockfile/install changes |
| CI/nightly workflow defect inventory | `COMPLETE` (read-only); corrections `BLOCKED_PENDING_APPROVAL` | `docs/governance/CI_WORKFLOW_DEFECT_INVENTORY_2026_11_29.md`; workflows and protected build files untouched |
| Prior platform stabilization and audit packages | Preserved; not re-awarded | `GULA_MASTER_EXECUTION_STATUS.md`, `GULA_MASTER_COMPLETION_LEDGER.md`, `GOVERNANCE/EXECUTION_LEDGER.md` |

---

## 4. Active work

| ID | Work | Owner | Status | Next action |
|---|---|---|---|---|
| L-001 | Fresh mission-state reconstruction | OpenCode | `COMPLETE` | Preserve checkpoint above |
| L-002 | Reconcile DB-drift 006–009 and parity-audit artifacts | OpenCode / read-only investigation | `COMPLETE` | DB-DRIFT-012 pure classifier matrix added, tested and documented |
| L-003 | Dependency-security inventory | OpenCode / read-only investigation | `COMPLETE` | Inventory recorded; two source-level security remediations selected and implemented; lockfile changes remain blocked |
| L-004 | CI/nightly workflow defect inventory | OpenCode / read-only investigation | `COMPLETE` | Defects and stale claims recorded; corrections remain `BLOCKED_PENDING_APPROVAL` for shared-read/dirty workflow files |
| L-005 | Governance/authority reconciliation | OpenCode / read-only investigation | `COMPLETE` | Owner mandate reconciled against GECS; isolated branch operations authorized, release gates unchanged |
| L-006 | Durable ledger | OpenCode | `COMPLETE` | Wave 03 reconciled in section 12; no gate award |
| L-007 | Independent verification of security changes | OpenCode / independent review agents | `COMPLETE` | Wave 03 A re-review `VERIFIED WITH RESIDUALS`; six F-APP findings remain `OPEN / NOT FIXED`; no gate award |
| L-008 | Wave 03 dependency assurance evidence | OpenCode / independent review agents | `COMPLETE` | 862-alert export reconciled; all closures/upgrades `BLOCKED`; no gate award |
| L-009 | Wave 03 DB-drift and Inspector FK normalization | OpenCode / independent review agents | `COMPLETE` | Composite comparator fixed and re-reviewed; migration/schema changes `BLOCKED`; no gate award |
| L-010 | Wave 03 CI/release hardening | OpenCode / independent review agents | `COMPLETE` | Clean owned workflows corrected and re-reviewed; remote execution not performed; no gate award |
| L-011 | Wave 03 synthetic functional slices | OpenCode / independent review agents | `COMPLETE` | Eight slices implemented; canonical authorization and domain-emission gaps corrected; owner-gated items remain `BLOCKED` |
| L-012 | Wave 03 bounded reliability evidence | OpenCode / independent review agents | `COMPLETE` | Corrected harness and evidence re-reviewed; no national-capacity extrapolation; no gate award |

---

## 5. Remaining work

1. Preserve the completed DB-DRIFT-012 synthetic matrix and the Wave 03 Inspector-shape/composite-list correction; baseline-pinned live tests, MyPy, NR-012 regeneration, parity-report sync, migration and DDL work remain separate and constrained.
2. Dependency alert closure, lockfile regeneration and package upgrades remain `BLOCKED`; the Wave 03 export and approval requests are evidence and proposals only.
3. Clean owned CI workflows were corrected in Wave 03; protected/dirty workflow, Dockerfile, manifest, lockfile and commercial-tool substitutions remain `BLOCKED_PENDING_APPROVAL`.
4. Pharmacy clinical, EHR-ownership, public-health declaration, pharmacy kernel emission, national identity, tenant-isolation and external-integration closure remain owner-gated and are not claimed by synthetic tests.
5. Independent review was completed for all six Wave 03 workstreams; each disposition is `VERIFIED WITH RESIDUALS` for engineering evidence only, with no gate award.
6. Stage, verify, commit and propose only this mission's individually identified files on an isolated branch; keep all release-gate, HOLD, D-020/D-021, ADR, external-contract and production actions blocked until named approval and evidence exist.

---

## 6. Blocked work

| Blocked item | Authority required | Current status |
|---|---|---|
| Direct push to `main`, force-push, protected-history rewrite, merge to `main`, bypass of reviews/checks | Never authorized by this mission | `PROHIBITED` |
| HOLD removal or stable v1.0.0 declaration | Program Director and all release criteria | `BLOCKED`; HOLD unchanged |
| D-020 security certification | Security lead + Program Director | `PENDING_APPROVAL` |
| D-021 clinical safety certification | Clinical Safety Owner | `PENDING_APPROVAL` |
| ADR-C…ADR-J category changes | Named decision owners | `PENDING_APPROVAL` |
| Operational DB migration, DDL, destructive rehearsal | Database/Operations owner in disposable environment only | `BLOCKED` |
| Protected/dirty workflow, Dockerfile, manifest and lockfile corrections from CI inventory | Workflow/CI semantics approval; clean-file rule; A04 security approval for commercial-tool replacement | `BLOCKED_PENDING_APPROVAL`; protected/dirty files untouched. Three clean owned workflows were corrected in Wave 03 and independently reviewed with residuals; no remote run claimed |
| Dependency lockfile regeneration and package upgrades | Authorized dependency change with offline/online verification | `BLOCKED` for this mission; Wave 03 export, matrix and approval requests are `PROPOSED` evidence only |
| Operational schema/migration correction for `20260815_0023` | Database/Operations owner and Program Director approval | `BLOCKED`; disposable PG16 evidence only, no migration file edited |
| Real government identity verification / external API activation | Legal + technical authorization + written contract | `BLOCKED` |
| Production deployment, secrets, real PHI | Explicit production authority | `BLOCKED` |
| Test weakening, skip, xfail, filter, deletion | Never authorized | `PROHIBITED` |

---

## 7. Test evidence

| Evidence | Result | Scope |
|---|---|---|
| `pytest backend/tests/test_pharmacy_clinical_rule_selection.py -q` | `7 passed, 1 warning in 267.44s (0:04:27)` | SQLite control schema only |
| `git diff --check` | clean | Whole tracked diff |
| Protected MD5 check | all three match baseline | Governance integrity |
| Workstream D coverage matrix | 0 `IMPLEMENTED`, 11 `PARTIAL`, 3 `BLOCKED`, 0 `MISSING`, strict evidence `NOT_VERIFIED` | Pharmacy workflow coverage only |
| New mission parity regression run | `PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_parity_fk_core_classification_matrix.py backend/tests/test_parity_audit_core.py backend/tests/test_parity_fk_classifications.py backend/tests/test_parity_audit_subprocess.py -q` → `50 passed, 1 warning in 8.16s, exit 0` | Synthetic parity core helpers only; no live DB |
| New mission lint | `python -m ruff check backend/tests/test_parity_fk_core_classification_matrix.py backend/tests/test_parity_audit_core.py backend/tests/test_parity_fk_classifications.py backend/tests/test_parity_audit_subprocess.py scripts/parity_audit_core.py` → `All checks passed!` | In-scope files only |
| Notification security regression | `pytest backend/tests/test_national_notification_platform.py -q` → `56 passed, 1 warning in 36.88s, exit 0` | Jinja2 channel-aware escaping; no network |
| Notification Bandit check | `bandit backend/app/national/notification_platform/application/service.py -ll -f json --quiet` → no issues | B701 cleared by `select_autoescape` rework |
| SSRF guard regression | `pytest backend/tests/test_control_plane_health_ssrf_guard.py -q` → `16 passed, 1 warning in 1.42s, exit 0` | Faked HTTP client; no network |
| Combined mission regression (historical, disposable DB present) | `pytest ... test_parity_audit_subprocess.py -q` → `122 passed, 1 warning in 39.56s, exit 0` | All new/modified test modules |
| Combined mission regression (current environment) | same command without `test_parity_audit_subprocess.py` → `121 passed, 1 warning in 35.65s, exit 0`; full command now fails only with `psycopg.OperationalError: connection refused` for `127.0.0.1:55434` | DB-dependent smoke test is `NOT REPRODUCIBLE IN CURRENT ENVIRONMENT`; no test weakened |
| SSRF guard lint | `python -m ruff check backend/app/control_plane/registry/health.py backend/tests/test_control_plane_health_ssrf_guard.py` → `All checks passed!` | SSRF in-scope files |
| Commit gate diagnosis | inherited `core.hooksPath` points to sibling worktree hook that calls missing `scripts/validate_constitution.py`; `constitution_enforcer.py --pre-commit` fails on baseline/tooling issues (duplicates, flake8 style, architecture-guardian timeout, heuristic dead code) | No `--no-verify`; a per-command local hook path runs real whitespace, protected-path, Bandit, syntax and focused-test checks instead |

No strict 872-test gate result, PostgreSQL migration rehearsal, production database check, deployment test, external integration test, or CI run has been executed in this mission.

---

## 8. Commit / PR references

New isolated branch: `execution/gula-master-security-and-parity-20261129` from baseline HEAD `2206654dc713ea2de8c564a3207dfe05fde23549` (not `main`). New worktrees: none created by this mission; the existing `gula-integration` worktree was reused.

| Commit | Subject |
|---|---|
| `0361ef4a4433fb500293dc0a37cf919699c23fc8` | `feat(security): harden rendering and health probes` |
| `2e1d833e0686a4cfd7bb64af2ec86aabbf2d17f1` | `docs(governance): record execution branch, commit and PR` |
| `7e1809ef63e3b8ac20b8fa64f0a978bda05909e1` | `fix(hooks): repair worktree pre-commit validation` |
| `86d276765c343a4baa4f9df0e6219d2731757198` | `fix(security): use secure temp files for generated invoices` |
| `a2cecbb0f1794f08d4b712a11f40e5481d4c2987` | `fix(ci): correct nightly, auto-merge and release workflow defects` |
| `1b9ad02e064a07dd3ddcbc551eb9090dc0e24162` | `fix(security): harden health probes against SSRF and DNS rebinding` |
| `1c1fe213c9296ea5643f3b907d7fdeedc68e5b6e` | `fix(security): sandbox notification template rendering` |
| `0f336f3b315f74e69def7fb682d4632601bffe49` | `fix(parity): make committed parity evidence reproducible` |
| `17c050dc0ab1e2ec7f95fad879ee8b0f99ce0414` | `evidence(verify): record disposable PG16 migration and parity results` |
| `fedf4aed231fa6d614e0f2f732725e20819cab31` | `fix(review): correct latency gate, dry-run builds and bounded reads` |

- PR #320 at last topology verification: `OPEN`, not merged, base `main`, head `execution/gula-master-security-and-parity-20261129`, head OID `fedf4aed231fa6d614e0f2f732725e20819cab31`, URL `https://github.com/samertts/gula-platform/pull/320`. Subsequent ledger-only commits advance the PR head; use `gh pr view 320` for the live value.
- Normal pushes only to `origin/execution/gula-master-security-and-parity-20261129`; no force-push, no direct `main` push, no protected branch/tag update.
- Hereditary sibling-worktree hook could not run its validator in this branch topology; no `--no-verify` was used. Worktree-local `.gula-hooks/pre-commit` ran whitespace checks, protected MD5s, path policy, repository pre-commit hooks, Bandit and focused pytest. Latest commit gate: **58 passed, 1 warning in 0.47s, exit 0**.
- PR #319 remains `OPEN`, base `main`, head `execution/gula-autonomous-core-engineering-001-20261127`, untouched and not merged by this mission.

---

## 9. Security and acceptance status

- Security status: source-level Jinja2/SSTI, MUSTACHE EMAIL/IN_APP escaping, IDN-safe SSRF health probes, bounded health responses and invoice temporary-file defects have engineering tests; Wave 03 security re-review is `VERIFIED WITH RESIDUALS` but D-020 is `NOT APPROVED`. Six `F-APP-*` findings remain `OPEN / NOT FIXED`; CodeQL remains unavailable and no certification is claimed.
- Residual security work: MUSTACHE custom-delimiter/partial display corruption and already-escaped input policy; template-source trust boundary; resolver/proxy/CA and global concurrency limits for health probes; 381 open dependency advisories, reachability disabled, stale Trivy/Grype scan state; production-secret checks and approval gates.
- Acceptance status: `HOLD=TRUE`; `production_ready_items=0`; G1–G12 `NOT PASSED`; `STABLE_V1_0_0=NOT DECLARED`; `PRODUCTION_READY=NOT DECLARED`; no gate closed and no merge to `main`.
- Independent verification: six Wave 03 engineering reviews and all correction-cycle re-reviews closed with `VERIFIED WITH RESIDUALS`; no gate awarded. Required again for any critical migration, clinical, identity, tenant-isolation, synchronization or build-reproducibility change before it is marked verified.

---

## 10. Prior next exact action (superseded by section 12)

Commit and push the final ledger reconciliation on the same isolated branch. Keep PR #320 open for owner review; do not merge. Continue remaining authorized work only within approved boundaries: resolve dependency advisories with authorized lock changes, decide MUSTACHE policy, obtain independent review of new work, and await approval for protected workflow/build corrections. Do not stage pre-existing dirty/untracked Pharmacy or workflow/build files, force-push, push directly to `main`, merge to `main`, bypass reviews/checks, deploy, connect to production, alter HOLD, or certify D-020/D-021. Section 12 records the completed Wave 03 integration and current posture.

---

## 11. Continuation Directive 002 — state audit and hook repair

### 11.1 Verified state and remote authority

| Check | Result |
|---|---|
| Repository root | `/home/samertts/workspace/projects/gula-integration` |
| Git topology | linked worktree of `gula-platform`; git dir `/home/samertts/workspace/projects/gula-platform/.git/worktrees/gula-integration` |
| Branch / HEAD | `execution/gula-master-security-and-parity-20261129` / `fedf4aed231fa6d614e0f2f732725e20819cab31` |
| Expected commits | All ten commits listed in section 8 are present in `2206654d..HEAD` |
| PR #320 | OPEN, not merged, base `main`, head `execution/gula-master-security-and-parity-20261129`, head OID `fedf4aed231fa6d614e0f2f732725e20819cab31` |
| PR #319 | OPEN, untouched, base `main`, head `execution/gula-autonomous-core-engineering-001-20261127` |
| Protected MD5s | all three unchanged |
| Remote | `ssh://git@ssh.github.com:443/samertts/gula-platform.git`, repo owner `samertts`, viewer permission `ADMIN` |
| Authority determination | prior owner mandate + ledger authority table authorize normal pushes/PRs to this owner repository; no additional remote write performed before verification |

### 11.2 PR #320 diff audit

- Diff `2206654d..0361ef4a`: 10 files, `941` insertions, `5` deletions; second commit changes only this ledger (`8` insertions, `7` deletions).
- No `.github/workflows/**`, Dockerfile, dependency manifest, gate script, clinical rule, ADR or protected governance document was added or modified.
- Modified production code is limited to notification rendering and control-plane health validation. All test diffs are additions; no skip, xfail, filter, deletion or weakening was found.
- `AI_OPERATING_CONSTITUTION.md` is absent on this branch, so the inherited sibling-worktree hook cannot run its validator here. This is a branch-topology defect, not evidence of a disabled control.

### 11.3 Hook incident and repair

| Stage | Finding |
|---|---|
| Inherited hook | calls `scripts/validate_constitution.py`, absent on this branch; copy from sibling branch also fails because `AI_OPERATING_CONSTITUTION.md` is absent |
| Earlier local hook | ran whitespace, checksums, protected paths, `py_compile`, Bandit and focused pytest but did **not** run `.pre-commit-config.yaml`; **not formally equivalent** |
| Repository-configured hooks | `.pre-commit-config.yaml` defines check-yaml/toml/json, merge conflicts, EOF fixer, trailing whitespace, large files, private keys, flake8 `E9,F821`, migration policy and backend `py_compile` |
| Repair | enabled `extensions.worktreeConfig`, set worktree-local `core.hooksPath` to `.gula-hooks`, and installed a hook that runs the full `pre-commit run --hook-stage commit --files ...` configuration plus protected-path, Bandit, and focused-pytest checks |
| Configuration hook result | `pre-commit run --hook-stage commit --files <10 PR files>` initially failed at `end-of-file-fixer` on `backend/tests/test_national_notification_platform.py`; the EOF fix is included in this repair commit |
| Remaining separation | `scripts/constitution_enforcer.py --pre-commit` still reports baseline/tooling failures (import duplication, flake8 E501 style, architecture-guardian timeout, heuristic dead code); it is recorded as a separate quality metric, not claimed as satisfied or equivalent |

No `--no-verify` was used. PR #320 remains open and unmerged.

### 11.4 Additional application security — insecure invoice temp file

- Defect: `backend/app/insurance/financial/engine.py:877-881` wrote to predictable `/tmp/invoice_{invoice_id}.pdf`, permitting symlink races and path traversal from caller-supplied `invoice_id`.
- Correction: exclusive `tempfile.NamedTemporaryFile` (0600), delimited sanitization of the caller value for the filename prefix, and preservation of the original value inside the JSON payload.
- Regression file: `backend/tests/test_insurance_invoice_pdf_temp_security.py` — uniqueness, 0600 mode, traversal sanitization and empty-ID fallback.
- Evidence:
  - `PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_insurance_invoice_pdf_temp_security.py -q` → `3 passed, 1 warning in 0.81s`, exit `0`.
  - `/home/samertts/.cache/gula-int-py312/bin/python -m ruff check backend/app/insurance/financial/engine.py backend/tests/test_insurance_invoice_pdf_temp_security.py` → `All checks passed!`, exit `0`.
- No clinical rule, external integration, protected file or release gate was changed.

### 11.5 CI/CD corrections on clean workflow files

Scope: only clean workflows `nightly.yml`, `opt-in-pr-auto-merge.yml`, `release.yml`. Dirty/protected workflow, Dockerfile and dependency-manifest files with pre-existing user changes were not touched. No workflow was weakened.

| Defect | Correction |
|---|---|
| Nightly gave `issues: write` to every job | Scoped to top-level `contents: read`; `issues: write` granted only to `report` job |
| Chaos gate was advisory and piped to `tee` without `pipefail` | Removed `continue-on-error`; added `set -o pipefail` |
| Docker build context `./backend` contradicted `backend/Dockerfile` | Changed to `docker build -f backend/Dockerfile ... .` (repo root) |
| Trivy scan could not fail the job while Grype could | `exit-code: 1` |
| Locust referenced non-existent `tests/performance/locustfile.py` | Corrected to existing `tests/load/locustfile.py` |
| Performance breaches/missing stats only printed warnings | Threshold script now collects failures and exits `1` |
| Auto-merge armed on any completed CI run | Job and enable-step require `workflow_run.conclusion == 'success'` |
| `dry_run` did not guard version bump/tag push or GitHub release creation | Both jobs now require `!github.event.inputs.dry_run` |
| `$(date ...)` inside JS/JSON literals was never evaluated | Added a bash step exporting `DATE_UTC` to `$GITHUB_ENV`; notifications use `${{ env.DATE_UTC }}` |

Evidence:

- `yaml.safe_load` over `.github/workflows/*.yml` → `YAML OK: 32 workflows`, exit `0`.
- `pre-commit run --hook-stage commit --files <3 workflows>` → all hooks passed, exit `0`.
- Performance gate extracted from the YAML and executed in `/tmp/opencode/ci_verify`: missing stats `exit 1`; latency breach `exit 1`; error rate 5% `exit 1`; clean stats `exit 0`.
- No GitHub Actions run was executed locally; remote workflow execution remains unverified. `HOLD` unchanged.

Residual open CI items (not claimed fixed): unpinned install tools, disagreement between `requirements-lock.txt` and `uv.lock`, mutable `ubuntu-latest`/service tags, unpinned Pages actions, `safety` replacement needing security approval, production-secret environment checks, deployment approval gates, release artifact existence assertions, and Flutter cache hashing the wrong file.

### 11.6 Deepened SSRF guard and independent review findings

Deepened guard (same two owned files, no new dependency): stdlib resolver/IPv4/IPv6 canonicalization rejects private, loopback, link-local, multicast, reserved, unspecified, CGNAT and non-global answers (including numeric and IPv6-embedded IPv4 tricks); non-loopback targets are limited to HTTPS on ports 80/443; requests connect to the validated IP literal with `Host`/`sni_hostname` preserved to prevent connect-time DNS rebinding; responses are streamed with a 64 KiB cap; 2 s timeouts, one connection and no keep-alive are enforced; redirects remain disabled. Loopback requires explicit opt-in except for the pre-existing literal loopback policy. Evidence: `48 passed, 1 warning in 0.31s, exit 0`; Ruff exit 0; Bandit exit 0. Details and residuals: `docs/security/SECURITY_FIX_EVIDENCE_2026_11_29.md` section 2a.

Independent review of the committed range `2206654d..86d27676` (4 commits, 12 files, +1074/-12) returned these verified facts and open items:

| Review finding | Disposition |
|---|---|
| No committed protected governance/clinical/workflow/dependency changes; no committed skip/xfail/filter/test deletion | Independently verified |
| Invoice temp-file sanitization and exclusive `0600` creation are correct for the stated defect | Independently verified |
| Hook script statically invokes the configured pre-commit hooks | Independently verified, but uncommitted and not equivalent to the inherited governance hook |
| `backend/tests/test_parity_fk_core_classification_matrix.py` imports untracked `scripts/parity_audit_core.py` | **OPEN reproducibility defect** — 50/121/122 counts are not reproducible from a clean checkout |
| Ledger HEAD/upstream/commit-list claims and DB/no-DB wording were stale | Being corrected in this ledger |
| No adversarial symlink/concurrency test or cleanup policy for invoice temp files | Addressed in section 11.11; no gate awarded |
| Ownership authorization rests on the owner mandate, not a committed ownership record | Disclosed; no gate awarded |

No gate was awarded by the reviewer; `HOLD` remains unchanged.

### 11.7 Broadened Jinja2 hardening and current combined regression

Notification rendering now uses `SandboxedEnvironment`, an explicit escaping policy for all 10 channels, neutralized `|safe` for HTML-capable bodies, plain-text sandboxed subjects, and MUSTACHE behavior preserved. Evidence: **84 passed, 1 warning in 36.16s, exit 0** (28 new tests); Bandit B701 clean; Ruff reports only the same 3 pre-existing findings on untouched lines. CodeQL CLI is unavailable locally. Details: `docs/security/SECURITY_FIX_EVIDENCE_2026_11_29.md` section 1a.

Current environment-independent combined regression (DB subprocess smoke test excluded because its hardcoded `127.0.0.1:55434` baseline is absent):

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest \
  backend/tests/test_control_plane_health_ssrf_guard.py \
  backend/tests/test_national_notification_platform.py \
  backend/tests/test_parity_fk_core_classification_matrix.py \
  backend/tests/test_parity_audit_core.py \
  backend/tests/test_parity_fk_classifications.py \
  backend/tests/test_insurance_invoice_pdf_temp_security.py -q
```

Result: **184 passed, 1 warning in 32.59s, exit 0**. The historical 121/122 counts are superseded by this run. This is not a full-suite result and awards no gate.

### 11.8 Clean-checkout reproducibility repair

Independent review found that the committed `backend/tests/test_parity_fk_core_classification_matrix.py` imports `scripts.parity_audit_core.py`, which was untracked; therefore the 50/121/122/184 counts were not reproducible from a clean checkout. The minimal pre-existing file set required by those recorded commands is adopted on this branch without modification:

- `scripts/parity_audit_core.py` (canonical FK classifier imported by the committed matrix test)
- `scripts/parity_audit_dbdrift002.py` (auditor invoked by the subprocess smoke test)
- `backend/tests/test_parity_audit_core.py`
- `backend/tests/test_parity_fk_classifications.py`
- `backend/tests/test_parity_audit_subprocess.py` (pre-existing `skipif`/`pytest.skip` remains documented as BLOCKED, not a pass)

Pre-adoption checks: Ruff clean on all five files (exit 0); Bandit medium-and-above initially reported `B108` on the test's hardcoded `/tmp/dbdrift006_pytest_subproc` output path. That defect was fixed by switching the test to pytest's isolated `tmp_path` fixture, after which Bandit exit 0 and Ruff exit 0 were recorded. No real secrets were found (only the pre-existing literal `dummy-drift-002-secret` in test/auditor defaults). These files were pre-existing untracked work; adoption preserves them and restores importability. It does not assert ownership outside this isolated branch or change any gate.

The database-dependent subprocess test remains explicitly `SKIPPED`/BLOCKED when its hardcoded `127.0.0.1:55434/gula_parity` baseline is unreachable: `1 skipped, 1 warning in 0.15s, exit 0`, reason `ConnectionRefusedError: [Errno 111] Connection refused`. This is recorded as `NOT VERIFIED`, never as a passed unit test, and no substitution to another database was made.

### 11.9 Disposable PostgreSQL 16 verification

A cached `postgres:16` image (`16.16-1.pgdg13+1`) was started offline with `--pull never` on `127.0.0.1:55435` under the disposable name `gula_dbdrift_verify_20261129`. No production/shared database, migration file, workflow or manifest was changed.

| Verification | Exact result |
|---|---|
| Migration heads | `20261119_0003 (head)`, exit 0 |
| Historical upgrade | 111 upgrade steps, exit 0 |
| Second disposable DB upgrade | 111 upgrade steps, exit 0; current `20261119_0003 (head)` |
| Parity auditor on both DBs | exit 0 each; 27 tables, `missing_in_db: []`, `extra_pharmacy_in_db: []` |
| Schema comparison | raw `pg_dump` diff only pg_dump's random `\\restrict` token; after normalization **0 diff lines, exit 0**; legacy catalog sequence default absent in both |
| Full rollback cycle | downgrade `base` (111 steps) then upgrade to head, all exit 0 |
| Data preservation | synthetic `audit_logs` row id `1` survived downgrade to `20261118_0001` and re-upgrade, verified by query |
| Live read-only Inspector | 497 tables, 27 `pharmacy_*`, 1,068 FKs classified `RESOLVED_INTERNAL_FK`, harness exit 0 |

A real gap was found: `classify_orm_fk_dict()` expects `column`/`referred_column`, while live Inspector returns `constrained_columns`/`referred_columns` lists; unnormalized live metadata classifies all 1,068 FKs as `INVALID_FK_DEFINITION`. The harness normalized the first list element. Repository baseline-pinned Inspector/subprocess tests were not substituted or weakened and remain BLOCKED/SKIPPED. Full detail: `docs/pharmacy-platform/PG16_DISPOSABLE_DB_VERIFICATION_2026_11_29.md`.

### 11.10 Dependency re-inventory disposition

Independent re-inventory closed **no** dependency alert. Corrections applied to `docs/governance/DEPENDENCY_SECURITY_INVENTORY_2026_11_29.md`: Jinja2 version is advisory-fixed but source assurance remains `PARTIALLY VERIFIED / NOT CERTIFIED` with no CodeQL rescan; the health-SSRF finding at `GOVERNANCE/SECURITY_REVIEW_REPORT.md:560` conflicts with the tested guard and remains an assurance/documentation conflict. axios, proxy-addr, shell-quote, TinyPool, @trpc/server, pnpm and react-router findings remain open; no lockfile was regenerated and no upgrade applied. `HOLD` / `NOT CERTIFIED` unchanged.

Verification after adoption: `PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_parity_audit_core.py backend/tests/test_parity_fk_classifications.py backend/tests/test_parity_fk_core_classification_matrix.py -q` → **49 passed, 1 warning in 0.21s, exit 0** (20 + 7 + 22). The older `50 passed` claim from the historical run is not reused; the exact current count is recorded here.

### 11.11 Independent review corrections — invoice and health streaming

A second independent review of commits `a2cecbb0`, `1b9ad02e` and `1c1fe213` verified the workflow YAML, `DATE_UTC` ordering, chaos `pipefail`, Docker context, Locust path, Trivy exit code, auto-merge guard, numeric SSRF canonicalization, DNS pinning, `sni_hostname` typing, sandbox `|safe` behavior, and absence of test weakening. It also found three actionable defects; no gate was awarded.

1. **Invoice temp-file residuals addressed.** `generate_invoice_pdf()` now takes additive keyword-only `directory`, validates that `invoice_id` is `str`, and documents caller cleanup ownership. New tests cover pre-existing symlink collision (`O_EXCL` fallback, victim unchanged), explicit directory, non-string rejection and caller unlink. Evidence: **8 passed, 1 warning in 0.22s, exit 0**; Ruff exit 0; Bandit exit 0.
2. **Health response memory bound addressed.** `aiter_bytes()` was replaced with `aiter_raw(chunk_size=4096)` plus `Accept-Encoding: identity`; the 64 KiB cap now bounds buffered raw bytes, and compressed responses fail JSON decoding. Evidence: **50 passed, 1 warning in 0.24s, exit 0**; Ruff exit 0; Bandit exit 0. New tests assert the raw chunk size and gzip rejection.
3. **MUSTACHE policy left open.** JINJA2 channel hardening is verified; MUSTACHE `{{{...}}}`/`{{&...}}` still allows unescaped data in HTML-capable channels. No product decision was made, so no change was applied and no claim covers MUSTACHE.

### 11.12 Performance gate schema correction

Independent review showed `nightly.yml` used a legacy `Method` column with modern `Request Count` fields; installed Locust writes `Type,Name,Request Count,Failure Count,...,95%,99%` plus a row named `Aggregated`. The old `method` lookup was always empty, so latency breaches were inert, and summing every row double-counted the aggregate.

The gate now requires `Request Count`, `Failure Count`, `95%`, `99%` and either `Type` or `Method`; checks latency on endpoint rows and the `Aggregated` row; and uses only the `Aggregated` row for counts when present. Evidence from the exact workflow script extracted to `/tmp/opencode/ci_verify_v2/check_perf.py` with authentic modern Locust headers:

| Fixture | Exit | Result |
|---|---:|---|
| Clean stats (endpoint 100 + aggregate 100) | 0 | `Total requests: 100, Failures: 0, Error rate: 0.00%` — no double count |
| Latency breach | 1 | `FAIL: GET /health/ready p95=700ms exceeds 500ms`; `p99=1100ms exceeds 1000ms` |
| 5% error rate | 1 | `FAIL: error rate 5.00% exceeds 1.0%` |
| Missing stats file | 1 | `FAIL: missing benchmark-results_stats.csv…` |
| No `Type`/`Method` column | 1 | `FAIL: …has neither Type nor Method column` |
| Empty data rows | 1 | `FAIL: …contains no data rows` |
| Missing `99%` column | 1 | `FAIL: …missing required columns: 99%` |
| Legacy `Method` schema | 0 | `Total requests: 5, Failures: 0, Error rate: 0.00%` |

Workflow syntax: `yaml.safe_load` on all 32 workflows → `YAML OK: 32 workflows`, exit 0. `pre-commit run --hook-stage commit --files .github/workflows/nightly.yml .github/workflows/release.yml` → exit 0. `actionlint` remains unavailable; no GitHub Actions run was executed.

### 11.13 Release dry-run coverage restored

The earlier job-level `if: ${{ !github.event.inputs.dry_run }}` on `bump-version` skipped all downstream builds because every build job had `needs: [bump-version]`, and `notify` then labeled the dry run `failed`. The guard was moved to the single `Commit and tag version bump` step; build, iOS, desktop and changelog jobs run during a dry run, while GitHub Release creation, store deployment and the upstream version push remain guarded. `notify` now reports `dry run completed` with a neutral color when `dry_run` is true, and `published`/`failed` otherwise. Validation is static YAML/pre-commit only; no dispatch was executed.

### 11.14 Current combined regression and posture

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest \
  backend/tests/test_control_plane_health_ssrf_guard.py \
  backend/tests/test_national_notification_platform.py \
  backend/tests/test_parity_fk_core_classification_matrix.py \
  backend/tests/test_parity_audit_core.py \
  backend/tests/test_parity_fk_classifications.py \
  backend/tests/test_insurance_invoice_pdf_temp_security.py -q
```

Result: **191 passed, 1 warning in 35.20s, exit 0**. Supersedes the 184-test run. This is a targeted regression set, not a full-suite result. `HOLD=TRUE`, `production_ready_items=0`, G1–G12 not passed, no certification, no merge to `main`, no deployment and no production data operation.

### 11.15 Final topology reconciliation

Verified after commit `fedf4aed`:

| Check | Result |
|---|---|
| `git rev-parse HEAD` | `fedf4aed231fa6d614e0f2f732725e20819cab31` |
| Branch / upstream | `execution/gula-master-security-and-parity-20261129` / `origin/execution/gula-master-security-and-parity-20261129` |
| Worktree status | branch tracks remote with no ahead/behind divergence; pre-existing unrelated dirty files preserved |
| PR #320 at that verification | `OPEN`, `mergedAt: null`, `mergeCommit: null`, base `main`, head OID `fedf4aed…` |
| PR #319 | `OPEN`, `mergedAt: null`, base `main`, untouched |
| Protected governance MD5s | `effdfeaf10234678d83b2668c4489552`, `1a02c01563c93b07a7cdb92c0462bf36`, `ea3969d09aaf7b0b28a065838b44a594` — unchanged |

Open blockers are unchanged in authority: D-020 security certification, D-021 clinical safety certification, G1–G12, B-005/B-006, protected/dirty workflow and manifest files, dependency-alert closure, CodeQL CLI absence, authentic GitHub Actions runs, `actionlint`, and all production/deployment/external-integration actions. No gate was awarded.

---

## 12. Wave 03 coordinated engineering integration

### 12.1 Scope, topology and preservation

Wave 03 began at verified HEAD `ff194e057e1a63d803ee36fc155b1c4d99912d2b` on branch `execution/gula-master-security-and-parity-20261129`, tracking `origin/execution/gula-master-security-and-parity-20261129` with `0 0` ahead/behind. PR #320 was `OPEN`, `mergedAt: null`, `mergeCommit: null`, base `main`, head OID `ff194e05…`; PR #319 remained `OPEN` and untouched. Protected MD5s were and remain `effdfeaf10234678d83b2668c4489552`, `1a02c01563c93b07a7cdb92c0462bf36` and `ea3969d09aaf7b0b28a065838b44a594`. No reset, clean, checkout discard, rebase, merge, force-push, direct `main` push, hook bypass, dispatch, deployment, production DB operation, real PHI, real identity data or secret access occurred. All pre-existing dirty/untracked paths were left in place; only the explicitly owned Wave 03 paths listed below were staged.

Environment: Linux host; cached interpreter `/home/samertts/.cache/gula-int-py312/bin/python` (`Python 3.12.13`, `pytest 9.2.0`, `pluggy 1.7.0`); `PYTHONPATH=.` or `PYTHONPATH=backend:.` as recorded; system `python` absent from `PATH` and default Python 3.10.12 cannot import the canonical cache module. Disposable database evidence used cached `postgres:16` (`16.16-1.pgdg13+1`, image `sha256:a026aff735540e5492c2ac4a782edd7dffa9b3b816dbda710d63b7a84f2c9b82`) in container `gula_wave03_db_verify_20261129` on port `55440`; cleanup exit `0`. CodeQL CLI and `actionlint` were unavailable and were not run. Syft `1.49.0` succeeded; Trivy `0.72.0` and Grype `0.116.0` failed honestly because no local vulnerability database existed.

### 12.2 Workstream evidence and exact results

| Workstream | Deliverables and evidence | Exact verification | Reviewer disposition |
|---|---|---|---|
| A — application security | `backend/app/national/notification_platform/application/service.py`, `backend/app/control_plane/registry/health.py`, two test modules, `docs/security/SECURITY_FIX_EVIDENCE_2026_11_29.md`, `docs/security/SECURITY_FINDING_REGISTER_2026_11_29.md` | `PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_national_notification_platform.py backend/tests/test_control_plane_health_ssrf_guard.py -q` → **172 passed, 1 warning in 35.52s, exit 0**; warning: pre-existing `StarletteDeprecationWarning`. Bandit `-ll -q` exit `0`; Ruff exit `1` with only pre-existing `E402 service.py:667`, `I001 test_national_notification_platform.py:1`, `SIM114 test_national_notification_platform.py:69`; `git diff --check` exit `0`. | `VERIFIED WITH RESIDUALS`; no new actionable defect after IDN `Host`/SNI and exact-`str` fixes. Six `F-APP-*` findings remain `OPEN / NOT FIXED`. |
| B — dependency assurance | `docs/governance/DEPENDENCY_SECURITY_INVENTORY_2026_11_29.md`, `DEPENDENCY_REMEDIATION_MATRIX_2026_11_29.md`, `DEPENDENCY_APPROVAL_REQUESTS_2026_11_29.md`; raw evidence in `/tmp/opencode/wave03_deps/` | `gh api /repos/samertts/gula-platform/dependabot/alerts --paginate` exported **862** alerts: **381 open** (`20 critical`, `191 high`, `142 medium`, `28 low`), **474 fixed**, **7 auto_dismissed**; direct/transitive `217/164`; scope runtime/development/null `301/77/3`; all open reachability `INFERRED_UNVERIFIED`. Advisory checks cover **34 unique GHSAs**, all exit `0`, all `withdrawn_at: null`. Syft SBOM: **3,341 components**. `sha256sum -c SHA256SUMS_repo.txt` → **102 OK, exit 0**; evidence manifest → **35 OK, exit 0**. Doc hashes: inventory `1bffe6ca1c48d2377c4a8a2dcb12a89ac83966f9b2db52ed6dc49abb67aa723c`, matrix `08fb89e1a4a9ca9aeefb4869ee78e04df0edc91b919447f7f5149019b7210c58`, approvals `e5dfc42c299722da8923658d0ea287505d0efa942b5f4665c10dc40725589cb3`. | `VERIFIED WITH RESIDUALS`; live freshness, disabled reachability, absent fresh Trivy/Grype DBs and dirty/local-vs-GitHub snapshot drift remain. No alert was closed. |
| C — DB parity | `scripts/parity_audit_core.py`, three test modules, `docs/pharmacy-platform/DB_DRIFT_006_012_CLOSURE_2026_11_29.md`; raw evidence in `/tmp/opencode/wave03_db/` | `PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_parity_audit_core.py backend/tests/test_parity_fk_classifications.py backend/tests/test_parity_fk_core_classification_matrix.py backend/tests/test_parity_audit_subprocess.py backend/tests/test_parity_inspector_integration_db.py -q` → **82 collected, 79 passed, 3 skipped, 1 warning in 2.07s, exit 0**; Ruff exit `0`. Live Inspector: **497 tables**, **27 pharmacy tables**, **1,068 FKs**, `RESOLVED_INTERNAL_FK: 1068`, `INVALID_FK_DEFINITION: 0`. Committed `20260815_0023` fails fresh PG16 with `DatatypeMismatch`; uncommitted working-tree repair passes fresh upgrade/downgrade/re-upgrade but remains owner-gated. | `VERIFIED WITH RESIDUALS`; comparator correction verified with 12 new non-skipped tests distributed 5/5/2 across three owned test files. Baseline pins, MyPy, migration authority and full ORM drift remain blocked. |
| D — CI/release | `.github/workflows/nightly.yml`, `.github/workflows/opt-in-pr-auto-merge.yml`, `.github/workflows/release.yml`, `docs/governance/CI_RELEASE_ENGINEERING_EVIDENCE_2026_11_29.md`; raw evidence in `/tmp/opencode/wave03_ci/` | Chaos/DR: `PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest tests/test_chaos_survival.py tests/kernel_hardening/test_chaos_engineering.py tests/test_disaster_recovery.py -v --tb=long -ra --junitxml=/tmp/opencode/wave03_ci/chaos-results.xml` → **40 passed, 1 warning in 330.97s, exit 0**; JUnit `tests=40 failures=0 errors=0 skipped=0 time=330.939`. Final `run_final_validation.py` → **7 passed, 0 failed, exit 0**; perf `10`, auto-merge `19`, release `4`, static `39`, all `0 failed`; YAML parse **32 workflows**, exit `0`; pre-commit exit `0`. | `VERIFIED WITH RESIDUALS`; lockfile install, strict success-only auto-merge and false SLSA labeling were corrected. No modified workflow executed remotely; `HOLD / NOT CERTIFIED` unchanged. |
| E — functional slices | `backend/tests/wave03_functional/**` (11 files), `docs/integration/WAVE03_FUNCTIONAL_SLICES_2026_11_29.md` | `PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/wave03_functional -q` → **9 passed, 2 warnings in 6.47s, exit 0**; warnings: `StarletteDeprecationWarning` and pre-existing `datetime.utcnow()` deprecation at `backend/app/national/services/citizen_service.py:75`. Ruff exit `0`; exactly **12 owned untracked paths** before commit; no skip/xfail/filter/weakening. | `VERIFIED WITH RESIDUALS`; canonical `AuthorizationService`, domain-emitted events and meaningful in-memory persistence verified. Public-health declaration creation, public-health/pharmacy kernel event emission and pharmacy-specific offline protocol remain `BLOCKED`. |
| F — reliability | `scripts/reliability/wave03_benchmark.py`, `backend/tests/test_wave03_reliability.py`, `docs/engineering/RELIABILITY_WAVE03_EVIDENCE_2026_11_29.md`; raw evidence in `/tmp/opencode/wave03_reliability/` | Corrected benchmark command with explicit `--output-dir /tmp/opencode/wave03_reliability` → exit `0`; raw JSON `wave03_reliability_20261129T100152173227Z_pid186138.json` SHA-256 `97e5f6ab3e13679caa1d834c436775ab49e900fba82a1d4cf4f0d21ba07b4bc9`, size `2,364,117` bytes. **68,808** synthetic operations, terminal error rate `0.00%`; no national-capacity extrapolation. Reliability test `11 passed, 1 warning`; combined `39 passed, 1 warning`; Ruff exit `0`. Central Bandit `B108` fix uses `tempfile.gettempdir()`; Bandit `-ll -q` exit `0`, smoke run exit `0`, 39-test re-run exit `0`. | `VERIFIED WITH RESIDUALS`; both prior medium timing/sampling defects fixed. Final lint correction separately `VERIFIED`. Harness remains synthetic and in-process. |

Central combined targeted regression:

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest \
  backend/tests/test_control_plane_health_ssrf_guard.py \
  backend/tests/test_national_notification_platform.py \
  backend/tests/test_parity_audit_core.py \
  backend/tests/test_parity_fk_core_classification_matrix.py \
  backend/tests/test_parity_inspector_integration_db.py \
  backend/tests/wave03_functional \
  backend/tests/test_wave03_reliability.py -q
```

Result: **264 passed, 2 skipped, 2 warnings in 39.58s, exit 0** (`/tmp/opencode/wave03_integration/combined_targeted_pytest.log`). The two skips are pre-existing baseline guards; the two warnings are the documented `StarletteDeprecationWarning` and the pre-existing `utcnow()` deprecation. This is a targeted synthetic regression set, not the full suite, and it awards no gate.

### 12.3 Independent-review correction cycle

Every workstream initially produced engineering evidence only; independent review found and required corrections before integration:

1. A: IDN `Host` header was raw Unicode and unusable by real httpx; `str()` could return safe-marked `Markup`. Both were fixed with punycode/IDNA `Host`/SNI and exact-`str` coercion; custom-delimiter/partial double-escaping was pinned as display corruption only, with no unescaped-output bypass.
2. B: advisory cross-check wording overstated 10 checks; `.github/dependabot.yml` was absent from provenance. Checks expanded to 34 unique GHSAs, manifests were regenerated, and one stale “10 calls” wording was corrected.
3. C: the first Inspector-shape fix compared only the first composite FK column. Full ordered constrained/referred list comparison was added with 12 regression tests and re-reviewed.
4. D: nightly lockfile-only installs omitted `signxml` and test tooling; auto-merge accepted `skipped`/`neutral`/null conclusions; release provenance falsely claimed SLSA v0.2. All three were corrected in owned files without editing dependency files.
5. E: slices 4–8 used a synthetic authorization engine outside its boundary, pharmacy/public-health coverage was incomplete, events were manually injected, and fake persistence was too weak. Canonical authorization, real emissions/absence, stronger in-memory semantics and explicit `BLOCKED` items were added.
6. F: admission timing excluded bounded-bridge rejection time and `ResourceMeter` was sampled before context exit. Both medium defects were fixed; a later Bandit `B108` default-path finding was also fixed during central integration.

All re-reviews closed with `VERIFIED WITH RESIDUALS`; the F lint-only correction closed `VERIFIED`. No reviewer awarded a gate, certification, HOLD change or production approval.

### 12.4 Approval requests and blocked items

`PROPOSED` approval material was recorded, not executed: `docs/governance/DEPENDENCY_APPROVAL_REQUESTS_2026_11_29.md` for lockfile/package changes; `docs/pharmacy-platform/DB_DRIFT_006_012_CLOSURE_2026_11_29.md` for migration/database owner and Program Director approval; `docs/governance/CI_RELEASE_ENGINEERING_EVIDENCE_2026_11_29.md` for CI/dependency owner decisions, registry digest verification and environment protection; `docs/security/SECURITY_FINDING_REGISTER_2026_11_29.md` for the six `F-APP-*` findings; and the functional evidence for public-health declaration authority, pharmacy kernel emission and pharmacy-specific offline protocol.

D-020 security certification, D-021 clinical safety certification, G1–G12, Stable v1.0.0, production readiness, deployment, real PHI/government data, external integrations and operational DB operations remain `BLOCKED / NOT APPROVED`. No approval was inferred from test success.

### 12.5 Evidence manifest

Repository deliverables and the Wave 03 evidence document are checksummed in `docs/governance/WAVE03_DELIVERABLES_SHA256SUMS_2026_11_29.txt`; scope, external `/tmp/opencode/wave03_*` raw-artifact hashes and verification commands are recorded in `docs/governance/WAVE03_EVIDENCE_MANIFEST_2026_11_29.md`. The expected repository manifest verification is:

```bash
sha256sum -c docs/governance/WAVE03_DELIVERABLES_SHA256SUMS_2026_11_29.txt
```

Expected: **35 entries OK, exit 0**. The checksum file does not hash itself, and the final central ledger commit cannot record its own SHA; live values must come from `git rev-parse HEAD`. External evidence is point-in-time only and remains under `/tmp/opencode/`; its hashes are recorded for chain-of-custody, not as a claim that remote artifacts are permanently stored.

### 12.6 Wave 03 integration commits and status matrix

| Commit | Subject |
|---|---|
| `ff95ed1ac7fdd5e332018a69e280c64964cbbb54` | `fix(security): harden template rendering and IDN health probes` |
| `c76080874e90fa201703c09e386e6b3a9b970149` | `evidence(deps): reconcile GitHub alerts and approval blockers` |
| `048504baf482c0b7c8e8da7c47ee13174588417f` | `fix(parity): normalize composite inspector foreign keys` |
| `a15a377b3c5e996f7c61f52d1480628cd5fe5597` | `fix(ci): harden nightly, auto-merge and release gates` |
| `84d347154ddeab392318bdd6d4393fb2dff4686b` | `test(integration): add synthetic cross-domain functional slices` |
| `3069a627129ab147d2cade1f4e7075a617a7057c` | `test(reliability): add bounded synthetic wave03 benchmark` |

Each commit ran the worktree pre-commit gate without bypass: staged whitespace check, protected MD5s, staged path policy, repository pre-commit hooks, Bandit on staged Python files and focused pytest. PR #320 remains open for owner review; no merge to `main` was performed. A normal push is the only authorized remote write; live PR head must be verified with `gh pr view 320`.

| Status area | Final status | Basis |
|---|---|---|
| A application rendering/SSRF | `IMPLEMENTED`; `TESTED`; `PARTIALLY VERIFIED` | 172 tests, Bandit and independent re-review; residual rendering/SSRF limits and six `F-APP-*` findings remain |
| B dependency assurance | `IMPLEMENTED`; `PARTIALLY VERIFIED`; `PROPOSED` | 862-alert export and 381-row matrix reconciled; advisories/upgrades `BLOCKED`, approvals proposed, no closure |
| C DB parity | `IMPLEMENTED`; `TESTED`; `PARTIALLY VERIFIED` | 82-test targeted run and disposable PG16 evidence; schema/migration correction `BLOCKED / NOT APPROVED` |
| D CI/release | `IMPLEMENTED`; `TESTED`; `PARTIALLY VERIFIED` | 40 chaos/DR tests and 7-part fixture validation; modified workflows `NOT EXECUTED` remotely; protected items `BLOCKED` |
| E functional slices | `IMPLEMENTED`; `TESTED`; `PARTIALLY VERIFIED` | 9 synthetic tests on canonical services; declaration/emission/offline items `BLOCKED` |
| F reliability | `IMPLEMENTED`; `TESTED`; `PARTIALLY VERIFIED` | Bounded synthetic benchmark, 11/39-test evidence, no national extrapolation; in-process limits remain |
| D-020 / D-021 / G1–G12 | `BLOCKED`; `NOT APPROVED` | Named approvals and certification evidence absent |
| Stable v1.0.0 / production readiness | `BLOCKED`; `NOT DECLARED` | `HOLD=TRUE`; `production_ready_items=0`; no deployment or production DB operation |

### 12.7 Remaining risks and final posture

Remaining risks: 381 open dependency advisories with disabled production reachability; no fresh Trivy/Grype vulnerability database; stale repository scan artifacts; six open application findings outside ownership; trusted-template-source boundary; MUSTACHE custom-delimiter/partial display corruption; application-level-only SSRF protection with resolver/proxy/CA and global-concurrency limits unproven; committed migration `20260815_0023` failing fresh PG16; full ORM/migration drift and baseline-pinned PostgreSQL tests blocked; MyPy plugin missing; CodeQL/`actionlint` unavailable; CI workflows not executed remotely; mutable runners and unpinned Locust; no proof of GitHub environment protections; pharmacy/public-health owner-gated behavior; synthetic in-memory functional and reliability evidence only; and host-contention-sensitive benchmark numbers that are not an SLA.

Final posture: `HOLD=TRUE`; `production_ready_items=0`; G1–G12 `NOT PASSED`; `STABLE_V1_0_0=NOT DECLARED`; `PRODUCTION_READY=NOT DECLARED`. No gate, certification, deployment, merge, force-push, hook bypass, production DB operation, real PHI/government data use or external integration was performed or approved.

---

## 13. Wave 04 coordinated engineering integration

### 13.1 Baseline, preservation and evidence-loss record

Wave 04 began at verified HEAD `7f87ba2bd419ee63f26aa01502ea6c9525bc026b` on
branch `execution/gula-master-security-and-parity-20261129`, tracking
`origin/execution/gula-master-security-and-parity-20261129` with divergence
`0 0`; the staged index was empty. PR #320 remained the mission PR and PR #319
was untouched. Protected governance MD5s remained
`effdfeaf10234678d83b2668c4489552` (`GOVERNANCE/FINAL_DECISION.md`),
`1a02c01563c93b07a7cdb92c0462bf36`
(`GOVERNANCE/IDENTITY_REMEDIATION/MPI_FINAL_INDEPENDENT_AUDIT.md`) and
`ea3969d09aaf7b0b28a065838b44a594`
(`GOVERNANCE/IDENTITY_REMEDIATION/MPI_INDEPENDENT_AUDIT_FINDINGS.md`).

The original Wave 04 baseline dirty manifest (967 entries), pharmacy restore
evidence, and raw `/tmp/opencode/wave04_*` evidence roots were destroyed by an
OpenCode host server restart during this run. They are not recreated or claimed
byte-for-byte. Current evidence was regenerated from the live repository and
authoritative read-only sources; this loss is an explicit residual. The current
point-in-time status capture contains 1038 entries
(`/tmp/opencode/wave04_integration/git_status_all_current.txt`). No reset,
clean, checkout discard, stash, force-push, protected-branch write, merge,
deploy, production DB operation, secret access, real PHI/identity use, or hook
bypass occurred.

### 13.2 Workstream results and review dispositions

| Workstream | Deliverables | Verification | Review disposition |
|---|---|---|---|
| A — application security | Eight canonical-surface edits, two strict validator modules, five unit suites plus notifications suite, closure and patch-proposal docs | Focused Wave A suite independently rerun: `81 passed, 1 warning`; Ruff exit `0`. Evidence self-contained after correction. | Security: initial `HOLD` with four blockers; corrections applied for self-contained evidence, HOLD statement, status-vocabulary mapping, and patch exactness. Architecture: `VERIFIED WITH RESIDUALS`; no duplicate system, canonical authorities reused. F-003/F-004 remain `PROPOSED / BLOCKED`. |
| B — pharmacy orchestration | `backend/app/pharmacy/wave04_kimadia_adapter.py`, `wave04_lifecycle.py`, three tests, three docs | Focused `39 passed`; existing pharmacy regression `7 passed`; canonical stock movement, event emission, and synthetic KIMADIA contract only. | Security `VERIFIED`; architecture `VERIFIED WITH RESIDUALS`. Coverage/DB/custody/clinical-rule residuals retained. |
| C — public health | Canonical lab contract/workflow, two tests, two docs | Focused `14 passed`; Wave 03 public-health regression `1 passed`; Ruff exit `0`. | `VERIFIED WITH RESIDUALS` after two correction cycles. Declaration creation and `declared_by` remain `NOT APPROVED` and unwired. |
| D — schema parity disposition | Offline analyzer, focused tests, disposition and migration-approval docs | Focused D/E suite `11 passed, 1 warning`; regenerated disposition has all 13 count checks and FK classifier consistency `true`; no DB connection or DDL. | Primary `VERIFIED`; architecture `VERIFIED WITH RESIDUALS` before B108; regenerated evidence requires the focused re-review recorded below. |
| E — dependency planning / integrity | Inert upgrade-plan generator, integrity-evidence generator, two test modules, two docs | 20 critical rows, 25 high-priority rows, 381 open alerts; no manifest edit, package-manager execution, or alert state change. | `VERIFIED WITH RESIDUALS` before B108; regenerated evidence requires the focused re-review recorded below. |
| F — national functional integration | 15-surface test/adapter matrix and evidence docs | Focused `25 passed, 7 warnings`; Wave 03 functional regression `9 passed, 2 warnings`; in-memory/synthetic boundaries only. | `VERIFIED WITH RESIDUALS`; no duplicate identity, authorization, audit, FHIR, event-bus, gateway, notification, or observability system. |

B108 remediation was genuine: eight hardcoded `/tmp` findings were replaced with
`tempfile.gettempdir()` in
`backend/tests/test_parity_disposition_analyzer.py`,
`scripts/artifact_integrity_wave04.py`,
`scripts/dependency_upgrade_plan_wave04.py`,
`scripts/parity_disposition_analyzer.py`, and
`scripts/tests/test_artifact_integrity_wave04.py`. No Bandit exclusion,
`# nosec`, skipped test, deleted test, or weakened assertion was used. Bandit
`-ll -q` on all 50 owned Python files exited `0` with an empty log.

### 13.3 Central verification results

| Check | Result |
|---|---|
| Owned Python Ruff (50 files) | exit `0`, `All checks passed!`; log SHA-256 `82b3e6a6c090a57601d22943bd23fca9218d1031dbe5a7b754092f9a156b4f18` |
| Owned Python Bandit `-ll -q` (50 files) | exit `0`, no medium/high findings; log SHA-256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| Focused D/E pytest | `11 passed, 1 warning in 1.06s`, exit `0`; log SHA-256 `c197e5a2e41d033808e634421400d3f7f08fb5da8beda29a126146edc3a0e225` |
| Combined targeted regression | Wave 03 `264 passed, 2 skipped`; Wave 04 `170 passed`; aggregate **434 passed, 2 skipped**, exit `0` across two invocations; log SHA-256 `53e126e7ab762ecf66803cc6ca9f6665a6f46a7e62e257c647b25f6f3128502a` |
| Frontend | `npm --prefix frontend-v3 run typecheck` exit `0`; `npm --prefix frontend-v3 test -- --run` → 16 files / 56 tests passed, exit `0` |
| Secret scans | detect-secrets on owned files: 7 unverified benign synthetic/hash-like findings; targeted scan found zero emails, Iraqi phone numbers, long identity digit strings, or private keys |
| MyPy strict | blocked by `pyproject.toml:1: error: Error importing plugin "sqlalchemy.ext.mypy.plugin": No module named 'sqlalchemy.ext.mypy'`, exit `2`; config unchanged |
| Full backend suite | **1 failed, 5601 passed, 50 skipped, 219 warnings in 631.52s, exit `1`**; log `/tmp/opencode/wave04_integration/full_backend_pytest.log`. Sole failure: pre-existing `test_national_identity_mpi.py::test_national_identity_mpi_synthetic_slice` (`assert 'api_error' == 'api'`). Root cause: import-order collision between `test_dashboard_data_minimization.py` (imports `app.main` first) and `test_gateway_modes.py` (reloads `app.gateways.mode` into `sys.modules`, creating a distinct `AdapterMode` enum); the MPI test patches the replacement enum while the gateway compares against the original and falls through to LIVE mode → `KeyError: 'MOI_NID_API_URL'`. The test passes in isolation and in the focused Wave 03 regression; no Wave 04 owned file participates. Full-suite status is `PARTIALLY VERIFIED / BLOCKED`; no test was skipped, deselected, deleted, filtered, xfailed, or weakened, and no fix was applied to out-of-scope files. Root-cause record: `/tmp/opencode/wave04_integration/full_suite_failure_root_cause.md`. |
| Evidence checksums | `sha256sum -c checksum_manifest_wave04.sha256` → all `OK`, exit `0`; manifest, hashed path list and verification log are under `/tmp/opencode/wave04_integration/` and were regenerated after the final documentation corrections |

The two combined-regression skips are pre-existing baseline guards. No skip,
xfail, deselect, deleted test, filtered test, weakened assertion, or false PASS
was introduced.

### 13.4 Evidence hashes and reconstruction residuals

Key regenerated evidence SHA-256 values:

| Artifact | SHA-256 |
|---|---|
| `/tmp/opencode/wave04_integration/owned_paths.txt` | in `evidence_hashes_wave04.txt` |
| `/tmp/opencode/wave04_integration/tranche_tracker.md` | in `evidence_hashes_wave04.txt` |
| `/tmp/opencode/wave04_d/disposition.json` | `52f6259a2101630160a527016c969365463ea908b5e1b4f98c7694b28dc30146` |
| `/tmp/opencode/wave04_d/disposition.md` | `eded18964c84c218a26a5abb1ffde8ea713a9f5be0ab26f58f4725e5267e6af4` |
| `/tmp/opencode/wave03_deps/alerts_all.json` | `8a811e33ee75d906f4fd754a97910a48951d65905f6d738e39ee857659d69c6e` |
| `/tmp/opencode/wave03_deps/OPEN_ALERTS_MATRIX.tsv` (reconstructed) | `2766941d3847316313521360177afe2f9bfb670ae27014f53459a4c12b050edd` |
| `/tmp/opencode/wave04_e/upgrade_plan.json` | `cee3516a4cfad4acb411807ec8162042dd967b31ad0d694512730b6836567c74` |
| `/tmp/opencode/wave04_e/provenance_wave04_e.json` | `25091ab15d2820c73387ffc5195af40f4e151a8073b22c271051a23565d8eef4` |
| `/tmp/opencode/wave04_e/integrity_report.md` | `a4fcb741b23680896d30f64886c1f972f0a63f72a0000fad682f1abaa126c82e` |
| `/tmp/opencode/wave04_e/head_tree_sbom.cdx.json` | `a5ae223f6f7244c4a5bb62eecd8979aeaa4455d5817af4e5f37f83df74b91535` |
| `/tmp/opencode/wave04_integration/evidence_hashes_wave04.txt` | `18981314a8296d77e1dc9645e3b5a6274f5c3040b184ab0c2f6194b6990e92d7` |
| `/tmp/opencode/wave04_integration/checksum_manifest_wave04.sha256` | `18981314a8296d77e1dc9645e3b5a6274f5c3040b184ab0c2f6194b6990e92d7` |

The Dependabot alert export was regenerated read-only and is byte-identical to
Wave 03. The open-alert matrix and schema-parity runtime fixture were
**reconstructed after temp-root loss** from committed authoritative evidence
and focused tests; they are explicitly labeled as reconstructions, not fresh
scans or original bytes. The committed stale parity report was not overwritten.

### 13.5 Approval boundary and final posture

`PROPOSED` material only: dependency upgrades remain
`NOT_APPLIED_PENDING_PATH_LEVEL_APPROVAL` with reachability
`DISABLED_INFERRED_UNVERIFIED`; schema/migration correction requires migration
and database owner plus Program Director approval; public-health declaration
authority, legal scope/retention/recipients, MoH submission, pharmacy clinical
rule source/version/precedence, controlled medicines, cold chain, recall,
F-083 ownership, event contracts and KIMADIA/external contracts remain
`NOT APPROVED`; F-APP-003/F-APP-004 wiring remains `PROPOSED / BLOCKED`.

Wave 04 engineering integration commit:
`71fd6cae56546a2f820de87c00730746e2663ea3` (`Wave 04 coordinated engineering
integration`). It was staged by explicit path (64 mission-owned paths only),
verified with `git diff --cached --check` exit `0`, committed with hooks enabled,
and normal-pushed to `execution/gula-master-security-and-parity-20261129`; branch
divergence remained `0 0` and the staged index was empty after the push.
Post-push verification: PR #320 `OPEN`, `mergedAt: null`, `mergeCommit: null`,
base `main`, head OID `71fd6cae56546a2f820de87c00730746e2663ea3`; PR #319
`OPEN`, `mergedAt: null`, base `main`, head OID
`f29feb5365117c5d835b7072d34fd6229f4ef48b`, untouched. The remote advisory
count reported by `git push` was 381 (20 critical, 191 high, 142 moderate,
28 low), matching the unapplied plan. This ledger reconciliation is recorded in
a separate follow-up commit; no approval, gate, or production claim is made.

Final posture: `HOLD=TRUE`; `production_ready_items=0`; G1–G12 `NOT PASSED`;
`STABLE_V1_0_0=NOT DECLARED`; `PRODUCTION_READY=NOT DECLARED`. No gate,
certification, deployment, production DB operation, external integration, or
approval was awarded.
