# Security Fix Evidence — 2026-11-29

**Mission:** `GULA-MASTER-EXECUTION-2026-001`
**Repository:** `gula-integration`, isolated branch `execution/gula-master-security-and-parity-20261129`, baseline HEAD `2206654dc713ea2de8c564a3207dfe05fde23549`
**Release posture:** `HOLD`; no gate closure, no `PRODUCTION READY`, no certification award.

This report records source-level engineering-security remediations performed under the owner's 2026-11-29 mandate. The source-level tests are local and synthetic: no network connection, deployment, secret, production system, or external integration was used. One historical combined regression run used a disposable local PostgreSQL test database; that dependency is recorded explicitly in section 2 and is not part of the source-level remediations.

## 1. Jinja2 body autoescape

### Change

| File | Change |
|---|---|
| `backend/app/national/notification_platform/application/service.py` | Added `_HTML_BODY_CHANNELS`, `_jinja_autoescape_for_body`, and replaced bare `Template(...)` rendering with Jinja `Environment(...).from_string(...)` instances configured through `select_autoescape`. Subjects stay plain text via `default_for_string=False`; bodies for `EMAIL` and `IN_APP` use `default_for_string=True`; all other channels remain literal. |
| `backend/tests/test_national_notification_platform.py` | Added `test_render_jinja2_escapes_html_channel_body_data`, `test_render_jinja2_escapes_in_app_body_data`, and `test_render_jinja2_keeps_plain_text_body_data_literal`. |

### Narrow risk addressed

The previous code rendered attacker-influenced template data with Jinja2's default `autoescape=False`, allowing markup/script injection into HTML-capable notification bodies. The fix escapes interpolated data in `EMAIL` and `IN_APP` bodies, preserving literal `&`, `<`, and `>` in SMS/push/plain-text channels.

This initial change was a **partial hardening**, not a complete template-security remediation. It was subsequently broadened in section 1a below.

### Evidence

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_national_notification_platform.py -q
```

Result: **56 passed, 1 warning in 36.88s, exit 0**. The warning is the pre-existing `StarletteDeprecationWarning`.

After independent review, the environments were reworked from an explicit `autoescape=False` / variable flag to `select_autoescape(default_for_string=...)` so the plain-text policy remains explicit without a literal insecure flag. Rerun result: **56 passed, 1 warning in 36.88s**. Bandit output for the modified service file is empty (`B701` findings cleared); command: `bandit backend/app/national/notification_platform/application/service.py -ll -f json --quiet`.

Ruff on the two files reports only pre-existing findings on untouched lines (`E402` at `service.py:558`, `I001` import block, `SIM114` in the test helper). No test was skipped, filtered, weakened, or deleted.

### Independent review disposition

An independent read-only reviewer confirmed that the new escaping tests are meaningful, MUSTACHE/subject/plain-text/invalid-template behavior is unchanged, and no new Ruff findings were introduced. Verdict: **PARTIALLY VERIFIED — not independently verified for complete engineering-security remediation, no gate award**. Open items recorded by the reviewer:

- Template-source injection/SSTI remains because template strings are still compiled with `Environment.from_string`.
- The reviewer's explicit `autoescape=False` scanner finding was addressed after review by switching to `select_autoescape(default_for_string=False)`; Bandit B701 no longer reports the file. The behavior remains intentionally literal for subjects, so scanner clearance does not mean subject escaping was added.
- `TELEGRAM`, `WEBSOCKET`, and downstream `WEBHOOK` rendering are not covered; `IN_APP` escaping may render as literal entities in the current plain-text UI.
- Tests do not cover `|safe`, `|e`, static template markup, SSTI payloads, or an end-to-end adapter path.
- No CodeQL rescan was executed.

These residual items require product/security decisions and are not silently closed by this change.

### 1a. Broadened template-security hardening

The residuals above were addressed in the same two owned files, with no dependency and no external API change:

| Residual | Remediation |
|---|---|
| Template-source injection / SSTI from data | `SandboxedEnvironment` replaces `Environment`; nested `__html__` wrappers in data are converted to plain text before HTML rendering. Tests cover `__class__`/globals traversal probes in data. |
| Per-channel coverage | `_BODY_AUTOESCAPE_POLICY` explicitly covers all 10 `NotificationChannel` values; unknown channels raise `TemplateRenderError` instead of rendering unescaped. All channels are exercised by parametrized tests. |
| `|safe` bypass | For HTML-capable bodies, the `safe` filter is replaced with a no-op returning plain `str`, so autoescape still escapes the result. Plain-text channels retain native `|safe` behavior. |
| Email subject | Subjects render through a plain-text sandbox on every channel, so markup is not entity-corrupted while template-source expressions still evaluate. |
| MUSTACHE | Branch untouched; a regression test pins its existing escaping behavior. |

Template source remains trusted platform configuration, not untrusted data; that boundary is documented in code. Evidence:

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_national_notification_platform.py -q
/home/samertts/.cache/gula-int-py312/bin/python -m ruff check backend/app/national/notification_platform/application/service.py backend/tests/test_national_notification_platform.py
bandit backend/app/national/notification_platform/application/service.py -ll -q
```

Results: **84 passed, 1 warning in 36.16s, exit 0** (28 new tests, no skip/xfail); Ruff exit 1 with the same 3 pre-existing findings (`E402 service.py:605`, `I001 test.py:1`, `SIM114 test.py:69`) and none on changed logic; Bandit exit 0, B701 clean.

Residual limits: an attacker able to write template source can still use public template features; nested `__html__` wrappers inside arbitrary non-container objects are not stripped; no CodeQL CLI is available locally (`command -v codeql` empty), so no CodeQL rescan was executed. No gate is awarded.

## 2. Control-plane health SSRF guard

### Change

| File | Change |
|---|---|
| `backend/app/control_plane/registry/health.py` | Added `validate_health_endpoint()` requiring http(s), a hostname, no credentials/fragment, loopback-or-configured allow-list host, and HTTPS for non-loopback hosts. `check_component()` now validates before any request and passes `follow_redirects=False`. |
| `backend/tests/test_control_plane_health_ssrf_guard.py` | Added 16 synthetic tests with a faked `httpx.AsyncClient`; covers loopback/IPv6 and configured-host acceptance, nine unsafe target classes, fail-closed default allow-list, allowlisted-host plain-HTTP rejection, explicit no-redirect fetch, and proof that disallowed metadata endpoints issue no request. |

### Risk addressed

`GOVERNANCE/SECURITY_REVIEW_REPORT.md:434,560` records the health-aggregator fetch as a latent critical SSRF with an open allow-list recommendation. The fix prevents requests to cloud metadata, internal addresses, and arbitrary registered hosts unless explicitly configured.

Configuration: `GULA_CONTROL_PLANE_HEALTH_ALLOWED_HOSTS` (comma-separated hostnames). Loopback HTTP remains allowed for local component checks; non-loopback hosts require HTTPS.

### Evidence

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_control_plane_health_ssrf_guard.py -q
```

Result: **16 passed, 1 warning in 1.42s, exit 0**.

```bash
/home/samertts/.cache/gula-int-py312/bin/python -m ruff check backend/app/control_plane/registry/health.py backend/tests/test_control_plane_health_ssrf_guard.py
```

Result: **All checks passed!**

### Independent review disposition

An independent read-only reviewer confirmed the guard is **INDEPENDENTLY VERIFIED for engineering-security scope only**: the caller-directed health-endpoint SSRF sink is guarded at the fetch site, fails closed by default, disables redirects, is covered by meaningful synthetic non-network tests, and introduces no reachable network path or regression. No release gate, certification, or production-readiness claim was awarded.

Open residuals recorded by the reviewer and not closed by this change:

- No IP-range/DNS rebinding or allowlisted-host-to-private-IP detection.
- Loopback HTTP, arbitrary ports and arbitrary paths remain permitted.
- No response-size cap or concurrency bound.
- Full `docs/goc/05_SECURITY_AND_GOVERNANCE.md:70-80` P0-4 control set and F-03 alignment remain incomplete.
- Some edge tests were added after review; reviewer-identified items such as a fake 302 second-call assertion remain future work.

### 2a. Deepened SSRF guard — root-cause continuation

The residuals above were subsequently remediated in the same two owned files. The public API `validate_health_endpoint(url) -> str` and `HealthAggregator.check_component(name)` are unchanged; no dependency was added.

| Residual | Remediation |
|---|---|
| DNS/private-IP resolution and rebinding | Stdlib `getaddrinfo` validation rejects any private, loopback, link-local, multicast, reserved, unspecified, CGNAT or non-global answer. Numeric IPv4 spellings (decimal/hex/octal/shorthand) and IPv4 embedded in IPv6 mapped/6to4/compatible forms are canonicalized and checked. Requests connect to the validated IP literal with the original hostname preserved in `Host` and `sni_hostname`, so no second lookup occurs at connect time. |
| Arbitrary ports | Non-loopback targets are limited to ports 80/443; credentials, userinfo, fragments and non-HTTP(S) schemes remain rejected. |
| Response size / resources | Response bodies are streamed with a 64 KiB cap; 2 s connect/read/write/pool timeouts, one connection and no keep-alive are enforced. Oversized bodies, invalid JSON and timeouts fail closed. |
| Redirects | Redirects remain disabled at client and request level; a regression test asserts exactly one request for a 302 response. |
| Loopback policy | The pre-existing literal loopback hosts remain usable but must resolve to loopback. Other loopback targets require the explicit `GULA_CONTROL_PLANE_HEALTH_ALLOW_LOOPBACK` opt-in (fail closed by default). |

Environment variables: `GULA_CONTROL_PLANE_HEALTH_ALLOWED_HOSTS` (existing allow-list) and `GULA_CONTROL_PLANE_HEALTH_ALLOW_LOOPBACK` (new opt-in).

Evidence (executed in this worktree, exit codes shown):

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_control_plane_health_ssrf_guard.py -q
/home/samertts/.cache/gula-int-py312/bin/python -m ruff check backend/app/control_plane/registry/health.py backend/tests/test_control_plane_health_ssrf_guard.py
bandit backend/app/control_plane/registry/health.py -ll -q
```

Results: **48 passed, 1 warning in 0.31s, exit 0**; Ruff `All checks passed!`, exit 0; Bandit exit 0 with no findings. An autouse fixture fails on any unexpected `socket.getaddrinfo` call and `httpx.AsyncClient` is fully faked, so no test opens a network connection.

Residual limits: the guard trusts the resolver answer validated at configuration time (a compromised resolver/hosts file is out of scope); TLS hostname verification relies on httpcore honoring `sni_hostname` and otherwise fails closed; only the first validated address is used, with no fallback to an unvalidated address; `trust_env=False` ignores proxy/CA environment settings. Documentation outside this evidence file and the two owned source files was not changed. No release gate is awarded.

### Combined regression run (historical baseline)

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest \
  backend/tests/test_control_plane_health_ssrf_guard.py \
  backend/tests/test_national_notification_platform.py \
  backend/tests/test_parity_fk_core_classification_matrix.py \
  backend/tests/test_parity_audit_core.py \
  backend/tests/test_parity_fk_classifications.py \
  backend/tests/test_parity_audit_subprocess.py -q
```

Historical result with the disposable local test database available: **122 passed, 1 warning in 39.56s, exit 0**.

After a server restart removed that disposable database, the same command failed only at `backend/tests/test_parity_audit_subprocess.py::test_parity_audit_subprocess_smoke` with `psycopg.OperationalError: connection refused` for `127.0.0.1:55434`. This is an environment dependency of that pre-existing test, not a code regression. No test was skipped, filtered, weakened, or deleted. The environment-independent subset was rerun:

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest \
  backend/tests/test_control_plane_health_ssrf_guard.py \
  backend/tests/test_national_notification_platform.py \
  backend/tests/test_parity_fk_core_classification_matrix.py \
  backend/tests/test_parity_audit_core.py \
  backend/tests/test_parity_fk_classifications.py -q
```

Result: **121 passed, 1 warning in 35.65s, exit 0**. The DB-dependent subprocess smoke test is recorded as `NOT REPRODUCIBLE IN CURRENT ENVIRONMENT` and must be rerun with an authorized disposable test database before any release-gate use.

## 3. Invoice temporary-file hardening

The invoice PDF path was changed to use an exclusive `0600` `NamedTemporaryFile` with a sanitized prefix. Independent review found three residuals: no explicit output directory, no adversarial symlink test, and no cleanup contract.

| Residual | Remediation |
|---|---|
| Implicit temp directory | Added an additive keyword-only `directory: str | None = None`; the caller passes an explicit directory and `NamedTemporaryFile(dir=directory)` is used. No global `tempfile.tempdir` mutation is required. |
| Symlink/collision race | Regression test forces a pre-existing symlink at the first candidate name and verifies `O_EXCL` refuses to follow it; generation falls through to the next candidate and the symlink target is unchanged. |
| Non-string ID | `invoice_id` must be `str`; anything else raises `TypeError` instead of being coerced. |
| Cleanup policy | Docstring records that the caller owns the returned path and must unlink it; `delete=False` is required because the path is returned. Test verifies caller unlink works. |

Evidence: `PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_insurance_invoice_pdf_temp_security.py -q` → **8 passed, 1 warning in 0.22s, exit 0**; Ruff exit 0; Bandit exit 0 on both changed files.

## 4. Bounded health response reading

Independent review found that `aiter_bytes()` decodes compression before yielding a chunk, so a small compressed response could allocate far more than the 64 KiB cap before the cap was checked. The guard now requests `Accept-Encoding: identity`, reads with `aiter_raw(chunk_size=4096)`, and applies the 64 KiB cap to buffered raw bytes. A server that ignores the header produces invalid JSON and fails closed.

Evidence: `PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/test_control_plane_health_ssrf_guard.py -q` → **50 passed, 1 warning in 0.24s, exit 0**; Ruff exit 0; Bandit exit 0. New tests assert the 4096-byte raw chunk size and gzip rejection.

## 5. Scope limits

- These changes are engineering-security evidence only.
- They do not close D-020, SEC-002/003/004/010/011/012/013, B-005, B-006, or G-08…G-12.
- They do not prove production configuration, DNS-rebinding resistance at the network layer, email-client rendering safety for every client, tenant isolation, clinical workflow safety, or release readiness.
- Sections 1/1a address data-level SSTI, subject autoescape, `|safe` bypass and all JINJA2 notification channels. Template source remains trusted configuration; MUSTACHE rendering is unchanged and still permits unescaped `{{{...}}}`/`{{&...}}` data in HTML-capable channels. That policy decision remains open.
- The original 16-test SSRF guard did not remediate DNS rebinding, private-IP resolution, port restrictions or response-size caps; those items are addressed in sections 2a and 4. Remaining SSRF limits are resolver trust, `sni_hostname` transport reliance, single-address selection, ignored proxy/CA environment settings and rejection of compressed responses.
- Historical 16/48-test counts above are not current. The latest combined environment-independent regression is recorded in `docs/governance/GULA_MASTER_EXECUTION_LEDGER.md` section 11.14.
- Independent review status is recorded in `docs/governance/GULA_MASTER_EXECUTION_LEDGER.md`.
