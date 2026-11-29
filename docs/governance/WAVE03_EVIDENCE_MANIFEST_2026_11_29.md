# Wave 03 Evidence Manifest — 2026-11-29

**Mission:** `GULA-MASTER-EXECUTION-2026-001`
**Posture:** `HOLD=TRUE`; `production_ready_items=0`; G1–G12 `NOT PASSED`; `STABLE_V1_0_0=NOT DECLARED`; `PRODUCTION_READY=NOT DECLARED`.
**Purpose:** chain-of-custody index for Wave 03 engineering evidence. This file does not award a gate, certification, production approval or clinical/legal acceptance.

## 1. Repository deliverable checksums

The standard SHA-256 manifest is:

- `docs/governance/WAVE03_DELIVERABLES_SHA256SUMS_2026_11_29.txt`

It covers 35 repository files: the six Wave 03 workstream deliverable sets (33 files), the reconciled master ledger, and this manifest document. The checksum file does not hash itself. Verification command:

```bash
sha256sum -c docs/governance/WAVE03_DELIVERABLES_SHA256SUMS_2026_11_29.txt
```

Expected result: `35` lines `OK`, exit `0`. The final central integration commit cannot record its own commit SHA inside the ledger; live topology must be read with `git rev-parse HEAD`, `git log` and `gh pr view 320`.

## 2. Workstream evidence scope

| Workstream | Repository paths | Raw evidence root |
|---|---|---|
| A — application security | `backend/app/national/notification_platform/application/service.py`, `backend/app/control_plane/registry/health.py`, two test modules, two security documents | `/tmp/opencode/wave03_deps/` contains related provenance; A evidence is embedded in the security documents |
| B — dependency assurance | three `docs/governance/DEPENDENCY_*_2026_11_29.md` files | `/tmp/opencode/wave03_deps/` |
| C — DB drift/parity | `scripts/parity_audit_core.py`, three owned test modules, `docs/pharmacy-platform/DB_DRIFT_006_012_CLOSURE_2026_11_29.md` | `/tmp/opencode/wave03_db/` |
| D — CI/release | three owned workflow files, `docs/governance/CI_RELEASE_ENGINEERING_EVIDENCE_2026_11_29.md` | `/tmp/opencode/wave03_ci/` |
| E — functional slices | `backend/tests/wave03_functional/**`, `docs/integration/WAVE03_FUNCTIONAL_SLICES_2026_11_29.md` | evidence embedded in the functional document |
| F — reliability | `scripts/reliability/wave03_benchmark.py`, `backend/tests/test_wave03_reliability.py`, `docs/engineering/RELIABILITY_WAVE03_EVIDENCE_2026_11_29.md` | `/tmp/opencode/wave03_reliability/` |
| Central integration | `docs/governance/GULA_MASTER_EXECUTION_LEDGER.md`, this manifest, the checksum file | `/tmp/opencode/wave03_integration/` |

Raw `/tmp/opencode/` artifacts are point-in-time evidence for this host. Their hashes are recorded for traceability and are not a claim of permanent remote storage.

## 3. Authoritative raw evidence hashes

| SHA-256 | Path |
|---|---|
| `4adb3969f830efba255fda3ca5a3c35442e15bfe0d157201342db415457c126c` | `/tmp/opencode/wave03_deps/dependabot_alerts_raw.json` |
| `8a811e33ee75d906f4fd754a97910a48951d65905f6d738e39ee857659d69c6e` | `/tmp/opencode/wave03_deps/alerts_all.json` |
| `9777f451ce54f7c9d4b8311c1972c60f4686c3823c5342dab4d35294202edd07` | `/tmp/opencode/wave03_deps/OPEN_ALERTS_MATRIX.tsv` |
| `0236e103d5d79fb9a768238147416f18c9283ee65128be25654762ce4752cdef` | `/tmp/opencode/wave03_deps/CLOSED_ALERTS_RECONCILIATION.tsv` |
| `14a338c1ae8977dc922307d36dca0c3d5cc04494f6cad55a0614e821962bd6e3` | `/tmp/opencode/wave03_deps/advisory_state_checks.jsonl` |
| `3c2a8b57ca389942b64454741a46fb2b20d20b47f45eac1320cb3db32201f1f5` | `/tmp/opencode/wave03_deps/SHA256SUMS_repo.txt` |
| `24cfea645b7a1857893d61a688b265ada920a28edd62389d5b44c0a1dd7850ae` | `/tmp/opencode/wave03_deps/SHA256SUMS_evidence.txt` |
| `5c146b84efecc71b4f35dfc8998203780f2e47838c4f43e6b82d41b5cf5183c5` | `/tmp/opencode/wave03_deps/provenance_repo.tsv` |
| `f9bf15833cd53d8f96e627a9ea0e9a8aa70b714a68c9233a65ee766eb0b861bf` | `/tmp/opencode/wave03_deps/syft_fresh.cdx.json` |
| `7db6e16e5487a65bd0448bbb5b2cf4f18bf80f0bd446e9c684cfb754aec223ab` | `/tmp/opencode/wave03_deps/trivy_fresh_stderr.txt` |
| `c57929b8bddf4cfe1e381c59eb9b8dd44b17668e9bd7400e6696f14099f57554` | `/tmp/opencode/wave03_deps/grype_fresh_stderr.txt` |
| `031d9516b00b96c0f76ef3485b355d28f23492e4b499a38764a1d498e2933a5b` | `/tmp/opencode/wave03_db/final_targeted_pytest.txt` |
| `4d490f8a8d6a263dc15fc92a8f40669ce336b4c10e03aea59fda59df7d385dc9` | `/tmp/opencode/wave03_db/composite_regression_probe.txt` |
| `649e401722d46df6f04aa175cdbc1064f647982a6c94eab1af55ede2f6e3d649` | `/tmp/opencode/wave03_db/live_inspector_classification.json` |
| `9fa83542478f2a8e89522ec54082ac2b5e5cf13a01f8e863e0385444b551aa52` | `/tmp/opencode/wave03_db/head_source_upgrade_0023.txt` |
| `2967ea186492c6970ec6368e969e5b937aeae8b1e30a8ab0e542649866608a0e` | `/tmp/opencode/wave03_db/worktree_upgrade_0023.txt` |
| `52f81b758af5b6b3b669c8aacd42053230cccc9f1e04dcee90ef6e321c176914` | `/tmp/opencode/wave03_db/worktree_downgrade_0022.txt` |
| `20320fce4d06631733a59986d40b2891efe7c693f913e5dbc552e939ad1522bb` | `/tmp/opencode/wave03_db/worktree_reupgrade_0023.txt` |
| `1ec7087befcfed22abcec8d15abb50a59edc76eeab33eac56e1c1d8b43253fec` | `/tmp/opencode/wave03_db/cleanup.txt` |
| `4b9d36d47b6675f783f7bf53db148e95c7415e5571adfa2dd08584cb2b5f01ff` | `/tmp/opencode/wave03_ci/chaos-results.xml` |
| `47ed58d610a9ce46c8e38c6eb36c27d267296ba405fdb85373577afb355bd305` | `/tmp/opencode/wave03_ci/chaos_dr_exact.log` |
| `068170be0ea61d6b875d0b984a542a27f3dbafeb011918527fc106665c336db3` | `/tmp/opencode/wave03_ci/perf.log` |
| `9f14ed85bd82361e2b800ecd9ad2ef57215124a0ea1123780da0b893e7be5cbe` | `/tmp/opencode/wave03_ci/auto.log` |
| `7828fac24881372c44afdd0a828dfffc134933e37490be0143b93157f82cec82` | `/tmp/opencode/wave03_ci/release.log` |
| `6da82bec54decffce5b08be31fdb0cb69226ae8e16f360bb3a78d0ebcfb990b3` | `/tmp/opencode/wave03_ci/static.log` |
| `34a72eb240d173b11f331e34f4fd9baacc81abf41fd7935d6b40efcbad6e699e` | `/tmp/opencode/wave03_ci/yaml_final.log` |
| `063a2db8af0f0e78dce2b9e7bdedd88fc8df09ab0e6cc6acc382e5d8bb1a3188` | `/tmp/opencode/wave03_ci/precommit_final.log` |
| `38a18f8dda50ee8e7e480a122089bd6a1a736adeeca57347cfe4071763c14928` | `/tmp/opencode/wave03_ci/gh_runs_all.json` |
| `1500bbf09bcc60d9c6cc9ccac361314680dde43bee0c64d1b26c25379f96c2a3` | `/tmp/opencode/wave03_ci/gh_run_ci_pipeline.json` |
| `97e5f6ab3e13679caa1d834c436775ab49e900fba82a1d4cf4f0d21ba07b4bc9` | `/tmp/opencode/wave03_reliability/wave03_reliability_20261129T100152173227Z_pid186138.json` |
| `5a13d5ee806da114c344e02f2cf7195f871d46456aa02111a42e877a54b206b9` | `/tmp/opencode/wave03_reliability/pytest_wave03_reviewfix_final.log` |
| `8ab107ff3f1436da33c2c160aaf7d5616faa33dd1fb912ef7f0c986f42152af7` | `/tmp/opencode/wave03_reliability/pytest_combined_reliability_reviewfix_final.log` |
| `819c3a02745671ea661bd2eba7398fead98de74ef4fae69d0c54e948f4b8c54d` | `/tmp/opencode/wave03_reliability/benchmark_wave03_corrected_stdout.log` |
| `db1685e841c5ebdc843ec1e0923910b8dd20343af8f7fb0fe4d7b02d332d6a6c` | `/tmp/opencode/wave03_reliability/wave03_reliability_20261129T095226461677Z_pid156408.json` (superseded, preserved) |

## 4. Central integration raw evidence

| SHA-256 | Path | Disposition |
|---|---|---|
| `dce9b58cb842aacf4c93d24c5a8bb3101706ec0707f18cd345fc42fd9a583b4e` | `/tmp/opencode/wave03_integration/preintegration_status.txt` | Pre-integration status capture; preserved for ownership comparison |
| `700e394479407b648438e47aa53d7bb24beaaeca37f40a652c0eec3ad92a81ec` | `/tmp/opencode/wave03_integration/bandit_all_py.log` | Historical pre-fix scan showing the one `B108` finding; superseded |
| `4214a7ce684fb7d1b81945c2502142537fcb8c81278e592875785eed34be9c44` | `/tmp/opencode/wave03_integration/combined_targeted_pytest.log` | Authoritative combined run: `264 passed, 2 skipped, 2 warnings, exit 0` |
| `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | `/tmp/opencode/wave03_integration/bandit_reliability_final.log` | Post-fix Bandit `-ll -q`; empty output, exit `0` |
| `d59ee7e11b9b8ee403ddc1f4b4be7135561f7699bacb726e73b0791bccaeef01` | `/tmp/opencode/wave03_integration/pytest_reliability_combined_final.log` | Post-fix combined reliability: `39 passed, 1 warning, exit 0` |
| `84a22adb20d6e2a53e158f9d4a5e9327c82aaee1c5fa211c0e1002e38730bc30` | `/tmp/opencode/wave03_integration/precommit_wave03_final.log` | Pre-commit after whitespace normalization; all hooks passed |
| `6b00a06b995f434aedf2a4b5a84b06b07d884affc424838875a8a05aadbfa43f` | `/tmp/opencode/wave03_integration/precommit_reliability_fix.log` | Pre-commit after the Bandit `B108` correction; all hooks passed |

## 5. Integrity boundaries

- Repository checksums prove file contents at integration time; they do not prove review approval, gate closure or remote publication.
- External evidence hashes prove point-in-time bytes on this host; they do not make `/tmp` artifacts durable or authoritative outside this session.
- All six workstreams closed `VERIFIED WITH RESIDUALS`; the F lint-only correction closed `VERIFIED`. No reviewer awarded a gate or certification.
- No test was skipped, xfailed, filtered, deselected, deleted or weakened to produce these results. Pre-existing skips and warnings are identified in the ledger.
