# Dependency Remediation — Ownership and Approval Requests — 2026-11-29 (Wave 03)

**Mission:** `GULA-MASTER-EXECUTION-2026-001`
**HEAD examined:** `ff194e057e1a63d803ee36fc155b1c4d99912d2b`
**Subagent write ownership (strict):** only `docs/governance/DEPENDENCY_SECURITY_INVENTORY_2026_11_29.md`, `docs/governance/DEPENDENCY_REMEDIATION_MATRIX_2026_11_29.md`, this file, and evidence under `/tmp/opencode/wave03_deps/`.
**Change applied to dependency files:** none. No package installed, no lockfile regenerated, no file staged, committed, pushed, reset or cleaned. No alert dismissed or assigned. No gate awarded.

## 1. What is being requested

Explicit written approval to (a) take write ownership of the dependency files listed in §2, (b) reconcile them with the pre-existing uncommitted work they already contain, and (c) run the native package-manager upgrades in §3 against the authoritative advisory first-patched versions. Until that approval is granted, **all 381 open Dependabot alerts are triaged but unremediated**.

The approval must name the file paths because the working tree contains substantial pre-existing user work in them; a blanket "fix dependencies" instruction would overwrite that work.

## 2. Files requiring ownership transfer before any edit

| # | File | Git state at `2026-11-29T09:51:14Z` | Diff (added/deleted) | SHA-256 at evidence capture | Open alerts on this manifest | Highest severity |
|---:|---|---|---|---|---:|---|
| 1 | `backend/pyproject.toml` | `M` (pre-existing) | 11 / 2 | `fb314fd83f414b25bf13ff523bdd640dc41beb36001cec306aa799a6ea6df3fb` | source constraints for backend | critical (via locks) |
| 2 | `backend/requirements.txt` | `M` (pre-existing) | 16 / 2 | `3bc4fcb1270f49f68dfbadc159efa1f455882e47f47801b1a01efa0614e8ebdf` | source constraints for backend | critical (via locks) |
| 3 | `backend/requirements-lock.txt` | `M` (pre-existing) | 7 / 7 | `6aab0584bdcbfdcad8c03ca438c43fd9e3164187887b5bea5d6f550f3b0a90ce` | 56 (6 critical, 33 high) | critical |
| 4 | `backend/uv.lock` | `M` (pre-existing) | 102 / 87 | `b4539da92cd5370da9726898cf06cc2ee59f8181fd38c43e86de426ce775c00e` | 56 (6 critical, 33 high) | critical |
| 5 | `frontend-v3/package.json` | `M` (pre-existing) | 1 / 1 | `d6ffd04ee0b5784c11220000eda13eebe02a6695315e8f8641eef765805125ed` | source constraints for frontend-v3 | high |
| 6 | `frontend-v3/package-lock.json` | `M` (pre-existing) | 9 / 521 | `75f8d008e50163e234a0137d328f96060186f98a06f4bcaf0568140ffc9dc475` | 28 (0 critical, 14 high) | high |
| 7 | `pyproject.toml` | `M` (pre-existing) | 1 / 0 | `fc3cab19424bb028dc45cf9f481696ecc12188dc55285cffe723bd21e57051c2` | root source constraints | n/a |
| 8 | `shared/pyproject.toml` | `M` (pre-existing) | 2 / 2 | `809f01f2329dc419a1c9899caa8e19a114df75bc2208515450bb843e37e0304f` | shared source constraints | n/a |

Additional pre-existing dependency-related work that must not be overwritten: `.github/dependabot.yml` (`M`, 35 added lines) and `.github/workflows/nightly.yml` (`M`, 105 added / 23 deleted lines). Both contain only alerts that GitHub already reports as `fixed`; neither was touched by this wave. `nightly.yml` was observed to become dirty during the wave at `2026-11-29T09:51:14Z` and is recorded in `manifest_status.tsv` as a concurrent-work change, not a wave change.

Clean but **unassigned** dependency targets (no edit permitted without explicit path-level approval):

| File | Open alerts | Critical / High | Status |
|---|---:|---:|---|
| `mobile-expo/package-lock.json` | 64 | 1 / 37 | `CLEAN_BUT_UNASSIGNED_BLOCKED` |
| `apps/gula-web-suite/pnpm-lock.yaml` | 39 | 3 / 14 | `CLEAN_BUT_UNASSIGNED_BLOCKED` |
| `apps/gula-platform-ui-refresh/pnpm-lock.yaml` | 37 | 1 / 14 | `CLEAN_BUT_UNASSIGNED_BLOCKED` |
| `pnpm-lock.yaml` | 35 | 1 / 15 | `CLEAN_BUT_UNASSIGNED_BLOCKED` |
| `package-lock.json` | 34 | 1 / 15 | `CLEAN_BUT_UNASSIGNED_BLOCKED` |
| `contracts/sdk/typescript/package-lock.json` | 15 | 0 / 10 | `CLEAN_BUT_UNASSIGNED_BLOCKED` |
| `platform/ui/package-lock.json` | 7 | 0 / 2 | `CLEAN_BUT_UNASSIGNED_BLOCKED` |
| `platform/apps/pharmacy/package-lock.json` | 6 | 0 / 2 | `CLEAN_BUT_UNASSIGNED_BLOCKED` |
| `mobile/android/settings.gradle.kts` | 3 | 1 / 2 | `CLEAN_BUT_UNASSIGNED_BLOCKED` |
| `apps/gula-web-suite/package.json` | 1 | 0 / 0 | `CLEAN_BUT_UNASSIGNED_BLOCKED` |

Missing target: `frontend-v2/package-lock.json` has historical alerts in the export but the path does not exist in this checkout. No local remediation or verification is possible; the owner must confirm whether the path was removed or renamed before any GitHub alert for it can be reconciled.

## 3. Proposed remediation per approved file group (NOT EXECUTED)

All targets below are the advisory `security_vulnerability.first_patched_version.identifier` values from the authenticated export. Where no first-patched version exists, the matrix records `UNKNOWN_*` and no upgrade may be invented.

| Group | Files | Advisory targets | Proposed native command (illustrative, not run) | Tests required before acceptance |
|---|---|---|---|---|
| Python backend locks | `backend/requirements-lock.txt`, `backend/uv.lock`, `backend/pyproject.toml`, `backend/requirements.txt` | Pillow `12.3.0` → `13.0.0` (#659, #668, #713, #730, #735, #744, #748, #765, #770, #779); certifi `2026.6.17`/`2026.7.22` → `2026.10.18` (#835, #839); joserfc `1.7.4` → `1.7.5`/`1.7.6` (#837, #838, #841, #842); plus 50 further medium/low alerts | `cd backend && uv lock --upgrade-package pillow --upgrade-package certifi --upgrade-package joserfc ...` and regenerate `requirements-lock.txt` with the project's resolver; **do not hand-edit pins** | `uv lock --check`, `pip-audit`, backend unit tests, container build |
| Root pnpm/npm workspaces | `pnpm-lock.yaml`, `package-lock.json` | proxy-addr `2.0.7` → `2.0.8` (#608, #610); axios `1.18.1`/`1.19.0` → `1.20.0`; brace-expansion, qs, vite and others | `pnpm install --lockfile-only` and `npm install --package-lock-only` after applying the advisory floors; native tools only | `pnpm audit`/`npm audit`, workspace build, lockfile integrity check |
| Web apps | `apps/gula-web-suite/pnpm-lock.yaml`, `apps/gula-platform-ui-refresh/pnpm-lock.yaml`, `apps/gula-web-suite/package.json`, `platform/ui/package-lock.json`, `platform/apps/pharmacy/package-lock.json` | proxy-addr → `2.0.8` (#609, #611); TinyPool `1.1.1` → `2.1.1`/`2.1.2` (#697, #698, major/compat review); DOMPurify → `3.4.16`/`3.4.17` | `pnpm install --lockfile-only` in each app; TinyPool requires explicit compatibility approval because it is a major jump | per-app build and tests, plus dev-server test for TinyPool |
| Mobile Expo | `mobile-expo/package-lock.json` | shell-quote `1.10.0` → `1.11.0` (#606); node-forge, @xmldom/xmldom, follow-redirects, brace-expansion | `cd mobile-expo && npm install --package-lock-only` after applying floors | Expo build, dependency audit |
| frontend-v3 | `frontend-v3/package.json`, `frontend-v3/package-lock.json` | axios `1.18.1` → `1.20.0` (#789 and peers); 14 high alerts; 7 `auto_dismissed` alerts (#489, #565, #567, #787, #805, #820, #865) are **not** upgrades | `cd frontend-v3 && npm install --package-lock-only`; preserve the existing 9/521-line local diff | `npm audit`, unit/E2E tests, PWA build |
| Android Gradle | `mobile/android/settings.gradle.kts` | `org.bouncycastle:bcprov-jdk18on 1.84` → `1.85` (#526, #527, `scope=null`); Guava `33.4.0-jre` → `33.7.2` (#848, `scope=null`) | Gradle dependency constraint update; **confirm scope first** | Android assemble + dependency submission workflow |
| TypeScript SDK | `contracts/sdk/typescript/package-lock.json` | axios `1.18.1` → `1.20.0` and 9 other high alerts | `npm install --package-lock-only` in the SDK directory | SDK build and type tests |

`Pillow`/`pillow` and `certifi` local files already resolve to the first-patched versions, but GitHub's dependency snapshot still records the vulnerable versions. Approval must include **committing and pushing** the reconciled files so GitHub re-analyses them; this wave cannot create that commit.

## 4. Additional approval blockers

1. **GitHub reachability disabled.** `reachability.verdict == "disabled"` for all 381 open alerts. Every production-reachability label in the matrix is an inference from `scope=runtime` and manifest path, explicitly `UNVERIFIED`. Approval for an exception or the final go/no-go must not treat those labels as proven exploitability.
2. **7 auto-dismissed alerts** (#489, #565, #567, #787, #805, #820, #865) have `dismissed_reason: null`, no comment and no withdrawn advisory. They are closed in GitHub state only. Owner must decide whether to re-open them into the remediation scope or accept them with a documented risk decision.
3. **Stale scanners.** `trivy` and `grype` are installed (`0.72.0`, `0.116.0`) but their databases are absent: fresh scans exited `1` with `The first run cannot skip downloading DB` and `failed to load vulnerability db: database does not exist`. Fresh `syft` SBOM generation succeeded (`1.49.0`, exit `0`, 3,341 components) from the dirty tree into `/tmp/opencode/wave03_deps/syft_fresh.cdx.json`. Repository scan artifacts remain 128–134 days stale. Approval for database download/network use is needed before a fresh vulnerability scan can be claimed.
4. **Historic zero-open claims are superseded.** Multiple local documents assert 0 or small numbers of open alerts; the current REST export returns 381 open. No gate or "certified" status may be awarded on those documents.
5. **Governance gates unchanged:** `HOLD=TRUE`, `production_ready_items=0`, D-020 `PENDING_APPROVAL`, D-021 `PENDING_APPROVAL`. This request does not modify the ledger or award a gate.

## 5. Approval decision form (to be completed by owner)

| Decision item | Required answer |
|---|---|
| Grant write ownership for files 1–8 in §2? | `APPROVE` / `DENY` / list of individual paths |
| Confirm that pre-existing diffs in files 1–8 must be preserved and reconciled? | `CONFIRM` / `RECONCILE PLAN REQUIRED` |
| Grant write ownership for the 10 clean unassigned paths in §2? | `APPROVE` / `DENY` / list of individual paths |
| Confirm commit+push authority so GitHub re-analyses the updated dependency graph? | `APPROVE` / `DENY` |
| Accept 7 auto-dismissed alerts as-is or re-open into scope? | `ACCEPT WITH RISK RECORD` / `RE-OPEN` |
| Authorize native package-manager lockfile regeneration and database download? | `APPROVE` / `DENY` |
| Resolve missing `frontend-v2/package-lock.json` path? | `REMOVED` / `RENAMED TO <path>` / `RECREATE` |
| Confirm scope for Android `scope=null` alerts #526/#527/#848? | `PRODUCTION` / `BUILD_ONLY` / `UNKNOWN` |
| Authorize major upgrade TinyPool `1.1.1` → `2.1.1`/`2.1.2`? | `APPROVE` / `DENY` / `DEFER` |

## 6. Evidence and verification

- Authoritative export: `/tmp/opencode/wave03_deps/alerts_all.json` (862 alerts) and `dependabot_alerts_raw.json`.
- Complete open matrix: `/tmp/opencode/wave03_deps/OPEN_ALERTS_MATRIX.tsv` (381 rows) and `docs/governance/DEPENDENCY_REMEDIATION_MATRIX_2026_11_29.md` §3.
- Closed reconciliation: `/tmp/opencode/wave03_deps/CLOSED_ALERTS_RECONCILIATION.tsv` (481 rows).
- Advisory cross-check: `/tmp/opencode/wave03_deps/advisory_state_checks.jsonl` (34 advisory checks / 34 unique GHSAs, all exit `0`, all `withdrawn_at: null`).
- Manifest state: `/tmp/opencode/wave03_deps/manifest_status.tsv`, `manifest_counts.tsv`, `dirty_manifest_candidates.tsv`.
- Hashes: `/tmp/opencode/wave03_deps/SHA256SUMS_repo.txt`, `SHA256SUMS_evidence.txt`, `provenance_repo.tsv`.
- Verification: `cd /home/samertts/workspace/projects/gula-integration && sha256sum -c /tmp/opencode/wave03_deps/SHA256SUMS_repo.txt`.
- No repo file outside the three owned governance docs was modified by this wave; no file was staged or committed.
