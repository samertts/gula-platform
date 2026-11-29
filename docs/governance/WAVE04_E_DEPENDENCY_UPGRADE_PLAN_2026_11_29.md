# Wave 04 Workstream E — Dependency Upgrade Plan — 2026-11-29

**Mission:** `GULA-MASTER-EXECUTION-2026-001`
**Workstream:** Wave 04 / Workstream E (dependency upgrade planning and artifact integrity evidence)
**Posture:** `HOLD=TRUE`; `PROPOSED / NOT APPLIED`
**Authoritative export HEAD:** `ff194e057e1a63d803ee36fc155b1c4d99912d2b` (Wave 03)
**Live HEAD at evidence capture:** `7f87ba2bd419ee63f26aa01502ea6c9525bc026b`

No closure is claimed. This plan is not SLSA, not certified, awards no gate,
and makes no `production_ready` claim. No dependency file was edited, no
package-manager command was executed, no alert was dismissed or assigned, and
no artifact was staged or committed.

## 1. Root cause and rationale

The Wave 03 authenticated GitHub REST export contains 862 alerts, of which 381
remain open. All 381 open alerts have `reachability.verdict = "disabled"`;
therefore every runtime or production relevance label is
`DISABLED_INFERRED_UNVERIFIED`, not observed exploitability. The repository
also contains substantial pre-existing uncommitted work in dependency files,
and several otherwise clean lockfiles have no assigned write owner. Upgrading
any path would either overwrite user work or exceed the granted authority.
Workstream E therefore implements an inert planning generator and records the
exact approval boundary instead of applying upgrades.

## 2. Authoritative inputs and counts

The original `/tmp/opencode/wave03_deps/` evidence root was destroyed by an
OpenCode host server restart. The authoritative alert export was regenerated
read-only from `gh api /repos/samertts/gula-platform/dependabot/alerts --paginate`
(exit `0`, 6,827,979 bytes) and flattened with `jq -s 'add'`; its SHA-256 is
byte-identical to the Wave 03 export documented in the protected evidence
manifest. The matrix was rebuilt from the committed Wave 03 remediation matrix
and the same export because the original TSV bytes were lost. It is a
reconstructed input, not the original file, and this residual is retained.

| Input | SHA-256 / count |
|---|---|
| `/tmp/opencode/wave03_deps/alerts_all.json` | `8a811e33ee75d906f4fd754a97910a48951d65905f6d738e39ee857659d69c6e`; 862 alert objects |
| `/tmp/opencode/wave03_deps/OPEN_ALERTS_MATRIX.tsv` | `2766941d3847316313521360177afe2f9bfb670ae27014f53459a4c12b050edd`; 381 reconstructed open rows |
| Open alerts | **381** |
| Open critical | **20** |
| Open high | **191** |
| Open medium | **142** |
| Open low | **28** |
| High-priority planning subset emitted | **25** |
| Reachability verdict for all open alerts | `disabled` → `DISABLED_INFERRED_UNVERIFIED` |

## 3. Exact open critical rows (20)

Every row below is `NOT_APPLIED_PENDING_PATH_LEVEL_APPROVAL`. First-patched
values are copied from the advisory export; none is invented.

| Alert | Package | Installed | First patched | Relationship | Scope | Manifest | File state | Breaking | GHSA |
|---:|---|---|---|---|---|---|---|---|---|
| 526 | org.bouncycastle:bcprov-jdk18on | = 1.84 | 1.85 | transitive | null | mobile/android/settings.gradle.kts | CLEAN_BUT_UNASSIGNED_BLOCKED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | GHSA-9pwp-9qqc-pr26 |
| 606 | shell-quote | 1.10.0 | 1.11.0 | transitive | runtime | mobile-expo/package-lock.json | CLEAN_BUT_UNASSIGNED_BLOCKED | MINOR_COMPAT_REVIEW_REQUIRED | GHSA-pqg4-j6r4-53mv |
| 608 | proxy-addr | 2.0.7 | 2.0.8 | transitive | runtime | package-lock.json | CLEAN_BUT_UNASSIGNED_BLOCKED | PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED | GHSA-jqcg-44mw-7w3h |
| 609 | proxy-addr | 2.0.7 | 2.0.8 | transitive | runtime | apps/gula-web-suite/pnpm-lock.yaml | CLEAN_BUT_UNASSIGNED_BLOCKED | PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED | GHSA-jqcg-44mw-7w3h |
| 610 | proxy-addr | 2.0.7 | 2.0.8 | transitive | runtime | pnpm-lock.yaml | CLEAN_BUT_UNASSIGNED_BLOCKED | PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED | GHSA-jqcg-44mw-7w3h |
| 611 | proxy-addr | 2.0.7 | 2.0.8 | transitive | runtime | apps/gula-platform-ui-refresh/pnpm-lock.yaml | CLEAN_BUT_UNASSIGNED_BLOCKED | PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED | GHSA-jqcg-44mw-7w3h |
| 659 | Pillow | = 12.3.0 | 13.0.0 | direct | runtime | backend/requirements-lock.txt | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | GHSA-8g5g-8vmr-9782 |
| 668 | Pillow | = 12.3.0 | 13.0.0 | direct | runtime | backend/uv.lock | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | GHSA-8g5g-8vmr-9782 |
| 697 | tinypool | 1.1.1 | 2.1.2 | transitive | development | apps/gula-web-suite/pnpm-lock.yaml | CLEAN_BUT_UNASSIGNED_BLOCKED | MAJOR_BREAKING_REVIEW_REQUIRED | GHSA-85c8-ppgw-ccpr |
| 698 | tinypool | 1.1.1 | 2.1.1 | transitive | development | apps/gula-web-suite/pnpm-lock.yaml | CLEAN_BUT_UNASSIGNED_BLOCKED | MAJOR_BREAKING_REVIEW_REQUIRED | GHSA-5gmw-xhrv-c9v3 |
| 713 | Pillow | = 12.3.0 | 13.0.0 | direct | runtime | backend/requirements-lock.txt | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | GHSA-w889-685w-c8fh |
| 730 | Pillow | = 12.3.0 | 13.0.0 | direct | runtime | backend/requirements-lock.txt | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | GHSA-332p-7hrc-92wf |
| 735 | Pillow | = 12.3.0 | 13.0.0 | direct | runtime | backend/requirements-lock.txt | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | GHSA-v9pv-5gc8-w2m6 |
| 744 | pillow | = 12.3.0 | 13.0.0 | direct | runtime | backend/requirements-lock.txt | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | GHSA-5x8w-8jj5-q52h |
| 748 | Pillow | = 12.3.0 | 13.0.0 | direct | runtime | backend/uv.lock | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | GHSA-w889-685w-c8fh |
| 765 | Pillow | = 12.3.0 | 13.0.0 | direct | runtime | backend/uv.lock | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | GHSA-332p-7hrc-92wf |
| 770 | Pillow | = 12.3.0 | 13.0.0 | direct | runtime | backend/uv.lock | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | GHSA-v9pv-5gc8-w2m6 |
| 779 | pillow | = 12.3.0 | 13.0.0 | direct | runtime | backend/uv.lock | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | GHSA-5x8w-8jj5-q52h |
| 835 | certifi | = 2026.6.17 | 2026.10.18 | direct | runtime | backend/requirements-lock.txt | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | GHSA-6q48-6c7w-9gw2 |
| 839 | certifi | = 2026.7.22 | 2026.10.18 | transitive | runtime | backend/uv.lock | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | GHSA-6q48-6c7w-9gw2 |

The critical set is exactly: shell-quote #606; proxy-addr #609/#611/#608/#610;
Pillow #659/#668/#713/#730/#735/#744/#748/#765/#770/#779; certifi #835/#839;
Bouncy Castle #526; tinypool #697/#698. Scope `null` for #526 is preserved.

## 4. High-priority open high subset — `PROPOSED / NOT APPLIED`

Selection rule: open high alerts in auth/crypto/API/internet-facing domains,
priority `P0`/`P1`/`P1_REVIEW`, at most two rows per package, ordered by
package name and alert number. This yields an exact, reproducible subset of
25 rows from the export. Alert 607 has no advisory first-patched version; the
plan keeps `UNKNOWN` and does not invent a target.

| Alert | Package | Domain | Installed | First patched | Manifest | File state | Breaking | Approval owner | Inert proposed command |
|---:|---|---|---|---|---|---|---|---|---|
| 492 | @xmldom/xmldom | xml parsing | 0.9.11 | 0.9.12 | mobile-expo/package-lock.json | CLEAN_BUT_UNASSIGNED_BLOCKED | PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED | Mobile Expo Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd mobile-expo && npm install --package-lock-only @xmldom/xmldom@0.9.12 (approval required) |
| 493 | @xmldom/xmldom | xml parsing | 0.9.11 | 0.9.12 | mobile-expo/package-lock.json | CLEAN_BUT_UNASSIGNED_BLOCKED | PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED | Mobile Expo Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd mobile-expo && npm install --package-lock-only @xmldom/xmldom@0.9.12 (approval required) |
| 531 | axios | internet-facing http | 1.19.0 | 1.20.0 | apps/gula-web-suite/pnpm-lock.yaml | CLEAN_BUT_UNASSIGNED_BLOCKED | MINOR_COMPAT_REVIEW_REQUIRED | Web App Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd apps/gula-web-suite && pnpm install --lockfile-only axios@1.20.0 (approval required) |
| 533 | axios | internet-facing http | 1.19.0 | 1.20.0 | apps/gula-platform-ui-refresh/pnpm-lock.yaml | CLEAN_BUT_UNASSIGNED_BLOCKED | MINOR_COMPAT_REVIEW_REQUIRED | Web App Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd apps/gula-platform-ui-refresh && pnpm install --lockfile-only axios@1.20.0 (approval required) |
| 694 | body-parser | api middleware | 1.20.6 | 1.20.9 | apps/gula-platform-ui-refresh/pnpm-lock.yaml | CLEAN_BUT_UNASSIGNED_BLOCKED | PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED | Web App Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd apps/gula-platform-ui-refresh && pnpm install --lockfile-only body-parser@1.20.9 (approval required) |
| 709 | body-parser | api middleware | 1.20.6 | 1.20.9 | apps/gula-web-suite/pnpm-lock.yaml | CLEAN_BUT_UNASSIGNED_BLOCKED | PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED | Web App Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd apps/gula-web-suite && pnpm install --lockfile-only body-parser@1.20.9 (approval required) |
| 848 | com.google.guava:guava | java libraries | = 33.4.0-jre | 33.7.2 | mobile/android/settings.gradle.kts | CLEAN_BUT_UNASSIGNED_BLOCKED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | Android Platform Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: edit Gradle constraint com.google.guava:guava:33.7.2 in mobile/android/settings.gradle.kts (approval required) |
| 614 | compression | api middleware | 1.8.1 | 1.8.2 | mobile-expo/package-lock.json | CLEAN_BUT_UNASSIGNED_BLOCKED | PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED | Mobile Expo Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd mobile-expo && npm install --package-lock-only compression@1.8.2 (approval required) |
| 836 | dnspython | internet-facing dns | = 2.8.0 | 2.9.0 | backend/requirements-lock.txt | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | Backend Platform Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd backend && uv lock --upgrade-package dnspython==2.9.0 (approval required) |
| 840 | dnspython | internet-facing dns | = 2.8.0 | 2.9.0 | backend/uv.lock | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | Backend Platform Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd backend && uv lock --upgrade-package dnspython==2.9.0 (approval required) |
| 638 | follow-redirects | internet-facing http | 1.16.0 | 1.16.1 | contracts/sdk/typescript/package-lock.json | CLEAN_BUT_UNASSIGNED_BLOCKED | PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED | SDK Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd contracts/sdk/typescript && npm install --package-lock-only follow-redirects@1.16.1 (approval required) |
| 641 | follow-redirects | internet-facing http | 1.16.0 | 1.16.1 | apps/gula-web-suite/pnpm-lock.yaml | CLEAN_BUT_UNASSIGNED_BLOCKED | PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED | Web App Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd apps/gula-web-suite && pnpm install --lockfile-only follow-redirects@1.16.1 (approval required) |
| 837 | joserfc | auth/jwt | = 1.7.4 | 1.7.5 | backend/requirements-lock.txt | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | Backend Platform Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd backend && uv lock --upgrade-package joserfc==1.7.5 (approval required) |
| 841 | joserfc | auth/jwt | = 1.7.4 | 1.7.5 | backend/uv.lock | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | Backend Platform Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd backend && uv lock --upgrade-package joserfc==1.7.5 (approval required) |
| 607 | node-forge | crypto/tls | 1.4.0 | UNKNOWN | mobile-expo/package-lock.json | CLEAN_BUT_UNASSIGNED_BLOCKED | UNKNOWN_NO_ADVISORY_PATCH | Mobile Expo Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: no advisory patch is published for node-forge alert 607; do not invent a version |
| 867 | node-forge | crypto/tls | 1.4.0 | 1.4.1 | mobile-expo/package-lock.json | CLEAN_BUT_UNASSIGNED_BLOCKED | PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED | Mobile Expo Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd mobile-expo && npm install --package-lock-only node-forge@1.4.1 (approval required) |
| 527 | org.bouncycastle:bcprov-jdk18on | crypto | = 1.84 | 1.85 | mobile/android/settings.gradle.kts | CLEAN_BUT_UNASSIGNED_BLOCKED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | Android Platform Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: edit Gradle constraint org.bouncycastle:bcprov-jdk18on:1.85 in mobile/android/settings.gradle.kts (approval required) |
| 855 | pyasn1 | crypto/asn1 | = 0.6.4 | 0.6.5 | backend/requirements-lock.txt | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | Backend Platform Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd backend && uv lock --upgrade-package pyasn1==0.6.5 (approval required) |
| 856 | pyasn1 | crypto/asn1 | = 0.6.4 | 0.6.5 | backend/requirements-lock.txt | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | Backend Platform Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd backend && uv lock --upgrade-package pyasn1==0.6.5 (approval required) |
| 529 | undici | internet-facing http | 6.28.0 | 6.28.1 | mobile-expo/package-lock.json | CLEAN_BUT_UNASSIGNED_BLOCKED | PATCH_LEVEL_LOW_BREAKING_RISK_UNTESTED | Mobile Expo Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd mobile-expo && npm install --package-lock-only undici@6.28.1 (approval required) |
| 804 | undici | internet-facing http | 6.28.0 | 6.29.1 | mobile-expo/package-lock.json | CLEAN_BUT_UNASSIGNED_BLOCKED | MINOR_COMPAT_REVIEW_REQUIRED | Mobile Expo Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd mobile-expo && npm install --package-lock-only undici@6.29.1 (approval required) |
| 592 | urllib3 | internet-facing http | = 2.7.0 | 2.8.0 | backend/requirements-lock.txt | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | Backend Platform Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd backend && uv lock --upgrade-package urllib3==2.8.0 (approval required) |
| 593 | urllib3 | internet-facing http | = 2.7.0 | 2.8.0 | backend/uv.lock | DIRTY_PROTECTED | UNKNOWN_RANGE_OR_NONSEMVER_REVIEW | Backend Platform Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd backend && uv lock --upgrade-package urllib3==2.8.0 (approval required) |
| 693 | zod | api input validation | 4.4.3 | 4.6.6 | apps/gula-platform-ui-refresh/pnpm-lock.yaml | CLEAN_BUT_UNASSIGNED_BLOCKED | MINOR_COMPAT_REVIEW_REQUIRED | Web App Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd apps/gula-platform-ui-refresh && pnpm install --lockfile-only zod@4.6.6 (approval required) |
| 708 | zod | api input validation | 4.4.3 | 4.6.6 | apps/gula-web-suite/pnpm-lock.yaml | CLEAN_BUT_UNASSIGNED_BLOCKED | MINOR_COMPAT_REVIEW_REQUIRED | Web App Owner + Security Architecture Owner | INERT_TEXT_NOT_EXECUTED: cd apps/gula-web-suite && pnpm install --lockfile-only zod@4.6.6 (approval required) |

## 5. Protected paths and approval boundary

The following paths were dirty at the point-in-time capture. Their SHA-256
values and git status are recorded in
`/tmp/opencode/wave04_e/provenance_wave04_e.json` and
`/tmp/opencode/wave04_e/provenance_wave04_e.tsv`; this workstream only read
them.

| Protected path | Planning file state | Approval owner |
|---|---|---|
| `.github/dependabot.yml` | DIRTY_PROTECTED | Dependency Governance Owner + Security Architecture Owner |
| `backend/pyproject.toml` | DIRTY_PROTECTED | Backend Platform Owner + Security Architecture Owner |
| `backend/requirements.txt` | DIRTY_PROTECTED | Backend Platform Owner + Security Architecture Owner |
| `backend/requirements-lock.txt` | DIRTY_PROTECTED | Backend Platform Owner + Security Architecture Owner |
| `backend/uv.lock` | DIRTY_PROTECTED | Backend Platform Owner + Security Architecture Owner |
| `frontend-v3/package.json` | DIRTY_PROTECTED | Frontend Platform Owner + Security Architecture Owner |
| `frontend-v3/package-lock.json` | DIRTY_PROTECTED | Frontend Platform Owner + Security Architecture Owner |
| `pyproject.toml` | DIRTY_PROTECTED | Repository Owner + Security Architecture Owner |
| `shared/pyproject.toml` | DIRTY_PROTECTED | Shared Library Owner + Security Architecture Owner |

**Exact approval boundary:** no dependency file edit, native package-manager
execution, lockfile regeneration, alert state change, commit, push, reset,
clean, or gate award is permitted until written path-level approval from the
named owner(s) reconciles these pre-existing dirty diffs and explicitly grants
commit/push authority. Clean paths remain `CLEAN_BUT_UNASSIGNED_BLOCKED` until
a named owner receives write ownership.

Clean but unassigned/blocked targets: `mobile-expo/package-lock.json`,
`apps/gula-web-suite/pnpm-lock.yaml`,
`apps/gula-platform-ui-refresh/pnpm-lock.yaml`, `package-lock.json`,
`pnpm-lock.yaml`, `contracts/sdk/typescript/package-lock.json`,
`platform/ui/package-lock.json`, `platform/apps/pharmacy/package-lock.json`,
`mobile/android/settings.gradle.kts`.

## 6. Blockers and residuals

1. GitHub reachability is disabled for all 381 open alerts; runtime/production
   relevance is inferred and unverified.
2. Pre-existing diffs in the nine protected paths must be preserved and
   reconciled before any edit.
3. Clean lockfiles have no assigned write owner; no upgrade may be applied.
4. Alert 607 has no advisory first-patched version; `UNKNOWN` is preserved.
5. TinyPool #697/#698 require major-version compatibility approval.
6. Trivy and Grype databases were absent in Wave 03 evidence; no fresh
   vulnerability scan is claimed. `security-audit/` scan artifacts are stale.
7. No alert was dismissed, assigned, or modified; the residual alert state is
   unchanged.

## 7. Commands to reproduce (read-only)

```bash
PYTHONDONTWRITEBYTECODE=1 /home/samertts/.cache/gula-int-py312/bin/python scripts/dependency_upgrade_plan_wave04.py \
  --alerts /tmp/opencode/wave03_deps/alerts_all.json \
  --matrix /tmp/opencode/wave03_deps/OPEN_ALERTS_MATRIX.tsv \
  --repo /home/samertts/workspace/projects/gula-integration \
  --out-dir /tmp/opencode/wave04_e

PYTHONDONTWRITEBYTECODE=1 PYTEST_ADDOPTS='-p no:cacheprovider' PYTHONPATH=. \
  /home/samertts/.cache/gula-int-py312/bin/python -m pytest \
  scripts/tests/test_dependency_upgrade_plan_wave04.py \
  scripts/tests/test_artifact_integrity_wave04.py -q
```

No command above installs, upgrades, or executes a package-manager action.
The upgrade strings in this document and in `upgrade_plan.json` are inert text.

## 8. Final disposition

`IMPLEMENTED / TESTED / PARTIALLY VERIFIED / PROPOSED / BLOCKED` — no closure
claim is made; the planner and tests are implemented and tested; advisory
mapping is partially checked from the export (not a bare VERIFIED claim);
every upgrade is proposed and blocked pending the exact path-level approval
above. No gate was awarded.
