# Wave 04 Workstream A — Application Security Finding Closure (2026-11-29)

**Posture:** `HOLD=TRUE`; this is a partial technical closure record, **not** an
acceptance of complete security remediation and **not** a gate award.
`F-APP-003` and `F-APP-004` remain `PROPOSED / BLOCKED` in production.

## Scope and ownership invariant

This document reconciles `F-APP-001` through `F-APP-006` from
`docs/security/SECURITY_FINDING_REGISTER_2026_11_29.md`. It does not modify that
register and it does not award any gate. The protected register continues to
list all six findings as `OPEN / NOT FIXED`; this document does not overwrite
that authority. Mission status labels (`IMPLEMENTED`, `TESTED`,
`PARTIALLY VERIFIED`, `PROPOSED`, `BLOCKED`, `NOT APPROVED`) describe technical
verification only and must not be read as change-control approval, certification,
or gate status.

Only the clean, explicitly owned files listed below were edited or created. All
pre-existing dirty/tracked/untracked files were left untouched. In particular,
the protected dirty files `backend/app/identity/adaptive_auth/routes.py`,
`backend/app/identity/adaptive_auth/services.py`,
`backend/app/identity/api/router.py`, `backend/app/identity/api/access.py`, and
`backend/app/nhdw/offline.py` were read only. Their SHA-256 values match the
baseline captured before work began.

No file was staged, committed, reset, cleaned, checked out, or discarded.

## Owned paths

### EDIT

- `backend/app/core/legacy_bridge.py`
- `backend/app/services/governance/identity_governance.py`
- `backend/app/identity/lifecycle/routes.py`
- `backend/app/identity/lifecycle/services.py`
- `backend/app/citizen_platform/identity.py`
- `shared/notifications/template.py`
- `shared/notifications/sender.py`
- `backend/app/notifications/service.py`

### NEW

- `backend/app/identity/adaptive_auth/wave04_policy_schemas.py`
- `backend/app/nhdw/wave04_batch_schemas.py`
- `backend/tests/unit/test_wave04_legacy_log_redaction.py`
- `backend/tests/unit/test_wave04_lifecycle_otp.py`
- `backend/tests/unit/test_wave04_adaptive_policy_allowlist.py`
- `backend/tests/unit/test_wave04_nhdw_batch_allowlist.py`
- `backend/tests/unit/test_wave04_emergency_qr.py`
- `backend/tests/notifications/test_wave04_legacy_template_security.py`
- `docs/security/WAVE04_APP_SECURITY_FINDING_CLOSURE_2026_11_29.md`
- `docs/security/WAVE04_APP_SECURITY_PATCH_PROPOSALS_2026_11_29.md`

### BLOCKED (read-only; patch proposals only)

- `backend/app/identity/adaptive_auth/routes.py` — dirty/protected; F-APP-003 wiring pending owner application.
- `backend/app/identity/adaptive_auth/services.py` — dirty/protected; F-APP-003 service wiring pending owner application.
- `backend/app/nhdw/offline.py` — dirty/protected; F-APP-004 wiring pending owner application.
- `backend/app/identity/api/router.py`, `backend/app/identity/api/access.py` — dirty/protected; read-only reuse of authorization dependency.

## Findings

### F-APP-001 — Clinical/PHI values in logs — TESTED

Root cause: decoded analyzer streams and governance registration fields were
passed directly to `logger.info()`; exception text could echo the raw payload.
Exploit path: a log reader or log-shipper consumer obtained clinical values,
names, and health numbers outside the audited clinical record path.

Fix: `legacy_bridge` now logs only metadata (byte length, digest, format, and a
redacted event) and logs only the exception type on failure. Identity governance
registration events are structured, key-redacted JSON built with the canonical
`app.core.privacy.PIIMasker` and `app.health_core.audit_anchor.chain.redact`
helpers. Document numbers stored in history are hashed rather than raw.

Canonical reuse: `PIIMasker`, `redact()`; no canonical helper was modified.
Evidence: `backend/tests/unit/test_wave04_legacy_log_redaction.py` covers raw
clinical streams, email/national-ID redaction, exception-path echo prevention,
all registration variants, history hashing, and cross-service log isolation.
`caplog` assertions prove synthetic PHI/identifiers are absent from logs.
Residual: operators can still see event metadata; log retention policy is out of
scope. No raw clinical value, name, health number, passport, visa, residency, or
national identifier is emitted by the edited paths.

### F-APP-002 — OTP verification proved no possession — TESTED

Root cause: `verify_otp()` set `otp_verified` from only a citizen ID; no code,
expiry, attempt bound, replay state, or actor/tenant binding existed. Routes also
passed the DB session incorrectly and called sync service methods with `await`.
Exploit path: any authorized control-plane caller could mark any known citizen
verified without citizen interaction.

Fix: `send_otp()` issues a 6-digit random code, stores only a salted SHA-256
digest in the canonical `security_store`, and binds it to citizen, actor,
tenant, and purpose with a hashed namespace key. `verify_otp()` enforces code
format, challenge ID, purpose, citizen/actor/tenant/challenge binding, parsed
expiry, attempt limit, send limit, `hmac.compare_digest`, and atomic single-use
consumption via `set_if_absent`. Failures never transition status. Routes now
pass the sync `Session`, require `require_niam_control_plane_authority`, accept
a validated OTP body, and derive actor/tenant from the authenticated actor.
Audit events use canonical `log_action` with metadata only; no OTP is logged.

Canonical reuse: `app.security.redis_client.security_store`,
`app.services.audit_service.log_action`, `hmac.compare_digest`; all read-only.
Evidence: `backend/tests/unit/test_wave04_lifecycle_otp.py` covers valid
issuance/verification, wrong code, expiry across midnight, replay, attempt
limit, send limit, cross-tenant/cross-actor, missing actor scope, malformed
input, and audit metadata without the code.
Residual: in-memory fallback store is not shared across workers unless
`REDIS_URL` is configured; deployment configuration remains out of scope.

### F-APP-003 — Adaptive-auth property injection — PROPOSED / BLOCKED

The standalone strict allowlist validators were implemented and tested in
`backend/app/identity/adaptive_auth/wave04_policy_schemas.py`. They reject
unknown keys, internal/relationship attributes, explicit nulls, wrong types,
and out-of-range values, and support partial updates via `changes()`.

The route/service `setattr` loops remain unchanged because both target files are
dirty and protected. Exact patch proposals are in
`docs/security/WAVE04_APP_SECURITY_PATCH_PROPOSALS_2026_11_29.md`. Wiring is
`BLOCKED` pending the owner applying the proposals. The validators therefore do
not yet reduce production exploitability.

### F-APP-004 — NHDW offline batch property injection — PROPOSED / BLOCKED

Per-entity allowlists and server-managed field derivation were implemented and
tested in `backend/app/nhdw/wave04_batch_schemas.py`. All 13 supported entity
types have explicit allowlists. The validator rejects unknown/cross-entity
fields, relationship and private ORM attributes, server-managed fields,
unknown entity types/actions, and missing upsert data.

`backend/app/nhdw/offline.py` remains untouched because it is dirty and
protected. Exact patch proposals are in the patch-proposals document. No HTTP
wiring was added; the finding remains latent and wiring-`BLOCKED`.

### F-APP-005 — Emergency QR expiry/replay — TESTED

Root cause: `created.replace(hour=created.hour + 24)` always raised for the
default 24-hour expiry, and verification used lexical timestamp comparison with
no single-use state. Exploit path: once issuance was repaired, a valid token
could be replayed until expiry/deactivation.

Fix: `timedelta` arithmetic handles hour/midnight rollover; stored expiry is
parsed with `datetime.fromisoformat`; tokens bind purpose, QR ID, citizen, and
both timestamps; signature/binding/citizen checks precede expiry and replay
checks; single-use consumption uses the canonical `security_store` with
`set_if_absent`; successful verification consumes the QR. All failures return
`valid=False` with a reason and log no identifier or token.

Canonical reuse: `shared.security.hmac.hmac_sign/hmac_verify`,
`app.security.redis_client.security_store`; read-only.
Evidence: `backend/tests/unit/test_wave04_emergency_qr.py` covers crossing
midnight, exact expiry boundary, tampering, cross-citizen binding, replay,
deactivation, malformed tokens, fail-closed logging, and invalid configuration.
Residual: in-memory fallback consumption state is not shared across workers
unless `REDIS_URL` is configured.

### F-APP-006 — Legacy template injection and MIME sniffing — TESTED

Root cause: `str.format(**data)` interpolated untrusted values without escaping,
and `send_email()` chose the HTML subtype from body content (`"<html" in body`).
Exploit path: attacker-influenced patient/test fields could inject markup, and
text containing `<html>` could flip the MIME subtype to active HTML.

Fix: escaping is channel-aware (HTML for email, Markdown syntax escaping for
Telegram, literal plain text for SMS/push/WhatsApp). Template field access is
restricted to simple allowlisted names; attribute traversal and unsafe format
specifiers are rejected. `content_type_for_channel()` and explicit
`content_type` are propagated through `render_template`, `NotificationService`,
`NotificationMessage`, and `NotificationSender`. `MIMEText` no longer sniffs
body content; only `plain` and `html` are accepted.

Canonical reuse: standard-library `html.escape` and `hmac.compare_digest`
patterns already used by the platform; national notification platform files
were not touched.
Evidence: `backend/tests/notifications/test_wave04_legacy_template_security.py`
covers HTML escaping, attribute breakout, literal clinical characters in plain
channels, Markdown escaping, field traversal rejection, MIME subtype behavior
without sniffing, explicit content-type propagation, and structured messages.
Residual: product review is still required for any future built-in template
that intentionally emits markup from trusted template source.

## Verification summary (self-contained evidence)

All commands below were run from the repository root with
`/home/samertts/.cache/gula-int-py312/bin/python` (3.12.13) and
`/home/samertts/.cache/gula-int-py312/bin/ruff` (0.16.10). The original
`/tmp/opencode/wave04_a/` evidence root was destroyed by a host server restart;
the following logs and manifests were regenerated from the current repository
state and are the authoritative evidence for this correction cycle.

| Check | Exact command / log | Exit | Result |
|---|---|---:|---|
| Focused Wave A tests | `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. …python -m pytest backend/tests/notifications/test_wave04_legacy_template_security.py backend/tests/unit/test_wave04_adaptive_policy_allowlist.py backend/tests/unit/test_wave04_emergency_qr.py backend/tests/unit/test_wave04_legacy_log_redaction.py backend/tests/unit/test_wave04_lifecycle_otp.py backend/tests/unit/test_wave04_nhdw_batch_allowlist.py -q -p no:cacheprovider` | `0` | Independently rerun: **81 passed, 1 warning**; warning is the pre-existing Starlette `httpx` deprecation. |
| Ruff | `…/ruff check <16 owned A Python files>` | `0` | `All checks passed!` |
| Central Ruff | `…/ruff check <50 owned Wave 04 Python files>`; log `/tmp/opencode/wave04_integration/ruff_all_owned_final.log` | `0` | `All checks passed!`; SHA-256 `82b3e6a6c090a57601d22943bd23fca9218d1031dbe5a7b754092f9a156b4f18`. |
| Bandit | `bandit -ll -q <50 owned Wave 04 Python files>`; log `/tmp/opencode/wave04_integration/bandit_all_owned_final.log` | `0` | No medium/high findings after the `B108` fixes; SHA-256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` (empty log). |
| Wave A owned-file manifest | `/tmp/opencode/wave04_a/final_owned_sha256.txt` (18 paths) | `0` | Regenerated after the final documentation corrections; all 18 paths `OK`. Its current SHA-256 is recorded in `/tmp/opencode/wave04_integration/evidence_hashes_wave04.txt`. |
| Protected-file manifest | `/tmp/opencode/wave04_a/protected_baseline_sha256.txt` (11 observable paths) | `0` | All 11 paths `OK` after regeneration; protected register and national notification files unchanged. Current SHA-256 is in the central evidence manifest. |
| Combined targeted regression | `/tmp/opencode/wave04_integration/wave03_combined_pytest.log` + `/tmp/opencode/wave04_integration/combined_targeted_pytest.log` | `0` | Wave 03: `264 passed, 2 skipped, 2 warnings`; Wave 04: `170 passed, 7 warnings`; aggregate **434 passed, 2 skipped** with no skip/xfail added. |
| Secret/sensitive-data scan | Evidence from independent review plus regenerated central scan | `0` | Only variable names, template text, synthetic fixtures, and `secrets` API calls matched. No credential, real PHI, or real Iraqi identity value was found. |

The independent security review disposition was **`HOLD` — not accepted as
complete security remediation; no gate awarded**. Its exact blockers were:
(1) documentation evidence was not self-contained or reproducible because the
temp evidence root had disappeared — addressed above by regenerating logs and
embedding command/exit/hash evidence; (2) `HOLD` was not recorded in the closure
document — addressed in the header and final status; (3) the mission status
vocabulary differs from the protected register's change-control labels —
addressed by the explicit mapping statement above; (4) F-APP-003/F-APP-004
remain unwired — remains `PROPOSED / BLOCKED` and is not claimed as mitigated.
The independent architecture disposition was `VERIFIED WITH RESIDUALS`: no
duplicate system was created, canonical authorities were reused, protected files
were unchanged, and the two intentionally blocked findings were correctly
documented.

## Final status

| Finding | Status | Production disposition |
|---|---|---|
| F-APP-001 | TESTED | TECHNICALLY VERIFIED; register remains `OPEN / NOT FIXED` |
| F-APP-002 | TESTED | TECHNICALLY VERIFIED at service layer; register remains `OPEN / NOT FIXED` |
| F-APP-003 | PROPOSED | BLOCKED — protected wiring not applied |
| F-APP-004 | PROPOSED | BLOCKED — protected wiring not applied |
| F-APP-005 | TESTED | TECHNICALLY VERIFIED; register remains `OPEN / NOT FIXED` |
| F-APP-006 | TESTED | TECHNICALLY VERIFIED; register remains `OPEN / NOT FIXED` |

Overall Wave A engineering status: `PARTIALLY VERIFIED` with `HOLD=TRUE`.
`production_ready_items=0`, D-020/D-021 remain `NOT APPROVED`, and no gate,
certification, deploy approval, or closure of the protected register is claimed.
