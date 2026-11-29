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
