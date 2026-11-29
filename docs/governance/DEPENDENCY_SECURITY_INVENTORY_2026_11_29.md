# Dependency Security Inventory — 2026-11-29

**Mission:** `GULA-MASTER-EXECUTION-2026-001`
**Method:** read-only inspection of manifests, lockfiles, local caches and existing advisory reports; no install, fetch, lockfile regeneration, or package upgrade.
**Release posture:** `HOLD`; `GULA_SECURITY_AND_RISK_REGISTER.md:6-8` remains `NOT CERTIFIED`.

## 1. Backend Python — source-verified fixed

| Package | Declared / resolved | Evidence |
|---|---|---|
| Pillow | `>=13.0.0`; locked `13.0.0`; uv `13.0.0` | `backend/requirements.txt:19`, `backend/pyproject.toml:26`, `requirements-lock.txt:35`, `uv.lock:847-848`; closure evidence `GOVERNANCE/DEPENDENCY_VULNERABILITY_REPORT.md:157-172,187-189` |
| joserfc | `>=1.7.6`; lock `1.7.6`; uv `1.8.0` | `requirements.txt:15`, `pyproject.toml:23`, `requirements-lock.txt:53`, `uv.lock:737-738` |
| certifi | `>=2026.10.18`; lock `2026.10.18`; uv `2026.10.23` | `requirements.txt:38`, `requirements-lock.txt:8`, `uv.lock:130-131` |
| urllib3 / pyasn1 / dnspython / idna | `2.8.0 / 0.6.5 / 2.9.2 / 3.20` | `requirements-lock.txt:15,27,38,65`; `uv.lock` matches |
| Jinja2 | `>=3.1.6`, locked `3.1.6`; version is advisory-fixed. Source-level assurance is **PARTIALLY VERIFIED / NOT CERTIFIED**, not closed: `SECURITY_FIX_EVIDENCE_2026_11_29.md` sections 1/1a record sandboxing and channel coverage but no CodeQL rescan | `requirements.txt:21`, `requirements-lock.txt:29` |

Manifest drift remains: `cryptography` floor is `>=43.0.0` in `requirements.txt:16` but `>=49.0.0` in `pyproject.toml:24`; lock resolves `50.0.0`. Jinja2 is absent from `backend/pyproject.toml` dependency list. These are reconciliation items, not active vulnerabilities.

## 2. JavaScript — source-verified fixed vs open

| Package | Current | Local advisory evidence | Status |
|---|---|---|---|
| DOMPurify | `3.4.13` (`apps/gula-web-suite/pnpm-lock.yaml`) and `3.4.14` (`apps/gula-platform-ui-refresh/pnpm-lock.yaml`) | Cached `GHSA-55q2-fjhq-7xh7`: `<=3.4.12` | Fixed; stale `security-audit/trivy.json` still reports `3.4.12` |
| axios | `1.21.1` in `frontend-v3/package-lock.json` | Cached ranges all `<1.20.0` | Fixed in frontend-v3 |
| axios | `1.19.0` in root and pnpm locks; `1.18.1` in root `package-lock.json` | Cached prototype-pollution, proxy/MITM, HTTP/2 and SSRF ranges | Open; first fixed version locally inferable is `1.20.0` |
| proxy-addr | `2.0.7` in four lockfiles | No local vulnerable range | Unresolved; do not declare fixed |
| shell-quote | `1.10.0` in `mobile-expo/package-lock.json` | No local advisory or newer cached packument | Unresolved |
| TinyPool | `1.1.1` in web-suite lock | No local advisory; cached `latest 2.1.0` is a major/minor jump | Unresolved; no minimal safe bump inferable |
| @trpc/server | `11.18.0` | Alert only in `.audit/dependabot-browser-findings-20260811.md:23`, no local range | Unresolved |
| pnpm | `10.34.5` | Command-injection alert in same file, no local fixed version | Unresolved |

`frontend-v3/package-lock.json` contains none of DOMPurify, shell-quote, proxy-addr or TinyPool.

## 3. Candidates only — no change applied

| Target | Candidate | Evidence | Caveat |
|---|---|---|---|
| axios | `1.20.0` first fixed; `1.21.1` cached latest | npm cache advisory ranges; `frontend-v3` already uses `1.21.1` | Requires authorized lock regeneration; do not downgrade |
| DOMPurify | `3.4.13` sufficient; `3.4.14` optional alignment | Local advisory range | Current app locks already fixed |
| proxy-addr | `2.0.8` cached tarball/integrity | npm cache metadata | No local advisory proving security fix |
| certifi | `2026.11.20` wheel cached | uv cache | Unnecessary churn; current version already advisory-fixed |

Do not regress to cached vulnerable wheels: Pillow `12.3.0`, joserfc `1.7.4`, urllib3 `2.7.0`, pyasn1 `0.6.4`, certifi `2026.7.22`.

## 4. Source-level controls confirmed

- SSRF integration tester: `backend/app/integration/testing.py:18-54` allow-list and `follow_redirects=False`; test `backend/tests/test_runtime_security_guards.py:12-23`.
- FHIR base URL: `backend/app/identity/admin/services.py:368-381`; test `backend/tests/identity/test_security_audit_phase9.py:186-194`.
- Control-plane health SSRF: a tested guard is recorded in `SECURITY_FIX_EVIDENCE_2026_11_29.md` section 2/2a and in the master ledger. This conflicts with the still-open finding at `GOVERNANCE/SECURITY_REVIEW_REPORT.md:560`; treat it as an unresolved assurance/documentation conflict, not a gate closure.
- Weak hashing: HMAC-SHA3-512 at `backend/app/national/ecosystem/partners/service.py:219-225` and `backend/app/security/oauth2_provider.py:80-86`; HMAC-SHA256 at `shared/security/hmac.py:11,16`.
- Log hygiene: `scripts/quality_gate.py:339-366`, `scripts/constitution_enforcer.py:1295,1311-1325`, `contracts/sdk/python/gula/client.py:157-217`, `backend/app/gateways/residency_gateway.py:119-132` do not log headers/tokens/secrets.
- TLS header check: `.audit/check_security_headers.py:19-23` uses default context, TLS 1.2 minimum and hostname checking.

## 5. Remaining open work

1. Regenerate root/pnpm axios locks to `>=1.20.0` under an authorized dependency change, then run frontend tests.
2. Resolve proxy-addr, shell-quote, TinyPool, @trpc/server and pnpm with fresh advisory evidence; no local fixed-version proof exists.
3. Refresh stale `security-audit/trivy.json` and `sbom.json` from an authorized scan; do not overwrite dashboard counts with failed API output.
4. Reconcile `requirements.txt` / `pyproject.toml` / `requirements-lock.txt` / `uv.lock` to one canonical set.
5. Preserve `NOT CERTIFIED` and `HOLD` until named security acceptance is recorded.

Independent read-only re-inventory (2026-11-29) closed **no** dependency alert: all upgrades and lockfile regenerations remain blocked by clean-file/ownership rules, Python named-advisory closure remains only historically recorded, and npm/pnpm findings have either no local fixed-version proof or require a major upgrade with approval. Cached `npm audit --offline` / `pnpm audit --offline` results are only as fresh as the local advisory cache and were not treated as closure evidence.

---

## 6. Wave 03 — authoritative GitHub REST export (2026-11-29, read-only)

Environment: HEAD `ff194e057e1a63d803ee36fc155b1c4d99912d2b`; branch `execution/gula-master-security-and-parity-20261129`; `gh 2.96.0`; viewer `samertts` with `admin: true` on `samertts/gula-platform`.

Exact commands and observed results:

| Command | Exit | Evidence |
|---|---:|---|
| `gh api /repos/samertts/gula-platform/dependabot/alerts --paginate > /tmp/opencode/wave03_deps/dependabot_alerts_raw.json 2> /tmp/opencode/wave03_deps/dependabot_alerts_stderr.txt` | `0` | 6,827,979 bytes stdout; 0 bytes stderr |
| `jq -s 'add' /tmp/opencode/wave03_deps/dependabot_alerts_raw.json > /tmp/opencode/wave03_deps/alerts_all.json` | `0` | 862 alert objects |
| `gh api /repos/samertts/gula-platform --jq '{full_name, private, default_branch, permissions: .permissions, archived}'` | `0` | `full_name=samertts/gula-platform`, `default_branch=main`, `permissions.admin=true`, `private=false`, `archived=false` |
| `gh api /user --jq '{login, type, name}'` | `0` | `login=samertts`, `type=User` |

Historical note: `.audit/dependabot-browser-findings-20260811.md:27`, `docs/DEPENDABOT_GITHUB_STATUS_2026-08-20.md:11` and `audit/github-security-inventory-2026-08-14.md:7,34,224` record that authenticated REST export previously failed with `HTTP 403` / `Resource not accessible by integration` and that browser dashboard snapshots were used. The current `gh api` call above succeeded with exit `0`. No alert was dismissed, modified or assigned in this wave.

Current exact counts:

| Dimension | Count |
|---|---:|
| All alerts returned | 862 |
| `open` | 381 |
| `fixed` | 474 |
| `auto_dismissed` | 7 |
| Critical / High / Medium / Low — all states | 37 / 386 / 379 / 60 |
| Critical / High / Medium / Low — **open** | 20 / 191 / 142 / 28 |
| Open direct / transitive | 217 / 164 |
| Open `runtime` / `development` / `scope=null` | 301 / 77 / 3 |
| Closed alerts with advisory `withdrawn_at != null` | 0 |

Open alert IDs by severity (complete):

- Critical (20): `526, 606, 608, 609, 610, 611, 659, 668, 697, 698, 713, 730, 735, 744, 748, 765, 770, 779, 835, 839`
- High (191): `480, 481, 487, 488, 490, 492, 493, 494, 496, 497, 498, 499, 500, 501, 509, 510, 511, 513, 514, 515, 521, 522, 523, 527, 529, 531, 532, 533, 534, 535, 536, 538, 539, 540, 541, 542, 543, 544, 545, 546, 547, 548, 549, 550, 551, 552, 559, 560, 561, 562, 563, 564, 568, 570, 571, 572, 573, 574, 575, 577, 578, 579, 583, 584, 585, 586, 587, 588, 592, 593, 601, 605, 607, 612, 613, 614, 615, 617, 618, 619, 620, 621, 622, 631, 632, 636, 638, 640, 641, 642, 643, 644, 646, 647, 648, 649, 654, 655, 660, 661, 662, 664, 665, 666, 669, 670, 671, 674, 675, 676, 678, 693, 694, 708, 709, 710, 715, 716, 717, 718, 720, 725, 726, 727, 728, 733, 736, 738, 739, 740, 741, 742, 745, 750, 751, 752, 753, 755, 760, 761, 762, 763, 768, 771, 773, 774, 775, 776, 777, 782, 799, 800, 801, 804, 813, 814, 829, 830, 836, 837, 840, 841, 845, 846, 848, 853, 854, 855, 856, 857, 858, 859, 860, 861, 862, 863, 867, 868, 869, 870, 874, 880, 882, 888, 889, 890, 891, 899, 901, 903, 904`
- Medium (142): `479, 482, 483, 484, 485, 486, 491, 495, 502, 503, 504, 505, 506, 507, 508, 512, 516, 517, 518, 519, 520, 528, 553, 554, 555, 556, 557, 558, 569, 576, 580, 581, 582, 589, 590, 591, 594, 595, 596, 597, 598, 599, 603, 625, 629, 630, 633, 634, 635, 637, 651, 652, 657, 658, 663, 667, 672, 673, 677, 679, 680, 681, 685, 686, 688, 689, 695, 696, 702, 704, 711, 714, 719, 721, 722, 723, 724, 729, 732, 734, 737, 743, 746, 749, 754, 756, 757, 758, 759, 764, 767, 769, 772, 778, 780, 781, 788, 789, 792, 794, 796, 802, 803, 806, 807, 808, 810, 812, 815, 817, 818, 821, 822, 823, 825, 826, 828, 831, 832, 833, 834, 838, 842, 844, 849, 850, 851, 852, 871, 875, 876, 878, 884, 885, 886, 887, 892, 895, 896, 897, 900, 902`
- Low (28): `530, 537, 683, 684, 687, 690, 691, 692, 700, 701, 703, 705, 706, 707, 793, 795, 797, 798, 811, 816, 819, 827, 872, 873, 877, 893, 894, 898`

Full per-alert fields are in `docs/governance/DEPENDENCY_REMEDIATION_MATRIX_2026_11_29.md` and `/tmp/opencode/wave03_deps/OPEN_ALERTS_MATRIX.tsv`. GitHub `reachability.verdict` is `disabled` for all 381 open alerts; every production-reachability value in the matrix is therefore an inference from `scope=runtime`, manifest path and app/component ownership, explicitly `UNVERIFIED`, never a GitHub reachability result.

Comparison with prior snapshots: `.audit/dependabot-browser-findings-20260811.md:5` recorded **133 open / 50 closed** for commit `bd57c6b`; `.audit/security-audit-notes.md:28` recorded **181 open / 191 closed**; `docs/programs/GULA_CURRENT_REPOSITORY_STATE.md:48` and `docs/programs/GULA_RISK_REGISTER.md:25` recorded **135 open** (3 critical, 47 high, 74 medium, 11 low); `audit/github-security-inventory-2026-08-14.md:143,172,228` recorded **2 open / 378 closed** then **0 open / 380 closed**; `docs/DEPENDABOT_GITHUB_STATUS_2026-08-20.md:9` recorded **1 open / 89 closed**. The current REST export supersedes all of these point-in-time browser snapshots. The increase is not attributed to this wave; no package change was made.

Corrections to sections 1–3 caused by the authoritative export:

- Pillow, certifi and joserfc are **not closed on GitHub**. Open critical alerts remain for Pillow (`=12.3.0` → first patched `13.0.0`) at #659/#668/#713/#730/#735/#744/#748/#765/#770/#779 and for certifi (`=2026.6.17`/`=2026.7.22` → `2026.10.18`) at #835/#839; open joserfc alerts #837/#838/#841/#842 exist. The local dirty working tree resolves Pillow `13.0.0`, certifi `2026.10.18`/`2026.10.23` and joserfc `1.7.6`/`1.8.0`; that local state is not the GitHub dependency snapshot and cannot close alerts.
- DOMPurify is **not fully closed**. The previously recorded `GHSA-55q2-fjhq-7xh7` (`<=3.4.12`) is superseded by 10 open low alerts — #530, #537, #684, #690, #691, #692, #701, #705, #706, #707 — against `3.4.13`/`3.4.14`, with first patched `3.4.16` or `3.4.17`.
- axios remains open in the GitHub snapshot (72 open alerts including #789 in `frontend-v3/package-lock.json` at `1.18.1`), even though the local dirty frontend-v3 lock resolves `1.21.1`. The earlier “fixed in frontend-v3” statement is local-only.
- proxy-addr now has authoritative advisory evidence: 4 critical open alerts (#608–#611), `2.0.7` affected, first patched `2.0.8`. shell-quote #606 is critical, `1.10.0` affected, first patched `1.11.0`. TinyPool #697/#698 are critical but `scope=development`; first patched `2.1.2`/`2.1.1`.
- The prior “unresolved” entries for `@trpc/server` and `pnpm` are superseded: current alerts #329/#140 (`@trpc/server 11.6.0`, GHSA-43p4-m455-4f4j, patched `11.8.0`) and all listed pnpm alerts are `fixed`. No local upgrade was applied in this wave.
- No Dependabot alert exists for Jinja2 in the 862-alert export; the earlier Jinja2 statement remains limited to source assurance (`PARTIALLY VERIFIED / NOT CERTIFIED`; no CodeQL rescan).

## 7. Wave 03 — provenance and scanner evidence

All files below were hashed with `sha256sum`; the complete manifest is `/tmp/opencode/wave03_deps/SHA256SUMS_repo.txt` with metadata in `provenance_repo.tsv` (103 rows: 102 hashed repository files plus 1 recorded missing path `frontend-v2/package-lock.json`) and `/tmp/opencode/wave03_deps/SHA256SUMS_evidence.txt`. Verification command: `cd /home/samertts/workspace/projects/gula-integration && sha256sum -c /tmp/opencode/wave03_deps/SHA256SUMS_repo.txt`. Point-in-time `git status` is recorded per row; concurrent user work may change it after generation.

| File | SHA-256 | Bytes | Git status at generation |
|---|---|---:|---|
| `backend/requirements-lock.txt` | `6aab0584bdcbfdcad8c03ca438c43fd9e3164187887b5bea5d6f550f3b0a90ce` | 1201 | `M` |
| `backend/uv.lock` | `b4539da92cd5370da9726898cf06cc2ee59f8181fd38c43e86de426ce775c00e` | 334354 | `M` |
| `frontend-v3/package-lock.json` | `75f8d008e50163e234a0137d328f96060186f98a06f4bcaf0568140ffc9dc475` | 371766 | `M` |
| `package-lock.json` | `6761107c64a03438839d781d4be0ee1790120b21fa9284ce88734b6f5cae0900` | 231277 | clean |
| `pnpm-lock.yaml` | `85d16a85a274856952809759ddba3031aa96b78832b9eaa9bbedb945aefff4be` | 147080 | clean |
| `apps/gula-web-suite/pnpm-lock.yaml` | `c28eae76f8fe9320b5708154bbcc116cfc561ce7e79e46843047adec346c8650` | 277044 | clean |
| `apps/gula-platform-ui-refresh/pnpm-lock.yaml` | `a532b437dd845fe20a8a9e921c25a417ed4a02d2095d3adcf9698d9d27fb9597` | 276734 | clean |
| `mobile-expo/package-lock.json` | `443ca2578aa5fdca7dd7a7a5c604d6ea40a19a4f5c6d2eabae56cbb0763c01ba` | 474466 | clean |
| `mobile/android/settings.gradle.kts` | `3ce4ef8dc71f9e0b80171514cb668e6d124ad6968663c25aeb07e70f358b2808` | 721 | clean |
| `security-audit/trivy.json` | `80bfb77d1ff0ba06323adad91a237c5e1b9aa372242092a9952fb819250a63fc` | 645748 | clean but stale |
| `security-audit/sbom.json` | `b2e7fa25435698abfbe90d86146e0b8ffeb8e1a6dcaa9ed2ab2fee6159b76ca6` | 2078851 | clean but stale |
| `security-audit/grype.json` | `5e3e867c8aae26cb8efc6b42b823f8793c03b801edcc03ed7e0faf6b79750d16` | 603248 | clean but stale |

Scanner availability and exact results:

| Tool | Version command / result | Scan command / result |
|---|---|---|
| `syft` | `syft version` → `1.49.0`, exit `0` | `syft dir:/home/samertts/workspace/projects/gula-integration -o cyclonedx-json > /tmp/opencode/wave03_deps/syft_fresh.cdx.json` → exit `0`; 4,392,919 bytes; CycloneDX 1.7, timestamp `2026-11-29T12:48:35+03:00`, 3,341 components, 1,446 dependencies. Generated from the **dirty working tree**, not clean HEAD; written only to `/tmp`. |
| `trivy` | `trivy --version` → `0.72.0`, exit `0` | `trivy fs --no-progress --skip-db-update --offline-scan --scanners vuln -f json -o /tmp/opencode/wave03_deps/trivy_fresh.json /home/samertts/workspace/projects/gula-integration` → exit `1`; message `The first run cannot skip downloading DB` / `--skip-db-update cannot be specified on the first run`. No fresh Trivy vulnerability result produced. |
| `grype` | `grype version` → `0.116.0`, exit `0` | `GRYPE_CHECK_FOR_APP_UPDATE=false GRYPE_DB_AUTO_UPDATE=false grype dir:/home/samertts/workspace/projects/gula-integration -o json > /tmp/opencode/wave03_deps/grype_fresh.json` → exit `1`; message `failed to load vulnerability db: database does not exist`. No fresh Grype result produced. |

No SBOM or vulnerability database was fabricated. `security-audit/trivy.json` embeds `CreatedAt=2026-07-24T12:36:57.854818383+03:00`, Trivy `0.72.0`, commit `1d0b001e3119bebf1fda4cb14ee80df0123dbc3f` (an ancestor of current HEAD, `git merge-base --is-ancestor` exit `0`), 5 result groups and 3 findings; `security-audit/sbom.json` embeds syft `1.49.0`, `timestamp=2026-07-24T12:39:22+03:00`, 1,580 components and 575 dependencies; `security-audit/grype.json` embeds `timestamp=2026-07-24T12:50:03.630754365+03:00` and 151 matches; `docs/sbom/latest.sbom.json` embeds `created=2026-07-18T11:46:21Z` and 184 SPDX packages. At 2026-11-29 these are 128, 128, 128 and 134 days stale respectively and do not represent current HEAD. The stale Trivy findings are react-router entries whose GitHub alerts are now `fixed`; they must not be used as current open-alert evidence.

## 8. Wave 03 — closure reconciliation and ownership blockers

Every explicit Dependabot closure/count claim found in the reviewed local evidence is reconciled in `docs/governance/DEPENDENCY_REMEDIATION_MATRIX_2026_11_29.md` §4. Summary: the historical `0 open / 380 closed` statement is superseded; alert #471 is genuinely `fixed` at `2026-11-15T10:09:47Z` with advisory `GHSA-8c42-7qj2-3j46` not withdrawn; #1/#289/#295/#310/#313/#467/#468/#469/#906 are `fixed` with no withdrawn advisory; 7 `auto_dismissed` alerts have no dismissal reason and no withdrawn advisory and are **not** claimed as fixed. No alert was closed by this wave.

Eight dependency files are dirty and blocked: `backend/pyproject.toml`, `backend/requirements-lock.txt`, `backend/requirements.txt`, `backend/uv.lock`, `frontend-v3/package-lock.json`, `frontend-v3/package.json`, `pyproject.toml`, `shared/pyproject.toml`. `.github/workflows/nightly.yml` also became dirty during this wave (observed at `2026-11-29T09:51:14Z`; it had all-fixed alerts only). Clean alerted lockfiles are still `CLEAN_BUT_UNASSIGNED_BLOCKED`: no manifest/lockfile was assigned to this subagent for modification. Exact requests are in `docs/governance/DEPENDENCY_APPROVAL_REQUESTS_2026_11_29.md`. `HOLD`, D-020 and D-021 are unchanged; no gate is awarded.

## 9. Independent-review disposition — VERIFIED WITH RESIDUALS

**Disposition: VERIFIED WITH RESIDUALS.** The two low residuals raised by the follow-up independent review were resolved with evidence-only changes; four medium residuals remain open and are recorded below. No gate is awarded and no commit was made.

| Low residual | Handling | Exact evidence / counts |
|---|---|---|
| Advisory cross-check wording in matrix §4 overstated coverage ("each unique GHSA in the named-alert list" while only 10 GHSAs were checked) | Resolved by **performing the missing read-only checks**, not by weakening the claim. Ran the same `gh api "/advisories/$g" --jq '{ghsa_id,severity,withdrawn_at,published_at,updated_at,cve_id,summary}'` for `GHSA-43p4-m455-4f4j` (#329/#140) and all 23 unique pnpm GHSAs from the 46 fixed pnpm alerts. Matrix §4 now states the exact coverage: 34 unique GHSAs (10 + 1 + 23). | `advisory_state_checks.jsonl` 34 lines; `advisory_state_checks_exit.txt` 34 lines, 0 non-zero exits; `advisory_state_checks_stderr.txt` 0 bytes; `jq -r '.withdrawn_at // "NULL"' ... | grep -vc '^NULL$'` → 0. Input list: `advisory_checks_additional.txt` (24 lines); `pnpm_ghsas.txt` (23 lines). |
| `.github/dependabot.yml` had a verified 35/0 dirty diff but was absent from `SHA256SUMS_repo.txt` and `provenance_repo.tsv` | Added the exact path to `/tmp/opencode/wave03_deps/build_provenance.py`, regenerated both manifests, and updated the count statement in §7 from 102 rows / 101 hashed to **103 rows / 102 hashed + 1 missing**. The file itself was **not edited**; its `M` status and 35/0 diff are preserved. | SHA-256 `e892620c9829b9c4840d1d759f082c270f2ac52327df5d77e078eeffd5843e0c`, 13,003 bytes, mtime `2026-11-18T19:35:49Z`, status ` M .github/dependabot.yml`. |

Re-verification after the changes (exact commands and exits):

| Command | Exit | OK | Non-OK |
|---|---:|---:|---:|
| `sha256sum -c /tmp/opencode/wave03_deps/SHA256SUMS_repo.txt > /tmp/opencode/wave03_deps/repo_check_final.txt 2>&1` | 0 | 102 | 0 |
| `sha256sum -c /tmp/opencode/wave03_deps/SHA256SUMS_evidence.txt > /tmp/opencode/wave03_deps/evidence_check_final.txt 2>&1` | 0 | 35 | 0 |

Remaining medium residuals (not resolved by this wave):

1. **Live freshness** — all counts are a point-in-time REST export at HEAD `ff194e057e1a63d803ee36fc155b1c4d99912d2b`; GitHub may have re-analysed dependencies since capture. No claim of a live zero or of a gate is made.
2. **Reachability disabled** — `reachability.verdict` is `disabled` for all 381 open alerts; production reachability is inferred from scope and manifest path only, explicitly `UNVERIFIED`.
3. **No fresh vulnerability scan** — `trivy` and `grype` exited `1` because their databases are absent; the repository scan artifacts remain 128–134 days stale. The only fresh artifact is the syft SBOM generated from the dirty working tree under `/tmp/opencode/wave03_deps/`.
4. **Local/GitHub snapshot drift** — dirty local locks resolve patched versions (Pillow `13.0.0`, certifi `2026.10.18/23`, joserfc `1.7.6/1.8.0`, axios `1.21.1`) while GitHub still records vulnerable versions; only a committed and pushed dependency graph can change that state, and this wave does not do so.

Only the three owned repository paths were changed by this work: `docs/governance/DEPENDENCY_SECURITY_INVENTORY_2026_11_29.md`, `docs/governance/DEPENDENCY_REMEDIATION_MATRIX_2026_11_29.md` and `docs/governance/DEPENDENCY_APPROVAL_REQUESTS_2026_11_29.md`. No manifest, lockfile, workflow, source file, ledger or other repository path was modified, staged or committed by this work; the pre-existing `M` states (including `.github/dependabot.yml`, 35/0, and `.github/workflows/nightly.yml`, 105/23) are unchanged from before this follow-up.
