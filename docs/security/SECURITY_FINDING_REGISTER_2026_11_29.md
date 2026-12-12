# Application Security Finding Register — 2026-11-29

**Mission:** `GULA-MASTER-EXECUTION-2026-001`
**Worktree HEAD:** `ff194e057e1a63d803ee36fc155b1c4d99912d2b`
**Branch:** `execution/gula-master-security-and-parity-20261129`
**Posture:** `HOLD`; engineering evidence only. No gate, certification, production-readiness claim, commit, deployment, or external action is awarded.

## Scope and method

This register records a **read-only** application-security investigation of the Python application code. It covers the requested areas: authentication/authorization, tenant isolation, weak hashing, sensitive logging, temporary-file races, command injection, unsafe deserialization, remote property injection, insecure defaults/secrets, and offline auth/replay.

Evidence sources were limited to local source inspection, repository-authoritative static checks (`git grep`, Ruff, Bandit), and synthetic in-process probes. No network connection, database, secret, PHI, real government call, or production system was used. No file outside the six paths authorized for Wave 03 was changed.

CodeQL CLI was checked once earlier in this work (`command -v codeql || true` produced no path) and is **absent**. CodeQL was **not** run and is not claimed as evidence. Ruff, Bandit, pytest, and static taint tracing were used instead.

A finding is **not** marked resolved merely because a nearby test exists. Every finding below remains `OPEN / NOT FIXED` in this work because the affected files are outside the authorized edit set.

## Summary

| ID | Severity | Exploitability | Affected component | Remediation status |
|---|---|---|---|---|
| `F-APP-001` | High | Requires log read access; no direct remote trigger | Legacy clinical bridge and identity governance logging | `OPEN / NOT FIXED` — blocked, outside ownership |
| `F-APP-002` | High | Requires NIAM control-plane authority | Citizen lifecycle OTP verification | `OPEN / NOT FIXED` — blocked, outside ownership |
| `F-APP-003` | Medium | Requires NIAM control-plane authority | Adaptive-auth risk policy update | `OPEN / NOT FIXED` — blocked, outside ownership |
| `F-APP-004` | Medium | Latent; no HTTP route found in current tree | NHDW offline batch application | `OPEN / NOT FIXED` — blocked, outside ownership |
| `F-APP-005` | Medium | Deterministic local failure; no attacker required | Citizen-platform emergency QR issuance | `OPEN / NOT FIXED` — blocked, outside ownership |
| `F-APP-006` | Medium | Requires influence over template data and a configured delivery channel | Legacy notification template rendering and email sender | `OPEN / NOT FIXED` — blocked, outside ownership |

## Detailed findings

### F-APP-001 — Clinical values and patient identifiers written to application logs

- **Affected component / exact location:**
  - `backend/app/core/legacy_bridge.py:22-23` — decodes a raw analyzer stream and logs the full decoded string at `INFO`. The same string is parsed into `parameter` and `value`, so the logged text is clinical result data.
  - `backend/app/services/governance/identity_governance.py:163` — logs `full_name` and `health_number` at `INFO`.
  - `backend/app/services/governance/identity_governance.py:198` — logs newborn `full_name` and `health_number` at `INFO`.
  - `backend/app/services/governance/identity_governance.py:344` — logs an unknown patient's `health_number` at `INFO`.
- **Observation:** Static trace shows untrusted/clinical values flowing from device input and registration methods directly into `logger.info(...)` with no redaction, hashing, or field-level allowlist.
- **Severity:** High. The data includes clinical results, names, and health numbers; log stores commonly have broader access and longer retention than the clinical database.
- **Exploitability:** No direct remote code path is required. Exploitation requires read access to application logs or a log shipment/aggregation system. A privileged log reader obtains PHI and patient identifiers outside the audited clinical record path.
- **Remediation status:** `OPEN / NOT FIXED`. No change was made because all affected files are outside the authorized edit set.
- **Regression evidence:** Static trace only. `backend/tests/identity/test_identity_governance.py:60` and `backend/tests/test_persisted_identity_governance.py:99` exercise registration paths but assert record state, not log redaction. No dedicated regression exists.
- **Residual risk:** PHI and identifiers may be exposed to operators, log shippers, backups, and downstream analytics. Existing tests do not prove this finding is resolved.
- **Blocked fix:** Add structured allowlisted audit events and redact/hash identifiers at `backend/app/core/legacy_bridge.py:23` and `backend/app/services/governance/identity_governance.py:163,198,344`. Owner approval and edits in those unowned files are required.

### F-APP-002 — OTP "verification" endpoint accepts no OTP and proves no possession

- **Affected component / exact location:**
  - `backend/app/identity/lifecycle/routes.py:367-374` — `POST /citizen/{citizen_id}/verify-otp` accepts only `citizen_id`; no code, challenge ID, expiry, or consumption state is supplied.
  - `backend/app/identity/lifecycle/services.py:391-403` — `send_otp()` only sets `otp_sent_at`/status; `verify_otp()` only sets `otp_verified_at`/status. No OTP is generated, stored, compared, expired, or consumed.
  - `backend/app/identity/api/router.py:65` mounts the lifecycle router behind `require_niam_control_plane_authority`; `backend/app/identity/api/access.py:99-129` grants that authority to five active roles.
- **Observation:** The HTTP surface marks identity proofing complete without any second-factor proof. The endpoint is not anonymous, but the authorization is broad and does not bind the action to a presented OTP.
- **Severity:** High. The state transition to `otp_verified` is an identity-proofing gate; setting it without a code undermines downstream trust decisions.
- **Exploitability:** A caller holding any authorized control-plane role (`master_admin`, `ministry_admin`, `organization_administrator`, `security_administrator`, or `compliance_officer`) can mark any known citizen ID verified. A compromised privileged session or an over-broad role assignment is sufficient. No citizen interaction is needed. If the endpoint is intended as an administrative override, the code and policy do not say so.
- **Remediation status:** `OPEN / NOT FIXED`. No change was made because the route, service, and router files are outside the authorized edit set.
- **Regression evidence:** No test was found for `send_otp`, `verify_otp`, or `otp_verified`. Static trace only. The existence of the authenticated router does not prove OTP correctness.
- **Residual risk:** Privileged identity-proofing bypass, no replay protection, no single-use consumption, and no expiry enforcement. Any downstream feature trusting `otp_verified` inherits the weakness.
- **Blocked fix:** Accept and validate a server-issued OTP at `backend/app/identity/lifecycle/routes.py:367-374` and implement generation, hashed storage, constant-time comparison, expiry, and single-use consumption at `backend/app/identity/lifecycle/services.py:391-403`. If administrative override is intended, split it into a separate, explicitly audited endpoint.

### F-APP-003 — Remote property injection in adaptive-auth risk-policy update

- **Affected component / exact location:**
  - `backend/app/identity/adaptive_auth/routes.py:166-186` — accepts an unconstrained `dict[str, Any]` body and applies every non-`None` key that exists on the ORM entity via `setattr(entity, key, value)`.
  - `backend/app/identity/api/router.py:70` mounts the router behind control-plane authorization; `backend/app/identity/api/access.py:99-129` defines the authorized roles.
- **Observation:** The only guard is `hasattr(entity, key)`. That permits attributes beyond the intended editable policy fields, including ORM instrumentation or relationship attributes. No explicit allowlist, type validation, or value bound is present.
- **Severity:** Medium. No code execution was observed, but privileged callers can mutate model state outside the intended policy schema and may corrupt ORM state or alter policy semantics.
- **Exploitability:** Requires an authenticated NIAM control-plane account. Such a caller can send keys such as internal/relationship attribute names in the JSON body; `hasattr` admits them and `setattr` applies them before `flush()`.
- **Remediation status:** `OPEN / NOT FIXED`. No change was made because the file is outside the authorized edit set.
- **Regression evidence:** No test was found for `update_risk_policy`, `RiskPolicy`, or the `/policies/{policy_id}` route. Static trace only.
- **Residual risk:** Policy manipulation or SQLAlchemy session/state corruption by a privileged caller; invalid values are persisted until later code fails. Authorization limits who can exploit it but does not fix the missing schema boundary.
- **Blocked fix:** Replace the raw dict at `backend/app/identity/adaptive_auth/routes.py:169,182-184` with a Pydantic model containing an explicit allowlist of editable fields and validated types.

### F-APP-004 — Latent remote property injection in NHDW offline batch application

- **Affected component / exact location:**
  - `backend/app/nhdw/offline.py:104-125` — `SyncBatch.from_dict()` accepts client-shaped `entity_type`, `action`, and arbitrary `data` dictionaries without schema validation.
  - `backend/app/nhdw/offline.py:167-204` — `apply_batch()` resolves an ORM model from the supplied `entity_type`, then uses `setattr(existing, k, v)` for every key outside a five-item denylist and `model(**data, id=...)` for new records.
- **Observation:** The denylist (`id`, `lab_id`, `created_at`, `created_by`, `version`) is not an allowlist. Tenant scoping is applied to the lookup at `backend/app/nhdw/offline.py:174-177`, so existing record selection is lab-bound, but arbitrary mapped columns/relationships can still be assigned if this helper is exposed.
- **Severity:** Medium (latent). The helper is not currently wired to an HTTP route in this tree, so there is no confirmed remote path today.
- **Exploitability:** Low in the current tree: `git grep` found no caller of `OfflineService.apply_batch`, `prepare_batch`, or `SyncBatch.from_dict` outside the module. If wired to a client-facing sync endpoint, an authenticated tenant user could write values into arbitrary columns of lab-scoped clinical records.
- **Remediation status:** `OPEN / NOT FIXED`. No change was made because the file is outside the authorized edit set.
- **Regression evidence:** No direct test for `apply_batch` was found. `backend/tests/unit/test_audit_positional_regression.py:146-167` only asserts the audit action string and detail serialization; it does not exercise property assignment. Static trace only.
- **Residual risk:** A future route or SDK integration can turn this into tenant-record corruption or privilege/state manipulation. A denylist will drift as models gain columns.
- **Blocked fix:** Introduce per-entity Pydantic schemas and an explicit column allowlist at `backend/app/nhdw/offline.py:104-125,178-204`; reject unknown keys before any `setattr` or `model(**data)` call.

### F-APP-005 — Emergency QR issuance fails because expiry hour is always invalid

- **Affected component / exact location:** `backend/app/citizen_platform/identity.py:99-100`.
- **Observation:** `expires = created.replace(hour=created.hour + self._qr_expiry_hours)` is used with the default `qr_expiry_hours=24`. `datetime.replace(hour=...)` only accepts `0..23`, so every call raises `ValueError`. Verification logic at `backend/app/citizen_platform/identity.py:111-124` and deactivation at `126-131` are unreachable for newly generated QR records.
- **Severity:** Medium. This is an availability failure of an emergency-access credential path rather than a token forgery.
- **Exploitability:** No attacker is required. A synthetic stdlib repro of the exact expression (`created.replace(hour=created.hour + 24)`) produced `ValueError: hour must be in 0..23`. No application import, network, DB, or secret was used.
- **Remediation status:** `OPEN / NOT FIXED`. No change was made because the file is outside the authorized edit set.
- **Regression evidence:** No test was found for `EmergencyQRService.generate_qr`, `verify_qr_token`, or `deactivate_qr`. Static trace plus the synthetic repro above; no regression proves the path works.
- **Residual risk:** Emergency QR generation fails closed. If callers fall back to weaker recovery flows, that fallback was not reviewed here. The `hmac_sign`/`hmac_verify` construction in `shared/security/hmac.py:10-17` does not itself show a forgery flaw, but `verify_qr_token()` at `backend/app/citizen_platform/identity.py:111-124` has no single-use consumption state: once issuance is fixed, a valid token can be replayed until expiry or explicit deactivation. No issued token can reach that path today.
- **Blocked fix:** Use timedelta arithmetic at `backend/app/citizen_platform/identity.py:100` (for example `created + timedelta(hours=self._qr_expiry_hours)`), add single-use consumption state around `verify_qr_token()` at `111-124`, and add synthetic tests for issuance, expiry, signature rejection, replay rejection, and deactivation.

### F-APP-006 — Legacy notifications interpolate unescaped data and sniff HTML from body content

- **Affected component / exact location:**
  - `shared/notifications/template.py:16-21` — uses `str.format(**data)` for subject and body.
  - `shared/notifications/template.py:24-75` — built-in templates interpolate `patient_name`, `test_name`, `code`, and other values without escaping.
  - `backend/app/notifications/service.py:55-59` — renders the legacy template and overrides explicit subject/body.
  - `shared/notifications/sender.py:87-96` — sets MIME subtype to `html` when the rendered body merely contains `<html`.
- **Observation:** Template strings are built into the platform, so this is not template-source SSTI. However, data values are unescaped, and a value containing `<html>` flips an email from plain text to HTML. The national notification platform remediation in this Wave does not cover this separate legacy path.
- **Severity:** Medium. Impact depends on whether patient/clinical fields are attacker-influenced and whether SMTP is configured; in log-only mode the values are logged instead of delivered.
- **Exploitability:** An actor able to set a patient name, test name, or other template field to markup can cause injected HTML in the email body when SMTP is configured. The email sender's content sniffing makes the markup active rather than inert text.
- **Remediation status:** `OPEN / NOT FIXED`. No change was made because all affected files are outside the authorized edit set.
- **Regression evidence:** No legacy template or legacy sender regression was found. `backend/tests/test_national_notification_platform.py` covers only the national platform rendering sink. Static trace only.
- **Residual risk:** HTML injection/PHI disclosure in email clients; inconsistent escaping policy between the legacy service and the national notification platform; possible log exposure in the unconfigured sender path.
- **Blocked fix:** Add channel-aware escaping at `shared/notifications/template.py:16-21` and remove body-content HTML sniffing at `shared/notifications/sender.py:96` in favor of an explicit `content_type` parameter. Product approval is needed before changing clinical/legal notification text.

## Negative checks — no finding opened

| Area Checked | Evidence | Disposition |
|---|---|---|
| Command injection | `git grep -nE "shell\s*=\s*True|os\.system\(|pickle\.(load|loads)|yaml\.load\(|marshal\.loads?|eval\(|exec\(" -- backend/app` returned only the identifier `track_eval` and a source-scanner string literal, not an execution sink. `backend/app/ai_fabric/local_ai.py:50-54` uses an argv list with `shell=False` default. | No command-injection or unsafe-deserialization sink observed in `backend/app`. Not a finding. |
| Weak password hashing | `shared/auth/passwords.py:6-16` uses `bcrypt.gensalt()` and `bcrypt.checkpw()`. `backend/app/security/auth.py:103-113` delegates to those helpers and uses a process-local dummy hash for timing equalization. MD5 occurrences reviewed are non-security identifiers with `usedforsecurity=False`. | No weak password hashing observed. Not a finding. |
| Auth token family confusion | `backend/app/security/auth.py:80-85,116-146` carries a signed `account_kind`, rejects non-access token types, and binds JWTs to explicit secrets; `backend/app/security/dependencies.py:62-79` fails closed when revocation state is unavailable. | No new auth finding opened. Existing controls are documented; this is not proof of full auth assurance. |
| Tenant isolation | Reviewed route patterns using `lab_id == current_user.lab_id` (for example `backend/app/insurance/api/providers.py:138,162,197,213`) and service-account validation at `backend/app/routes/service_accounts.py:61-70`. `backend/app/routes/tiers.py:220-259` intentionally lets citizens target any active lab for demand signals; it is not a data-access bypass. | No client-controlled tenant override observed in the reviewed routes. Not a blanket tenant-isolation certification. |
| Temp-file races | `backend/app/document_intelligence/providers/easy_ocr.py:76-83` uses `tempfile.NamedTemporaryFile` (exclusive creation) and unlinks in cleanup; the invoice PDF path was already hardened in prior Wave evidence. | No new temp-file race observed. Cleanup-on-crash behavior was not exhaustively proven. |
| Insecure defaults/secrets | `backend/app/config.py:15-55,162-198,257-266` defaults `ENV=production`, rejects weak production secrets, derives `Secure` cookies for internet-facing deployments, and requires explicit staging network settings. | No new insecure-default finding observed. Deployment-time configuration remains out of scope. |
| National notification template source | `backend/app/national/notification_platform/api/routes.py:40-43,297-300,353-354,381-383` requires `system:admin` for template create/update and render; template source is trusted configuration, while template data is untrusted. Sandboxing and escaping are recorded in `docs/security/SECURITY_FIX_EVIDENCE_2026_11_29.md`. | Boundary documented; no unauthenticated template-source write path observed. |
| Control-plane health SSRF | `backend/app/control_plane/registry/health.py:109-155,168-205,208-243,284-327` validates allow-list, resolver answers, ports, scheme, numeric IPv4 spellings, embedded IPv4, pins the connection to the validated IP, disables redirects/proxy env, bounds raw bytes, and sets explicit timeouts. | Verified for the application-level sink. Resolver trust, transport reliance on `sni_hostname`, single-address selection, and compressed-response rejection remain documented residuals. No kernel-level rebinding prevention is claimed. |

## Ownership blockers

All six findings require edits to files outside the Wave 03 authorized set:

- `backend/app/national/notification_platform/application/service.py`
- `backend/tests/test_national_notification_platform.py`
- `backend/app/control_plane/registry/health.py`
- `backend/tests/test_control_plane_health_ssrf_guard.py`
- `docs/security/SECURITY_FIX_EVIDENCE_2026_11_29.md`
- `docs/security/SECURITY_FINDING_REGISTER_2026_11_29.md` (new)

The affected files for each finding are named with exact lines above. No fix, test, commit, or gate action was applied to them in this work. This register is the handoff record only.
