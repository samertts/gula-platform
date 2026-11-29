# CI Release Engineering Evidence — 2026-11-29

**Mission:** `GULA-MASTER-EXECUTION-2026-001` — Wave 03
**Repository state:** `ff194e057e1a63d803ee36fc155b1c4d99912d2b` on `execution/gula-master-security-and-parity-20261129`
**Release posture:** `HOLD` — no gate was awarded and no production claim is made.
**Authority documents read first:** `docs/governance/GULA_MASTER_EXECUTION_LEDGER.md`, `docs/governance/CI_WORKFLOW_DEFECT_INVENTORY_2026_11_29.md`.

## 1. Scope and safety boundary

Modified working-tree files, and only these:

1. `.github/workflows/nightly.yml`
2. `.github/workflows/opt-in-pr-auto-merge.yml`
3. `.github/workflows/release.yml`
4. This new evidence file, `docs/governance/CI_RELEASE_ENGINEERING_EVIDENCE_2026_11_29.md`

Not performed:

- No `git add`, commit, push, merge, reset, clean, checkout, or stash operation.
- No workflow dispatch, release dispatch, deployment, secret read, or secret value output.
- No modification of protected/dirty workflows, `dependabot.yml`, Dockerfiles, manifests, ledger, security docs, database docs, or source files.
- No new action SHA was invented. Every action reference in the three owned files was already SHA-pinned at HEAD; the comparison command in §4 confirms `NEW_ACTION_SHA_COUNT=0`.

Constitution check: no commercial or proprietary dependency was introduced; no new external service was added; no dependency lockfile was regenerated; local self-hosted tooling and repository-pinned actions were reused.

## 2. Changes made

### 2.1 `.github/workflows/nightly.yml`

| Lines | Defect addressed | Change |
|---|---|---|
| `61`, `74`, `142`, `150`, `215`, `223` | Mutable service tags | `postgres:17-alpine` and `redis:7-alpine` pinned to digests observed in the local Docker image cache. See §4 for provenance and the registry-verification residual in §6. |
| `91-106`, `162-177`, `235-251` | Broken dependency install set | Restored `pip install -r backend/requirements.txt` plus `pip install -r backend/requirements-dev.txt` in the integration, chaos and benchmark jobs. The dirty/unowned `backend/requirements-lock.txt` omits `signxml`, `pytest-timeout`, `ruff` and `psycopg[binary]`, so lockfile-only installation is `BLOCKED` pending schema-owner/dependency-owner approval. |
| `91-101`, `162-172`, `235-245` | Weak test-key/environment posture | Added fail-closed preflight guards requiring approved `ENV`/`RUNTIME_MODE` values and run-scoped placeholder keys. These guard workflow configuration; they do not claim production-secret negative testing. |
| `179-200` | Broken chaos entry point and ineffective failure propagation | Replaced `make chaos` (the Makefile target points to a backend path that does not exist) with direct pytest execution of `tests/test_chaos_survival.py`, `tests/kernel_hardening/test_chaos_engineering.py` and `tests/test_disaster_recovery.py`; added `set -euo pipefail`, JUnit XML, and upload of both log and XML. |
| `344-371` | Missing/non-numeric latency values could be ignored | Added `int_value()` and `require_latency=True` for the `Aggregated` row; non-numeric or missing p95/p99 now fails when requests exist or the aggregated row is present. |
| `439`, `452-495` | Failure reporting was not derivable from dependency results | `Generate nightly report` now emits a `failed` output from the seven `needs.*.result` values and writes an overall PASSED/FAILED summary. |
| `497-516` | Issue creation used un-awaited `github.rest.issues.create` and step-local `failure()` | Issue creation is gated on `steps.report.outputs.failed == 'true'` and awaits the REST call. |

### 2.2 `.github/workflows/opt-in-pr-auto-merge.yml`

| Lines | Defect addressed | Change |
|---|---|---|
| `26-28`, `33-47`, `207-219` | Top-level write permissions | Top level is now `contents: read`, `pull-requests: read`; `evaluate` is read-only with `checks: read` and `statuses: read`; only the separate `arm` job has `pull-requests: write`. |
| `75`, `84`, `91` | Stale SHA risk | Pull request head SHA is resolved and exported for later verification. |
| `95-120` | Fork/base/draft/label policy | `main` base, same-repository head, open non-draft status, and explicit `automerge-approved` label are enforced before eligibility. |
| `127-182` | Check conclusions other than exact success | New `Verify completed checks for candidate SHA` step requires a successful `CI Pipeline` check run for the exact PR head SHA, requires every check run to be `completed` with `conclusion == "success"`, requires every legacy status to be `success`, and rejects a workflow_run SHA mismatch. `skipped`, `neutral`, `null`, failed, cancelled, timed-out and pending results all fail closed. |
| `186-204` | Auditability | Summary records PR number, mode, eligibility, checks verification, no bypass, and no production merge/deploy by this workflow. |
| `207-224` | Privilege separation | Auto-merge enablement moved to a separate `arm` job that requires both `eligible == true` and `checks_ok == true`. Branch protection and required reviews remain authoritative. |

### 2.3 `.github/workflows/release.yml`

| Lines | Defect addressed | Change |
|---|---|---|
| `21-24` | Least privilege | Top level remains `contents: read`, `packages: none`, `pull-requests: none`. |
| `70`, `218`, `395` | Unprotected production mutation paths | Added `environment: release-tag`, `release-publication` and `store-release` gates. Their required reviewers/protection rules are not verifiable from the repository and are listed in §6. |
| `138-146` | Dry-run push safety and accidental file inclusion | Tag/push already guarded by `!github.event.inputs.dry_run`; replaced `git add -A` with explicit `mobile/version.json` plus `git add -u` for only the five version-bearing paths. |
| `205-206` | Dry-run changelog artifact side effect | `Upload changelog` is skipped during dry runs while changelog generation still runs, preserving the ledger's requirement that dry runs still build. |
| `236-367` | Release artifacts could be missing/empty and no integrity evidence was published | Added assertions for all eight expected artifact families and a non-empty `CHANGELOG.md`; generates `SHA256SUMS.txt`, custom artifact-hash `release-provenance.json` using `urn:gula:release-engineering:artifact-provenance:v1`, and an artifact-hash SPDX document `release-sbom.spdx.json`; uploads them as `release-integrity-evidence`. |
| `367-388` | Evidence not attached to publication | Attaches the three evidence files to the GitHub Release. |
| `390-395` | Store deployment gate | Store deployment remains guarded by `skip_stores` and `dry_run` and now also requires the `store-release` environment. |

The generated SBOM is an **artifact hash manifest**, not a dependency SBOM. The provenance document uses a custom artifact-hash schema identifier and explicitly states that it is not a dependency SBOM or SLSA attestation; no SLSA v0.2 predicate is claimed.

During fixture development, the first release-evidence script used an out-of-scope Python variable and exited `1`; it was corrected to print `len(subject)`. The final fixture log in §3 is from the corrected workflow script.

### 2.4 Follow-up independent-review dispositions

| Severity | Defect reported | Disposition |
|---|---|---|
| HIGH | Lockfile-only nightly installs omit `signxml` and test tooling | Fixed in the owned workflow by restoring `backend/requirements.txt` and `backend/requirements-dev.txt`; no dependency manifest was edited. Static assertions now require both requirement files in all three install steps and verify that `signxml`, `psycopg[binary]`, `pytest-timeout` and `ruff` are declared in the appropriate files. Reproducible lockfile-only installation remains `BLOCKED` pending schema-owner/dependency-owner approval. No remote CI pass is claimed. |
| MEDIUM | Auto-merge accepted `skipped`, `neutral` and `null` check conclusions | Fixed to require `status == "completed"` and `conclusion == "success"` exactly; legacy statuses still require `state == "success"`. Fixtures now cover skipped, neutral and null conclusions in addition to failure, cancelled, pending, missing CI, stale SHA and failed status. |
| LOW | Custom provenance predicate claimed SLSA v0.2 | Fixed by replacing `https://slsa.dev/provenance/v0.2` with the custom `urn:gula:release-engineering:artifact-provenance:v1` predicate type and changing the scope text to `custom artifact-hash provenance`. No `slsa.dev/provenance/v0.2` string remains in the workflow. |

Independent-review status: the three reported defects are dispositioned in the owned files and covered by static fixtures. External approvals and runtime verifications listed in §6 remain open; no gate was awarded.

## 3. Verification results

### 3.1 Final validation wrapper

Command:

```bash
python3 /tmp/opencode/wave03_ci/run_final_validation.py
```

Exit code: `0`. Result: `FINAL VALIDATION: 7 passed, 0 failed`.

| Sub-check | Exit | Result |
|---|---:|---|
| Extract exact `run:` blocks from owned workflows into fixtures | 0 | 5 scripts extracted under `/tmp/opencode/wave03_ci/` |
| Performance gate fixtures | 0 | `PERF FIXTURES: 10 passed, 0 failed` |
| Auto-merge and nightly placeholder fixtures | 0 | `AUTO/GUARD FIXTURES: 19 passed, 0 failed` |
| Release assertion fixtures | 0 | `RELEASE ASSERT FIXTURES: 4 passed, 0 failed` |
| Static policy assertions on owned YAML | 0 | `STATIC CHECKS: 39 passed, 0 failed` |
| `yaml.safe_load` over all 32 workflows | 0 | `YAML OK: 32 workflows` |
| `pre-commit run --hook-stage commit --files <three owned workflows>` | 0 | all applicable hooks passed; no workflow rewritten |

An initial invocation of the wrapper failed with exit `1` because the fixture files were not executable; the wrapper was corrected to invoke them through `python3`. During the follow-up review, one static-fixture run also exited `1` because the `psycopg[binary]` regex used a word boundary after `]`; the fixture regex was corrected. The final wrapper run shown above is authoritative.

Logs: `/tmp/opencode/wave03_ci/{extract,perf,auto,release,static,yaml_final,precommit_final}.log`.

A separate final pre-commit run included the new evidence file:

```bash
pre-commit run --hook-stage commit --files \
  .github/workflows/nightly.yml \
  .github/workflows/opt-in-pr-auto-merge.yml \
  .github/workflows/release.yml \
  docs/governance/CI_RELEASE_ENGINEERING_EVIDENCE_2026_11_29.md
```

The first four-file invocation exited `1` only because `trim trailing whitespace` auto-fixed trailing whitespace in the new markdown file. The corrected rerun exited `0` with all applicable hooks passed. Log: `/tmp/opencode/wave03_ci/precommit_with_evidence.log`.

### 3.2 Performance gate fixtures

Extracted from the exact `Check performance thresholds` step; authentic modern Locust headers and an `Aggregated` row were used.

| Fixture | Expected / actual exit | Observation |
|---|---:|---|
| Clean modern stats | 0 / 0 | `Total requests: 100`, no double count |
| p95 700 ms, p99 1100 ms | 1 / 1 | Both latency breaches reported |
| 5% failures | 1 / 1 | `error rate 5.00% exceeds 1.0%` |
| No `Type`/`Method` column | 1 / 1 | Schema failure and zero-request failure |
| Header only, no data rows | 1 / 1 | Empty-data and zero-request failures |
| Missing `99%` column | 1 / 1 | Column failure plus non-numeric p99 failure |
| Legacy `Method` schema | 0 / 0 | Backward compatibility retained |
| `N/A` p95/p99 with requests | 1 / 1 | Non-numeric values now fail |
| `N/A` p95/p99 with zero requests | 0 / 0 | No false positive for unused endpoint; aggregate still valid |
| Missing stats file | 1 / 1 | Missing-file and zero-request failures |

### 3.3 Auto-merge, placeholder and check-run fixtures

| Fixture group | Cases | Result |
|---|---:|---|
| Policy eligibility | 5 | Eligible only when base is `main`, head is same repository, state is open, draft is false and label is present. |
| Check-run/status verification | 10 | Success accepted; failed, cancelled, skipped, neutral, null-conclusion and pending checks, missing CI, stale SHA, and failed legacy status all rejected. |
| Nightly placeholder guards | 4 | Valid test values accepted; production `ENV`, production `RUNTIME_MODE`, and real-looking secret rejected. |

Notable exact outputs include `FAIL: PR head newsha does not match completed CI run oldsha`, `FAIL: checks are not eligible for auto-merge: check Deploy:completed:cancelled`, `check Optional:completed:skipped`, `check Optional:completed:neutral`, and `check Optional:completed:none` for the null conclusion.

### 3.4 Release assertion fixtures

| Fixture | Expected / actual exit | Observation |
|---|---:|---|
| All eight artifact families plus changelog | 0 / 0 | `Verified 9 release artifacts`; nine matching hashes in checksum, provenance and SBOM, with custom provenance schema and no SLSA v0.2 claim |
| Missing `.ipa` | 1 / 1 | `FAIL: missing required release artifact for release-artifacts/gula-ios-release/*.ipa` |
| Empty `.deb` | 1 / 1 | `FAIL: required release artifact is empty` |
| Missing `CHANGELOG.md` | 1 / 1 | `FAIL: downloaded CHANGELOG.md is missing or empty` |

### 3.5 Workflow-local Python regression tests

Tests were run with the repository's local Python 3.12 environment; no test file was modified.

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest \
  tests/test_chaos_survival.py \
  tests/kernel_hardening/test_chaos_engineering.py \
  -q
```

Result: `30 passed, 1 warning in 303.95s`, exit `0`.

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest \
  tests/test_disaster_recovery.py \
  -q
```

Result: `10 passed, 1 warning in 323.37s`, exit `0`.

The exact combined command used by the modified workflow was also run. The JUnit XML target was redirected to `/tmp/opencode/wave03_ci/chaos-results.xml` so the repository working tree stayed clean:

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest \
  tests/test_chaos_survival.py \
  tests/kernel_hardening/test_chaos_engineering.py \
  tests/test_disaster_recovery.py \
  -v --tb=long -ra \
  --junitxml=/tmp/opencode/wave03_ci/chaos-results.xml
```

Result: `40 passed, 1 warning in 330.97s`, exit `0`. Log: `/tmp/opencode/wave03_ci/chaos_dr_exact.log`.

This suite was not rerun after the follow-up dependency-install correction. No test, source or dependency manifest was changed, and the local interpreter environment is unchanged; the corrected install command is verified by the static fixture in §3.1. The result above remains valid for workflow-local test logic but is not a remote CI pass.

The recurring warning is a Starlette deprecation notice for `httpx` with `starlette.testclient`; it is unrelated to these workflow changes.

### 3.6 Read-only GitHub run observation

```bash
gh run list --commit ff194e057e1a63d803ee36fc155b1c4d99912d2b \
  --json databaseId,name,event,status,conclusion,headSha,createdAt,url \
  --limit 50
```

Exit code: `0`. Eleven `pull_request` runs at HEAD were observed, all `completed`:

- Success: Dependency Review `46247672178`, Quality Gate `46247672341`, Preview Deploy `46247672319`, CodeQL Analysis `46247672279`, CodeQL Advanced `46247672292`.
- Failure: IAM Hardening Gate `46247672256`, Changed Files Quality Gate `46247672293`, Security Hardening `46247672179`, Formatting Check `46247672231`, Constitution Compliance `46247672229`, CI Pipeline `46247672207`.

```bash
gh run view 46247672207 --json databaseId,name,event,status,conclusion,headSha,createdAt,updatedAt,url,jobs
```

Exit code: `0`. CI Pipeline was `failure`; jobs were Syntax Gate `success`, Migration Check `failure`, Backend Tests `failure`, Lint `success`, Data Preservation Gate `success`, Security Scan `success`.

These are **baseline runs at HEAD**, not executions of the uncommitted changes. No `Nightly Build`, `Release - Unified Release`, or `Opt-in PR Auto-Merge` run was present. Therefore execution status for all three modified workflows is **`NOT EXECUTED`**. No workflow was dispatched by this work.

### 3.7 Pin provenance and integrity commands

```bash
docker image inspect --format '{{json .RepoDigests}}' \
  postgres:16 redis:7-alpine postgres:16-alpine postgres:17-alpine
```

Exit code: `0`. Locally cached digests included:

- `postgres:17-alpine` → `sha256:742f40ea20b9ff2ff31db5458d127452988a2164df9e17441e191f3b72252193` (used in `nightly.yml`)
- `redis:7-alpine` → `sha256:e7723ff73d963f5cc6d9c4643ea3d989527a402a319239054e9472a7fb9219a2` (used in `nightly.yml`)
- `postgres:16-alpine` → `sha256:57c72fd2a128e416c7fcc499958864df5301e940bca0a56f58fddf30ffc07777` (not used; out of scope)
- `postgres:16` → `sha256:ce81150802644ddfac1db4da9e63be6f2a3818aa6ee98a7a28838aeea65dc37a` (not used; out of scope)

Action provenance check:

```bash
python3 - <<'PY'
from pathlib import Path
import re, subprocess
owned=['nightly.yml','opt-in-pr-auto-merge.yml','release.yml']
pat=re.compile(r'^\s*(?:-\s*)?uses:\s*([^\s@]+)@([0-9a-f]{40})(?:\s|$)',re.M)
def refs(text): return set(pat.findall(text))
cur=set(); old=set()
for n in owned:
    cur |= refs(Path('.github/workflows',n).read_text())
    old |= refs(subprocess.check_output(['git','show',f'HEAD:.github/workflows/{n}'],text=True))
print('current SHA-pinned refs',len(cur),'HEAD SHA-pinned refs',len(old),'new refs',sorted(cur-old))
PY
```

Exit code: `0`; output: `current SHA-pinned refs 11 HEAD SHA-pinned refs 11 new refs []`, i.e. `NEW_ACTION_SHA_COUNT=0`.

Lockfile check:

```bash
grep -c '==' backend/requirements-lock.txt
grep -n '^locust' backend/requirements-lock.txt backend/uv.lock backend/requirements-dev.txt backend/requirements.txt
```

The lockfile contains 70 `==` pins; no `locust` pin exists in any checked dependency file, so `pip install locust` remains unresolved rather than being assigned a guessed version.

### 3.8 Tooling limitation

`actionlint` was checked exactly once on `PATH` and in the local caches (`/home/samertts/.cache`, `/usr/local/bin`, `/usr/bin`, `/opt`, `/tmp/opencode`) and was **not found**. No network install was attempted. `actionlint` result: **`UNAVAILABLE`**. YAML and pre-commit validation were used instead.

### 3.9 Ownership integrity

```bash
git diff --check -- .github/workflows/nightly.yml \
  .github/workflows/opt-in-pr-auto-merge.yml \
  .github/workflows/release.yml
```

Exit code: `0`.

```bash
git diff --cached --name-only
```

Output: empty. The index is clean; nothing was staged or committed.

Protected-file MD5s were identical before and after the work:

| File | MD5 |
|---|---|
| `.github/workflows/constitution-compliance.yml` | `c6905f6c0e2d6b9d70f10c0b31cfdb64` |
| `.github/workflows/formatting.yml` | `f0b323970d9d3acf2f42f6204e0af76e` |
| `.github/workflows/foundation-gate.yml` | `e143ed0d8cfa8e398259ab093f27492a` |
| `.github/workflows/frontend-pwa.yml` | `291d3112ba60821053789d654f501e7e` |
| `.github/workflows/quality-gate.yml` | `5acaa76cb9288023f1e99a55aed043fd` |
| `.github/workflows/security-hardening.yml` | `4108c4b02d54bc750e7d319439ca5b12` |
| `.github/dependabot.yml` | `654b8e6d9c3d7b98e8f26c88a44a8b1d` |
| `Dockerfile` | `9cde1153bc4b1ce25d60d8b32e8edee2` |
| `backend/Dockerfile` | `36a2b881fcb8a79e9a84f31efb8c9476` |
| `docs/governance/GULA_MASTER_EXECUTION_LEDGER.md` | `ed3b093daa6c3e6de4a04352f6ff1cec` |
| `docs/governance/CI_WORKFLOW_DEFECT_INVENTORY_2026_11_29.md` | `ae481a11477244f4f249b9c64a3c6b55` |

## 4. Warnings

1. `pre-commit` emitted `[WARNING] hook id forbid-edit-existing-migrations uses deprecated stage names (commit)`. The final hooks exited `0`. The first four-file run auto-fixed trailing whitespace in the new evidence file; the rerun was clean and no workflow file was rewritten.
2. The pytest warning described in §3.5 is a dependency deprecation notice, not a test failure.
3. Service image digests come from the local Docker cache only. A registry-side digest verification and expiry/retag review are still required before treating them as supply-chain assurance.
4. `environment:` declarations can create environments with no reviewers in some GitHub configurations; the workflow file cannot prove that `release-tag`, `release-publication` and `store-release` have required reviewers, secrets scoping, or branch restrictions.
5. The placeholder guards validate workflow-supplied values; they do not exercise production `SECRET_KEY`, `ENCRYPTION_KEY` or `NID_HMAC_KEY` failure modes.
6. The release SBOM is an artifact hash manifest and its provenance document uses a custom schema (`urn:gula:release-engineering:artifact-provenance:v1`). It is not a signed attestation, SLSA v0.2 conformance claim, or a full dependency SBOM.
7. Baseline PR runs at HEAD contain six failures, including CI Pipeline. This work did not repair those out-of-scope failures.
8. The 40-passed chaos/DR suite was not rerun after the dependency-install correction: no test, source or dependency manifest changed, the local interpreter environment is unchanged, and the changed install command is covered by static fixtures. This is local evidence only; no remote CI pass is claimed.

## 5. Blocked / residual defects outside this ownership

Every item below is **`BLOCKED`** for this wave because the file is protected/dirty, out of scope, or requires an authority decision. No guessed SHA or version was introduced to work around them.

| Item | Exact location | Reason |
|---|---|---|
| Mutable `ubuntu-latest` runners remain | `nightly.yml:56,137,210,391,431`; `opt-in-pr-auto-merge.yml:34,214`; `release.yml:34,69,189,217,394,444` | No verified immutable runner SHA available locally; changing to a guessed digest is forbidden. |
| Unpinned `locust` install remains | `nightly.yml:251` | No `locust` pin exists in `backend/requirements-lock.txt`, `backend/uv.lock`, `backend/requirements-dev.txt` or `backend/requirements.txt`; manifests are protected. |
| Mutable local build image tag remains | `nightly.yml:399,404,413` (`gula-backend:nightly`) | Digest depends on the build step output; pinning requires a larger workflow redesign and independent approval. |
| Mutable action refs in other workflows | `frontend-bundle-budget.yml:27,30`; `jekyll-gh-pages.yml:30,32,34,39,51`; `static.yml:33,35,37,43` | Out-of-scope workflow files; no verified replacement SHAs introduced. |
| Docker pinning gate accepts `:*` tags | `quality-gate.yml:60-76` | Protected dirty workflow. |
| Commercial `safety` remains | `ci.yml:317-322`; `security-hardening.yml:55-63,88-97`; `constitution-compliance.yml:32` | Replacing it requires A04 security approval and a free-alternative/cost record. |
| Reproducible lockfile-only installation | Dirty/unowned `backend/requirements-lock.txt`; nightly install steps formerly used it exclusively | Lockfile omits `signxml`, `pytest-timeout`, `ruff` and `psycopg[binary]`; workflow restored to `requirements.txt` + `requirements-dev.txt`. `BLOCKED` pending schema-owner/dependency-owner approval; no manifest was edited. |
| Two lockfiles disagree and are dirty | `backend/requirements-lock.txt` vs `backend/uv.lock`, examples cited in `CI_WORKFLOW_DEFECT_INVENTORY_2026_11_29.md:24` | Dependency manifests are protected; no regeneration was performed. |
| Dockerfile and manifest build-context defects | `Dockerfile`, `backend/Dockerfile`, deployment manifests | Protected dirty files. |
| Production mutation paths lack verified approval gates | `blue-green-deploy.yml:24-26,95-102,204-218`; `deploy.yml:4-10,24-46`; `rollback.yml:3-13,21-48`; `auto-rollback.yml:1-13,26-30`; `canary-deploy.yml:4-16,49-68` | Out-of-scope deployment workflows; cannot be hardened from the three owned files. |
| Canary ignores declared percentage and swallows failures | `canary-deploy.yml:4-16,49-68,82-145` | Out-of-scope workflow. |
| Flutter cache keys omit `pubspec.lock` | `mobile-flutter-desktop.yml:71-77,116-124,174-182,239-247,349-355` | Out-of-scope reusable workflow. |
| Dry-run still invokes reusable builders that upload internal artifacts | `release.yml:148-184`; `mobile-android.yml:98,139,193,237,298,306`; `mobile-ios.yml:113,184,193,229,318,326`; `mobile-flutter-desktop.yml:139,148,198,206,307,315,323,422` | Those reusable workflows expose no `dry_run` input and are out of scope. Ledger §11.13 requires dry runs to still build; skipping all builds would regress that decision. No external release or store publication occurs during dry run after this change. Independent policy confirmation is required if zero internal artifact writes is the intended contract. |
| Environment protection rules not provable from YAML | `release.yml:70,218,395` | Repository/GitHub settings review required. |
| `actionlint` validation | N/A | Binary unavailable; no safe offline install found. |

## 6. Independent review required before any gate decision

1. Verify the two service image digests against the registry and confirm the tag/digest mapping policy.
2. Confirm that `release-tag`, `release-publication` and `store-release` environments exist with required reviewers, secret scoping and branch restrictions; workflow YAML alone cannot prove this.
3. Confirm that the strict success-only auto-merge policy is desired: completed check runs must have `conclusion == "success"` and legacy statuses `state == "success"`; `skipped`, `neutral`, `null`, failed, cancelled, timed-out and pending results fail closed.
4. Confirm the intended dry-run contract for internal artifact uploads, given ledger §11.13 and the out-of-scope reusable builders.
5. Decide the authoritative pinned source for `locust`, then update the protected dependency manifests under their own ownership.
6. Independently review the artifact assertion matrix against the actual outputs of the three mobile build workflows, especially if any artifact name or extension changes.
7. Run the three modified workflows in a disposable environment with `actionlint` available and with dry-run/release permissions exercised under branch protection; this work did not execute them.
8. Re-run the baseline CI failures listed in §3.6 under their own owners; they remain outside this wave.

## 7. Final status

- Changed files: the three owned workflows plus this evidence file.
- Validation: final wrapper exit `0` (10 performance fixtures, 19 auto/placeholder fixtures, 4 release fixtures, 39 static checks, 32-workflow YAML parse, pre-commit on three workflows); four-file pre-commit rerun exit `0`; 40-test chaos/DR suite remains valid and was not rerun; protected MD5s unchanged; index clean.
- Follow-up review: three reported defects dispositioned in owned files; lockfile-only installation remains `BLOCKED`; no remote CI pass claimed.
- Workflow execution: **`NOT EXECUTED`** for all three modified workflows.
- `actionlint`: **`UNAVAILABLE`**.
- Gate: **not awarded; posture remains `HOLD` / `NOT CERTIFIED` for release readiness**.
