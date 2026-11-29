# CI Workflow Defect Inventory — 2026-11-29

**Mission:** `GULA-MASTER-EXECUTION-2026-001`
**Method:** read-only source inspection of 32 workflow files; no CI run, workflow edit, network call, or secret use.
**Release posture:** `HOLD`; no gate closure or production-readiness claim.

## 1. Positive baseline

- All 32 workflow files contain a top-level `permissions:` block.
- No `write-all` permission was found.
- `ci.yml:13-14` grants only `contents: read`.

## 2. Confirmed defects

| Category | Defect | Evidence |
|---|---|---|
| Permissions | Nightly grants `issues: write` to all jobs although only the report-issue step uses it | `.github/workflows/nightly.yml:14-16`, `:365-386` |
| Permissions | Auto-merge arms on any completed `CI Pipeline`, without `conclusion == success` | `.github/workflows/opt-in-pr-auto-merge.yml:18-20`, `:26-28`, `:112-125` |
| Permissions | Release pushes commit/tag from `workflow_dispatch` with `contents: write` and no environment approval | `.github/workflows/release.yml:4-19`, `:70-77`, `:136-143`, `:213-214` |
| Pinning | 11 GitHub Actions still use mutable tag refs | `frontend-bundle-budget.yml:27,30`; `jekyll-gh-pages.yml:30,32,34,39,51`; `static.yml:33,35,37,43` |
| Pinning | Docker pinning gate accepts mutable `:*` tags | `quality-gate.yml:60-76` |
| Pinning | CI installs unpinned tools | `ci.yml:84,146,189,247,318,325`; `nightly.yml:210`; `sdk-publish.yml:223-224,228,233` |
| Pinning | Exact lockfiles exist but are not used for installs | `backend/requirements-lock.txt`, `backend/uv.lock`; installs at `ci.yml:145-146,245-247`, `nightly.yml:94-95,154-155,208-210`, Dockerfiles |
| Pinning | Two Python lockfiles disagree on 16 common packages | `requirements-lock.txt:1` vs `uv.lock:6-7`; `:19` vs `uv.lock:481-482`; `:8` vs `uv.lock:130-131` |
| Cost/Free First | Commercial `safety` remains in CI while free in-repo `pip-audit` pattern exists | `ci.yml:317-322`; `security-hardening.yml:55-63,88-97`; `docs/constitution/COST_GOVERNANCE.md:24-40,58-67` |
| Runner | 69 jobs use mutable `ubuntu-latest`; service containers use mutable tags | `nightly.yml:57,126,181,292,330`; `ci.yml:20-21,126,217,229` |
| Gate semantics | Chaos gate is non-blocking and pipes into `tee` without `pipefail` | `nightly.yml:124-128`, `:167-169` |
| Artifacts | Locust step points to a non-existent file | `nightly.yml:229-238`; real file `tests/load/locustfile.py` |
| Artifacts | Performance threshold breaches only print warnings; missing stats do not fail — fixed in mission commit; see section 6 | `nightly.yml:250-288`, especially `:268-271`, `:284-287` |
| Security gates | Trivy is non-blocking while Grype is blocking | `nightly.yml:302-316`, especially `:308` |
| Release integrity | Release artifacts may be missing without failing | `mobile-flutter-desktop.yml:311,319,327`; `mobile-android.yml:305-310`; `release.yml:238-245` |
| Release integrity | `dry_run` does not guard GitHub release creation — fixed in mission commit; see section 6 | `release.yml:10-14`, `:209-245` |
| Cache | Flutter cache hashes `pubspec.yaml`, not `pubspec.lock` | `mobile-flutter-desktop.yml:71-77,116-124,174-182,239-247,349-355` |
| Environment | Nightly hardcodes weak keys and uses `ENV=test`/`development`, so production secret checks are not exercised | `nightly.yml:98-108,158-166,213-221`; `backend/app/config.py:21,162-165,264-266` |
| Environment | Shell `$(date ...)` appears in JavaScript/JSON literals and is never evaluated | `nightly.yml:369-375,390-398,404-411` |
| Reproducibility | Nightly Docker build uses `./backend` context, but `backend/Dockerfile` expects repo root | `nightly.yml:298-300`; `backend/Dockerfile:3,11,33-38` |
| Deployment | Blue-green trigger expects a workflow name that does not exist | `ci.yml:1`; `blue-green-deploy.yml:5-8` |
| Deployment | Production mutation paths lack environment approval gates | `blue-green-deploy.yml:24-26,95-102,204-218`; `deploy.yml:4-10,24-46`; `rollback.yml:3-13,21-48`; `auto-rollback.yml:1-13,26-30`; `canary-deploy.yml:4-16,49-68` |
| Deployment | Canary ignores declared `canary_percent` and swallows kubectl failures | `canary-deploy.yml:4-16,49-68,82-145` |

## 3. Stale or unverified claims — do not repair from these alone

| Claim | Current-tree finding |
|---|---|
| Latest nightly ended with `startup_failure` (`.audit/phase2-findings.md:19`) | No `startup_failure` token exists in current workflow/script/report artifacts; network run history not checked. `UNVERIFIED`. |
| OpenSSF failed due to a `gula-platform` gitlink missing `.gitmodules` (same file) | No gitlink, no `.gitmodules`, no `gula-platform/` directory; scorecard checkout uses pinned SHA with `persist-credentials: false`. `FALSE/STALE`. |
| Mobile workflows lack `workflow_call` (`ANDROID_CI_REPAIR_REPORT.md:114`) | Present in all three mobile workflows at line 4. `FALSE`. |
| Python 3.14 drift (`DEVOPS_AUDIT.md:62-73`) | Current workflows and Dockerfiles use 3.12. `STALE`. |
| 14 workflow files (`PROGRAM-07M-REPORT.md:31`) | Current tree has 32. `STALE`. |
| `ci.yml` grants `packages: write` and `security-events: write` (`PROGRAM-07M-REPORT.md:71`) | Current `ci.yml:13-14` grants only `contents: read`. `STALE`. |

## 4. Authority and protected-path blockers

- `.github/workflows/**` is recorded as `SHARED-READ` in `docs/parallel-program/FILE_OWNERSHIP_MATRIX.md:35-46,48-67`.
- A file is remediation-eligible only if clean and approved; CI semantics require independent approval (`FILE_OWNERSHIP_MATRIX.md:69-79`).
- Currently dirty protected workflow files: `constitution-compliance.yml`, `formatting.yml`, `foundation-gate.yml`, `quality-gate.yml`, `security-hardening.yml`, `frontend-pwa.yml`.
- Dockerfiles and backend manifests in the correction set are dirty/protected.
- Replacing `safety` requires A04 security approval (`DEVOPS_AUDIT.md:290-296`).
- Commercial dependencies require ADR, cost analysis, free-alternative comparison and approval (`docs/constitution/COST_GOVERNANCE.md:24-40,58-67`).

No workflow, Dockerfile, dependency manifest, or gate script was modified by this investigation. All corrections are `BLOCKED_PENDING_APPROVAL`.

## 5. Offline verification commands

```bash
python3 - <<'PY'
from pathlib import Path
import yaml
root = Path('/home/samertts/workspace/projects/gula-integration/.github/workflows')
for p in sorted(root.glob('*.yml')):
    yaml.safe_load(p.read_text())
print(f'YAML OK: {len(list(root.glob("*.yml")))} workflows')
PY
```

```bash
test -f tests/load/locustfile.py && echo 'OK: tests/load/locustfile.py exists'
test ! -e tests/performance/locustfile.py && echo 'CONFIRMED: tests/performance/locustfile.py missing'
```

No CI execution, network fetch, secret access, or deployment was performed.

## 6. Mission corrections after independent review

- `nightly.yml` latency gate: fixed legacy `Method` lookup to accept modern Locust `Type` rows and the `Aggregated` row, and to avoid double-counting counts. Authentic-header fixtures produced exit 0 clean, exit 1 on latency breach, 5% errors, missing file, wrong schema, empty rows and missing `99%` column.
- `release.yml`: moved the dry-run guard from the `bump-version` job to its `Commit and tag version bump` step so dry runs still build artifacts; release creation, store deployment and upstream push remain guarded. `notify` now labels dry runs `dry run completed` instead of `failed`.
- Validation: all 32 workflows parse with `yaml.safe_load` (exit 0); `pre-commit run --hook-stage commit --files .github/workflows/nightly.yml .github/workflows/release.yml` exit 0. `actionlint` was unavailable and no GitHub Actions run was executed.
- Open residuals unchanged: unpinned install tools, lockfile disagreement, mutable `ubuntu-latest`/service tags, unpinned Pages actions, `safety` replacement, production-secret checks, deployment approval gates, release artifact existence assertions and Flutter cache hashing.
