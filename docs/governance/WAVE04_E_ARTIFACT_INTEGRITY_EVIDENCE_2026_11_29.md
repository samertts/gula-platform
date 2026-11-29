# Wave 04 Workstream E — Artifact Integrity Evidence — 2026-11-29

**Mission:** `GULA-MASTER-EXECUTION-2026-001`
**Predicate:** `urn:gula:dependency-evidence:wave04:v1`
**Predicate language:** isolated dependency-evidence snapshot; not closure; not SLSA; not a dependency SBOM
**Posture:** `HOLD=TRUE`; no gate awarded; no production approval claimed

This document records point-in-time dependency evidence only. It is not an
attestation, not a gate award, and makes no `production_ready` claim. No
dependency file was edited, no package-manager command was run, no alert was
dismissed or assigned, and no file was staged or committed.

## 1. Environment

| Field | Value |
|---|---|
| Repository | `/home/samertts/workspace/projects/gula-integration` |
| Live HEAD | `7f87ba2bd419ee63f26aa01502ea6c9525bc026b` |
| Wave 03 authoritative export HEAD | `ff194e057e1a63d803ee36fc155b1c4d99912d2b` |
| Branch | `execution/gula-master-security-and-parity-20261129` |
| Upstream | `origin/execution/gula-master-security-and-parity-20261129` |
| Upstream divergence (ahead/behind) | `0 0` |
| Python | `/home/samertts/.cache/gula-int-py312/bin/python` (3.12.13) |
| pytest | 9.2.0 |
| Ruff | 0.16.10 |
| Syft | 1.49.0 |
| Runtime evidence root | `/tmp/opencode/wave04_e/` |
| Git status entries at last capture | 1038 (includes concurrent work from other agents; six paths are owned by this workstream) |

The live HEAD is later than the Wave 03 export HEAD. No checkout, reset, or
history rewrite was performed; both SHAs are recorded as separate facts.

## 2. Exact commands and exits

All commands were run from the repository root unless noted. Outputs were
redirected only under `/tmp/opencode/wave04_e/`.

| # | Command | Exit | Result |
|---:|---|---:|---|
| 1 | `git status --porcelain=v1 --untracked-files=all > /tmp/opencode/wave04_e/git_status_before.txt` | 0 | 968 baseline entries |
| 2 | `git archive HEAD \| tar -x -C /tmp/opencode/wave04_e/head-tree` | 0 | HEAD-only tree extracted |
| 3 | `syft dir:/tmp/opencode/wave04_e/head-tree -o cyclonedx-json > /tmp/opencode/wave04_e/head_tree_sbom.cdx.json` | 0 | CycloneDX 1.7; 3,323 components; one benign `WARN no explicit name and version provided for directory source` |
| 4 | `PYTHONDONTWRITEBYTECODE=1 /home/samertts/.cache/gula-int-py312/bin/python scripts/dependency_upgrade_plan_wave04.py --alerts /tmp/opencode/wave03_deps/alerts_all.json --matrix /tmp/opencode/wave03_deps/OPEN_ALERTS_MATRIX.tsv --repo /home/samertts/workspace/projects/gula-integration --out-dir /tmp/opencode/wave04_e` | 0 | 20 critical rows; 25 high-priority rows; 381 open alerts |
| 5 | `PYTHONDONTWRITEBYTECODE=1 /home/samertts/.cache/gula-int-py312/bin/python scripts/artifact_integrity_wave04.py --repo /home/samertts/workspace/projects/gula-integration --sbom /tmp/opencode/wave04_e/head_tree_sbom.cdx.json --sbom-label HEAD_ONLY_ARCHIVE_SYFT --out-dir /tmp/opencode/wave04_e` | 0 | Predicate and four artifacts emitted; internal `sha256sum -c` PASS on attempt 2 |
| 6 | `PYTHONDONTWRITEBYTECODE=1 PYTEST_ADDOPTS='-p no:cacheprovider' PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest scripts/tests/test_dependency_upgrade_plan_wave04.py scripts/tests/test_artifact_integrity_wave04.py -q` | 0 | Original narrower run: `5 passed in 0.94s`. Regenerated final D/E run in `/tmp/opencode/wave04_integration/pytest_de_final.log`: `11 passed, 1 warning in 1.06s`, exit `0`. No skip, xfail, filter, or weakened assertion. |
| 7 | `RUFF_CACHE_DIR=/tmp/opencode/wave04_e/ruff_cache ruff check <four new Python files>` | 0 | `All checks passed!` |
| 8 | `RUFF_CACHE_DIR=/tmp/opencode/wave04_e/ruff_cache ruff format --check <four new Python files>` | 0 | `4 files already formatted` |
| 9 | `cd /tmp/opencode/wave04_e && sha256sum -c SHA256SUMS_wave04_e.txt` | 0 | 3 lines `OK`; no `FAILED` |
| 10 | `PRE_COMMIT_HOME=/tmp/opencode/wave04_e/pre_commit_home PYTHONDONTWRITEBYTECODE=1 pre-commit run --files <six owned paths>` | 0 | All applicable hooks passed; no auto-fix |
| 11 | `git status --porcelain=v1 --untracked-files=all > /tmp/opencode/wave04_e/git_status_after.txt` | 0 | Final status captured; see §7 |

A formatting pass (`ruff format`, exit 0) was applied only to the four owned
Python files before the final checks. A transient syntax defect introduced by
that formatter pass was corrected before the final generation and test runs;
the final `ruff check`, `format --check`, pytest, and script runs all exited 0.
Two transient bytecode files from a compile probe were removed; no pre-existing
file was changed.

## 3. Generated artifacts and SHA-256

The original `/tmp/opencode/wave04_e/` artifacts were destroyed by an OpenCode
host server restart. They were regenerated read-only from the current HEAD
archive and the restored/reconstructed inputs described in
`WAVE04_E_DEPENDENCY_UPGRADE_PLAN_2026_11_29.md`. These are current-run hashes,
not claims about the original file bytes.

| Artifact | SHA-256 | Bytes |
|---|---|---:|
| `/tmp/opencode/wave04_e/upgrade_plan.json` | `cee3516a4cfad4acb411807ec8162042dd967b31ad0d694512730b6836567c74` | 58,680 |
| `/tmp/opencode/wave04_e/upgrade_plan.md` | `3e98a8b2bad381c324c9ec0eeb6422e67cb616cf7e6dffd894a4caad88b9849f` | 15,850 |
| `/tmp/opencode/wave04_e/SHA256SUMS_wave04_e.txt` | `3c3d3f8499b56769e18309b00d98b6e2d98ebc95cf18991530ee95e7a713b090` | 267 |
| `/tmp/opencode/wave04_e/provenance_wave04_e.json` | `25091ab15d2820c73387ffc5195af40f4e151a8073b22c271051a23565d8eef4` | 6,461 |
| `/tmp/opencode/wave04_e/provenance_wave04_e.tsv` | `7402635c74dba87372397dff0b9e1444c4d49aac5945b61116022b18650e8619` | 2,842 |
| `/tmp/opencode/wave04_e/integrity_report.md` | `a4fcb741b23680896d30f64886c1f972f0a63f72a0000fad682f1abaa126c82e` | 4,636 |
| `/tmp/opencode/wave04_e/sha256sum_check_wave04_e.txt` | `ee2da9eed12f8a1227c678b2e73fa9e1ed69f30ace9e484f8dc960dc37c6d44e` | 547 |
| `/tmp/opencode/wave04_e/head_tree_sbom.cdx.json` | `a5ae223f6f7244c4a5bb62eecd8979aeaa4455d5817af4e5f37f83df74b91535` | 4,372,950 |

The generated checksum manifest covers exactly
`provenance_wave04_e.json`, `provenance_wave04_e.tsv`, and
`integrity_report.md`. It intentionally excludes the protected repository
files so that local verification cannot be disturbed by concurrent edits.

## 4. Wave 03 evidence hashes and SBOM provenance

The regenerated integrity run hashed the 5 files currently present in
`/tmp/opencode/wave03_deps/`; the other 38 Wave 03 evidence files were destroyed
by the host restart and are **not** represented or claimed.

| Path | SHA-256 |
|---|---|
| `/tmp/opencode/wave03_deps/alerts_all.json` | `8a811e33ee75d906f4fd754a97910a48951d65905f6d738e39ee857659d69c6e` |
| `/tmp/opencode/wave03_deps/OPEN_ALERTS_MATRIX.tsv` (reconstructed) | `2766941d3847316313521360177afe2f9bfb670ae27014f53459a4c12b050edd` |
| `/tmp/opencode/wave03_deps/dependabot_alerts_raw.json` (live re-export) | `4adb3969f830efba255fda3ca5a3c35442e15bfe0d157201342db415457c126c` |

The alert export hash matches the protected Wave 03 evidence manifest exactly.
The matrix hash does not match the lost Wave 03 original; it is explicitly a
reconstructed planning input. No alert was closed, assigned, or modified.

The supplied SBOM for this run was the **fresh HEAD-only archive** SBOM
(`HEAD_ONLY_ARCHIVE_SYFT`, 3,323 components). The Wave 03 Syft SBOM remains
preserved as point-in-time dirty-tree evidence (3,341 components); it was not
used as a current finding source.

## 5. Protected paths recorded read-only

| Path | Git status | SHA-256 |
|---|---|---|
| `.github/dependabot.yml` | `M .github/dependabot.yml` | `e892620c9829b9c4840d1d759f082c270f2ac52327df5d77e078eeffd5843e0c` |
| `backend/pyproject.toml` | `M backend/pyproject.toml` | `fb314fd83f414b25bf13ff523bdd640dc41beb36001cec306aa799a6ea6df3fb` |
| `backend/requirements.txt` | `M backend/requirements.txt` | `3bc4fcb1270f49f68dfbadc159efa1f455882e47f47801b1a01efa0614e8ebdf` |
| `backend/requirements-lock.txt` | `M backend/requirements-lock.txt` | `6aab0584bdcbfdcad8c03ca438c43fd9e3164187887b5bea5d6f550f3b0a90ce` |
| `backend/uv.lock` | `M backend/uv.lock` | `b4539da92cd5370da9726898cf06cc2ee59f8181fd38c43e86de426ce775c00e` |
| `frontend-v3/package.json` | `M frontend-v3/package.json` | `d6ffd04ee0b5784c11220000eda13eebe02a6695315e8f8641eef765805125ed` |
| `frontend-v3/package-lock.json` | `M frontend-v3/package-lock.json` | `75f8d008e50163e234a0137d328f96060186f98a06f4bcaf0568140ffc9dc475` |
| `pyproject.toml` | `M pyproject.toml` | `fc3cab19424bb028dc45cf9f481696ecc12188dc55285cffe723bd21e57051c2` |
| `shared/pyproject.toml` | `M shared/pyproject.toml` | `809f01f2329dc419a1c9899caa8e19a114df75bc2208515450bb843e37e0304f` |

These hashes match the Wave 03 point-in-time dependency evidence for the same
paths. They were read, never written, by this workstream.

## 6. Checksum verification result

`sha256sum -c SHA256SUMS_wave04_e.txt` exited `0` with:

```text
provenance_wave04_e.json: OK
provenance_wave04_e.tsv: OK
integrity_report.md: OK
```

The integrity generator's internal two-pass check also exited `0` on attempt 2
and remained stable after the final rewrite. The check log is
`/tmp/opencode/wave04_e/sha256sum_check_wave04_e.txt`.

## 7. Status ownership comparison

The original baseline/intermediate status captures were destroyed by the host
restart. The regenerated final capture
`/tmp/opencode/wave04_integration/git_status_all_current.txt` contains 1038
entries; it is a point-in-time observation only and is **not** compared to a
lost baseline. No ownership claim is made from a before/after diff in this
regenerated run. The six paths owned by this workstream remain exactly:

1. `scripts/dependency_upgrade_plan_wave04.py`
2. `scripts/artifact_integrity_wave04.py`
3. `scripts/tests/test_dependency_upgrade_plan_wave04.py`
4. `scripts/tests/test_artifact_integrity_wave04.py`
5. `docs/governance/WAVE04_E_DEPENDENCY_UPGRADE_PLAN_2026_11_29.md`
6. `docs/governance/WAVE04_E_ARTIFACT_INTEGRITY_EVIDENCE_2026_11_29.md`

All other status entries are pre-existing or concurrent work from other agents
and were not interpreted as this workstream's changes. Nothing was staged or
committed.

## 8. Residuals and security implications

- GitHub reachability remains disabled for all 381 open alerts; runtime or
  production relevance is `DISABLED_INFERRED_UNVERIFIED`, not demonstrated.
- Alert 607 has no advisory first-patched version; `UNKNOWN` is preserved.
- Trivy and Grype databases were absent in Wave 03 evidence; no fresh
  vulnerability scan was run or claimed. `security-audit/` artifacts are stale.
- The HEAD-only SBOM is a dependency inventory, not a vulnerability verdict.
  No alert was dismissed, assigned, or modified.
- Nine protected dependency paths carry pre-existing dirty work; any future
  upgrade requires path-level ownership, reconciliation, and commit/push
  authority from the named owners.
- Clean lockfile targets remain `CLEAN_BUT_UNASSIGNED_BLOCKED`.
- No SLSA claim, signed attestation, certification, gate award, or production
  approval is made.

## 9. Final disposition

`IMPLEMENTED / TESTED / PARTIALLY VERIFIED / NO GATE AWARDED` — the evidence
generator and tests are implemented and tested; the snapshot is partially
checked from point-in-time exports and a HEAD-only SBOM. No gate was awarded,
no alert state changed, and no dependency file was edited.
