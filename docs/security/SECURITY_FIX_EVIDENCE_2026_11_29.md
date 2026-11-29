# Security Fix Evidence — 2026-11-29

**Mission:** `GULA-MASTER-EXECUTION-2026-001`
**Repository:** `gula-integration`, isolated branch `execution/gula-master-security-and-parity-20261129`, baseline HEAD `2206654dc713ea2de8c564a3207dfe05fde23549`
**Current worktree HEAD for Wave 03:** `ff194e057e1a63d803ee36fc155b1c4d99912d2b`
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

## 5. Wave 03 continuation — MUSTACHE completion, SSRF gap closure, finding register

This section is the current state of the work. Historical counts in sections 1–4 are retained for audit continuity and are superseded by the commands and results below.

### 5.1 Exact files changed in this continuation

| File | Change |
|---|---|
| `backend/app/national/notification_platform/application/service.py` | Added `_escape_mustache_data()` and `_force_mustache_escaped_source()`; MUSTACHE `EMAIL`/`IN_APP` data is HTML-escaped once for `{{...}}`, `{{{...}}}` and `{{&...}}`, including quote escaping for attributes. Non-HTML channels keep the pre-existing chevron behavior. Independent-review follow-up added `_plain_str()` so `__str__()` returning `Markup` cannot preserve a safe-markup wrapper through the `|safe` no-op, the `__html__` unmark helper, or the MUSTACHE leaf escape. |
| `backend/tests/test_national_notification_platform.py` | Added 25 regressions: Jinja2 SSTI expression variants, subject-template sandboxing, single-step dunder behavior, HTML attribute injection, nested `Markup`, all three MUSTACHE interpolation forms, subject safety, attribute injection, nested data/sections, unchanged plain-text channel semantics, `str`-returning-`Markup` bypass probes, and pinned custom-delimiter/partial display-corruption behavior. No existing test was skipped, filtered, weakened, or deleted. |
| `backend/app/control_plane/registry/health.py` | Independent-review follow-up added `_ascii_host()` and `_ascii_host_header()`; the `Host` header now uses IDNA ASCII/punycode while preserving explicit ports and IPv6 brackets, and SNI reuses the same helper. Pinning, timeouts, byte cap, and redirect/proxy behavior are unchanged. |
| `backend/tests/test_control_plane_health_ssrf_guard.py` | Added 13 regressions for adversarial resolver answers (malformed/empty), IPv6-mapped metadata answers, additional numeric IPv4 spellings, IDN SNI/Host handling, connection-phase timeouts, the exact 64 KiB acceptance boundary, and no client construction for a disallowed endpoint. Independent-review follow-up updated the IDN assertion to require an ASCII `Host`, added real `httpx.Request` construction checks (including a negative Unicode control), an explicit-port IDN case, and an IPv6 bracket/port case. |
| `docs/security/SECURITY_FINDING_REGISTER_2026_11_29.md` | New read-only application-security finding register with severity, exploitability, component, remediation status, regression evidence, residual risk, and exact blocked-fix locations. No disposition changed after independent review, so this file was not edited in the follow-up. |

No other file was changed by this continuation. The repository already contained a large pre-existing dirty/untracked set; none of it was staged, reset, cleaned, overwritten, committed, or otherwise touched.

### 5.2 Static taint trace and trust boundary

Executed static trace commands (all local, no network):

```bash
git grep -nE "subject_template|body_template|template_engine" -- backend/app/national/notification_platform/api/routes.py backend/app/national/notification_platform/application/service.py
git grep -nE "chevron.render|from_string|__html__|_escape_mustache_data|_force_mustache_escaped_source|_plain_str" -- backend/app/national/notification_platform/application/service.py backend/app/national/notification_platform/application/interfaces.py
git grep -nE "getaddrinfo|validate_health_endpoint|sni_hostname|_ascii_host_header|Host|follow_redirects|aiter_raw|_MAX_RESPONSE_BYTES|Timeout\(" -- backend/app/control_plane/registry/health.py backend/tests/test_control_plane_health_ssrf_guard.py
```

All three commands returned matches with exit 0. Trace result:

- Template source enters only through `backend/app/national/notification_platform/api/routes.py:40-43,297-300,353-354`; the router requires `system:admin`. The render endpoint at `routes.py:381-383` supplies caller data and channel but not template source. Template source is therefore trusted configuration; template data is untrusted.
- Jinja2 sinks are `backend/app/national/notification_platform/application/service.py:357-358` (`from_string`). MUSTACHE sinks are `service.py:370-371` (`chevron.render`). No adapter in `backend/app/national/notification_platform/application/interfaces.py` performs a second template render; Webhook posts JSON, Telegram forwards a rendered string, and the remaining adapters log/stub.
- Escaping helpers are at `service.py:101-156`; exact-`str` coercion is centralized in `_plain_str()` at `101-110`, and untrusted `__html__` marking is stripped at `158-167`.
- SSRF validation and sink are at `backend/app/control_plane/registry/health.py:109-205,208-272,306-350`; the ASCII `Host` helper is at `208-233`, and the tests fake both DNS and HTTP and fail on any unexpected `getaddrinfo`.

Additional negative check:

```bash
git grep -nE "pickle\.(load|loads)|yaml\.load\(|marshal\.loads?|os\.system\(|shell\s*=\s*True" -- backend/app
```

Exit 1 with no output: no unsafe deserialization or shell-command construction pattern was found in `backend/app`. This is a static check, not an exhaustive proof.

### 5.3 Template escaping policy and verification

Policy implemented and pinned by tests:

| Surface | Policy |
|---|---|
| Jinja2 `EMAIL`/`IN_APP` body | `SandboxedEnvironment` plus `select_autoescape(default_for_string=True)`; `safe` is replaced by an exact-`str` no-op; nested `__html__` wrappers in dict/list/tuple data are stripped, and a `__str__()` returning `Markup` is coerced to a plain `str` before escaping. |
| Jinja2 all other bodies | `select_autoescape(default_for_string=False)`; literal text policy retained for clinical/legal channels. |
| Jinja2 subjects on every channel | Plain text (`default_for_string=False`) so legitimate `A & B` is not entity-corrupted; source expressions are still sandboxed. |
| MUSTACHE `EMAIL`/`IN_APP` subject and body | Data leaves are escaped with `html.escape(..., quote=True)`, then every plain variable tag is rewritten to chevron's raw form so `{{x}}`, `{{{x}}}` and `{{&x}}` each escape exactly once. Quotes are escaped to prevent attribute breakout. |
| MUSTACHE all other channels | Pre-existing chevron semantics retained: `{{x}}` escapes `<`, `>`, `&`; `{{{x}}}` and `{{&x}}` remain raw. This avoids an unapproved clinical/legal rendering change. |

Custom-filter inventory: the only registered override is `safe` for HTML-capable Jinja bodies (`service.py:171-177`). No other custom filter is installed in the owned service. Chevron has no configurable escape callback in the installed runtime, which is why data pre-escaping plus source rewriting is used.

Verified behaviors include malicious template-expression probes from data (`__class__.__mro__`, `cycler.__init__.__globals__`, `__init__.__globals__`) raising `TemplateRenderError`; single-step dunder lookups rendering empty rather than leaking an object; quote-bearing attribute payloads staying inside quoted attributes; nested `Markup` being escaped; objects with `__html__` plus `__str__()` returning `Markup` being escaped; the `|safe` no-op coercing a `Markup`-returning `__str__()` to plain text; MUSTACHE triple/ampersand forms being escaped on HTML channels; and all non-HTML channels retaining their prior raw-tag behavior.

Residual template limits: template source remains executable configuration for an authorized admin; data already containing HTML entities is double-escaped on HTML channels; subjects for HTML-capable channels display escaped entities as text rather than raw characters; arbitrary custom objects with `__html__` outside dict/list/tuple are not exhaustively stripped; downstream email-client rendering is not certified. Custom MUSTACHE delimiters and partials are not rewritten by design. Regression tests now pin that plain tags in those constructs are escaped twice (display corruption) and that chevron's non-standard `<%{x}%>` form is empty, while raw tags in partials receive the normal single pre-escape. These are **display-corruption residuals only**: the unescaped payload never appears in output, so there is no unescaped-output bypass. No clinical/legal rendering policy was changed to address them.

### 5.4 SSRF verification and exact boundary

The existing guard already validates the allow-list, loopback opt-in, scheme/port, resolver addresses (including every returned address), numeric IPv4 spellings, IPv6-embedded IPv4, pins the connection to the first validated IP, disables redirects and proxy environment trust, sets 2 s connect/read/write/pool timeouts, and caps raw buffered bytes at 64 KiB with 4 KiB chunks. Independent review found one real defect in the request builder: a raw Unicode IDN in the `Host` header is rejected by real httpx 0.28.1 with `UnicodeEncodeError`. The owned fix now emits IDNA ASCII/punycode in `Host` while preserving explicit ports and IPv6 brackets; SNI uses the same helper. No pinning, timeout, byte-cap, redirect, or loopback behavior was changed.

Tests were added only for verified gaps: malformed and empty resolver answers, IPv6-mapped metadata answers, `127.000.000.001` and `0x7f.1` numeric spellings, IDN SNI/Host behavior, `ConnectTimeout`/`WriteTimeout`/`PoolTimeout` at connection time, the exact 64 KiB acceptance boundary, and no `AsyncClient` construction for disallowed endpoints. The follow-up requires an ASCII `Host` in the IDN case, constructs a real `httpx.Request` from the generated headers/extensions, includes a negative control showing the raw Unicode `Host` is not wire-encodable, and covers an IDN with an explicit port plus a non-canonical IPv6 literal with brackets and an explicit port. Prior coverage for 302 no-follow, port restrictions, rotating DNS answers between validation and connect, gzip rejection, and oversized bodies remains intact.

Boundary statement: this work verifies **application-level** second-lookup/rebinding prevention by connecting to the validated IP literal. It does **not** claim kernel-level DNS-rebinding prevention.

Residual SSRF risks: the resolver answer is trusted at validation time (compromised resolver/hosts file is out of scope); TLS hostname verification relies on httpcore honoring `sni_hostname` and otherwise fails closed; only the first validated address is used with no fallback; `trust_env=False` intentionally ignores proxy and CA environment settings; compressed responses are rejected rather than decompressed under the cap; loopback HTTP remains allowed for literal loopback hosts and other loopback targets require an explicit opt-in; no global cross-request concurrency bound was proven.

### 5.5 Commands and results

```bash
PYTHONPATH=. /home/samertts/.cache/gula-int-py312/bin/python -m pytest \
  backend/tests/test_national_notification_platform.py \
  backend/tests/test_control_plane_health_ssrf_guard.py -q
```

Result: **172 passed, 1 warning in 35.52s, exit 0**. The sole warning is the pre-existing `StarletteDeprecationWarning` from `fastapi/testclient.py`. Module counts are 109 notification tests and 63 health tests; the combined baseline earlier in this work was 134 tests (84 + 50), so 38 tests were added (25 notification, 13 health) without removing any.

```bash
/home/samertts/.cache/gula-int-py312/bin/python -m ruff check \
  backend/app/national/notification_platform/application/service.py \
  backend/tests/test_national_notification_platform.py \
  backend/app/control_plane/registry/health.py \
  backend/tests/test_control_plane_health_ssrf_guard.py
```

Result: **exit 1**, three findings: `E402 service.py:667`, `I001 test_national_notification_platform.py:1`, `SIM114 test_national_notification_platform.py:69`. All three are pre-existing. Baseline comparison used `git show HEAD:<path> | ruff check --stdin-filename <path> -` for the same four files and returned the same three classes of finding (`E402 service.py:605`, `I001`, `SIM114`), with both health files clean. The line shift is caused by the added helpers/tests. An initially introduced `RUF059` in the new Host helper was fixed (`_host_part` unused) and is absent from the final result; no pre-existing finding was changed.

```bash
bandit backend/app/national/notification_platform/application/service.py \
  backend/app/control_plane/registry/health.py -ll -q
```

Result: **exit 0, no output** (no Bandit findings at or above the selected level).

```bash
git diff --check
```

Result: **exit 0, no output**.

Additional environment check already performed once: `command -v codeql || true` produced no path. CodeQL was **not** executed; no result from CodeQL is claimed.

Application-security findings are recorded separately in `docs/security/SECURITY_FINDING_REGISTER_2026_11_29.md`. They are read-only, remain open, and are not fixed by this Wave because the affected files are outside the authorized edit set.

### 5.6 Independent-review disposition — VERIFIED WITH RESIDUALS

The follow-up review raised three defects. All were addressed inside the six owned paths; no gate award, commit, or external action was made.

- **MEDIUM — IDN `Host` header (fixed).** `health.py` no longer sends `target.netloc` verbatim. `_ascii_host_header()` emits the IDNA ASCII/punycode host, preserving an explicit port and IPv6 brackets; `_ascii_host()` is reused for `sni_hostname`. The IDN test now asserts `Host: xn--sant-epa.example`, builds a real `httpx.Request` from the generated headers/extensions, and a negative control proves the raw Unicode header raises `UnicodeEncodeError` in httpx 0.28.1. Explicit-port IDN and non-canonical IPv6 bracket/port cases are also pinned. No-client-construction, loopback pinning, redirect, timeout, and 64 KiB behavior tests remain intact and passing.
- **LOW–MEDIUM — `str()` returning `Markup` (fixed).** `_plain_str()` now returns an exact built-in `str` via `str.__str__` when `__str__()` returns a `str` subclass. It is used by the `|safe` neutralizer, the `__html__` unmarker, and the MUSTACHE leaf escaper. Regressions cover both `{{ msg }}` with an object having `__html__` plus a `Markup`-returning `__str__()` and `{{ msg|safe }}` with a `Markup`-returning `__str__()`. A synthetic local probe confirmed the old path preserved `Markup` while the new path returns `str`.
- **LOW — custom delimiters and partials (residual accepted, pinned).** Option (b) from the review was taken: no new escaping policy was invented. Two regressions pin the exact current output: custom-delimiter plain tags and plain tags inside partials are escaped twice (display corruption), chevron's non-standard `<%{x}%>` form is empty, and raw tags inside partials are escaped once. Every form keeps the payload inert; there is no unescaped-output bypass. Evidence above states this explicitly so the residual cannot be read as a safety fix.

Disposition: **VERIFIED WITH RESIDUALS**. The finding register's dispositions did not change (all six findings remain `OPEN / NOT FIXED`, blocked by file ownership), so that file was not edited in the follow-up.

## 6. Scope limits

- These changes are engineering-security evidence only.
- They do not close D-020, SEC-002/003/004/010/011/012/013, B-005, B-006, or G-08…G-12.
- They do not prove production configuration, DNS-rebinding resistance at the network layer, email-client rendering safety for every client, tenant isolation, clinical workflow safety, or release readiness.
- Sections 1/1a address data-level SSTI, subject autoescape, `|safe` bypass and all JINJA2 notification channels. Template source remains trusted configuration. MUSTACHE HTML-capable channels are remediated in section 5; non-HTML channels intentionally retain chevron's raw `{{{...}}}`/`{{&...}}` semantics to avoid an unapproved clinical/legal rendering change. Custom-delimiter/partial plain tags remain a display-corruption residual (double escaping), with regressions proving no unescaped-output bypass.
- The original 16-test SSRF guard did not remediate DNS rebinding, private-IP resolution, port restrictions or response-size caps; those items are addressed in sections 2a and 4. Section 5 adds verified gap coverage and the IDNA `Host` fix. Remaining SSRF limits are resolver trust, application-level-only rebinding prevention, `sni_hostname` transport reliance, single-address selection, ignored proxy/CA environment settings, compressed-response rejection, loopback HTTP policy, and an unproven global concurrency bound.
- Historical 16/48/84/50/134/165-test counts above are not current. The latest combined environment-independent regression is section 5.5: **172 passed, 1 warning, exit 0**. The ledger is not edited by this work.
- Independent-review disposition is in section 5.6 (`VERIFIED WITH RESIDUALS`). No gate award was made; the ledger is not edited by this work.
