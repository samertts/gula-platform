# Wave 04 Workstream B — Synthetic KIMADIA v1 Adapter Contract (2026-11-29)

**Contract status:** `PROPOSED` / `BLOCKED` / `NOT APPROVED`.
**Program status:** HOLD.
**Integration status:** `BLOCKED`. This document defines a synthetic payload shape for review. It is **not** a KIMADIA integration.

## 1. Non-integration disclaimer

`backend/app/pharmacy/wave04_kimadia_adapter.py` contains no endpoint, URL, host, port, credential, token, certificate, transport, retry policy, scheduler, queue client, database write or network call. It does not contact KIMADIA, a broker, a government system or any production system. It stores no real patient, prescriber, facility, drug or identity value.

Tests explicitly replace `socket.socket` with a function that raises if a network operation is attempted. The resulting payload includes `transport = "none"` and `network_calls = 0`. No real identifier or confidential value is accepted into the external representation; internal identifiers are hashed locally and are not copied into the payload.

No claim is made about a real KIMADIA API, schema, legal status, availability, naming or data-sharing authority.

## 2. Exact synthetic envelope fields

`KimadiaPayload` is frozen and slotted. `contract_fields()` returns the sorted stable field list used for contract review:

| Field | Exact synthetic value | Meaning |
|---|---|---|
| `contract_version` | `v1-synthetic` | Version label for review only; no real contract version is claimed. |
| `approval_status` | `BLOCKED / NOT APPROVED` | Approval boundary; no owner approval is inferred. |
| `transport` | `none` | No transport or endpoint exists. |
| `network_calls` | `0` | No call is made while building, converting or serializing the payload. |
| `source_service` | `wave04.synthetic` | Synthetic origin label. |
| `record_status` | `blocked` | Envelope status; independent from nested record status `synthetic`. |
| `payload` | Mapping | One synthetic prescription or dispense record described below. |

`KimadiaPayload.to_dict()` converts the enum value to its string form and copies the payload mapping. No untrusted field can be attached after construction.

## 3. Exact synthetic prescription record mapping

`build_prescription_payload()` accepts only `prescription_id`, `facility_id`, `lifecycle_state` and optional `allowed_fields`.

| Record field | Source / rule |
|---|---|
| `external_prescription_id` | `synthetic_external_reference("prescription", prescription_id)` |
| `external_facility_id` | `synthetic_external_reference("facility", facility_id)` |
| `contract_version` | `v1-synthetic` |
| `record_status` | `synthetic` |
| `lifecycle_state` | Caller-supplied synthetic lifecycle label, for example `dispensed`; no clinical meaning is inferred. |
| optional `policy_status` | Only allowed extra field; owner-supplied synthetic policy label. |
| optional `tenant_token` | Only allowed extra field; owner-supplied synthetic tenant marker. |

`prescription_id`, `facility_id` and `lifecycle_state` must be non-empty. Any other extra field raises `KimadiaContractError` with `unknown synthetic payload fields`.

## 4. Exact synthetic dispense record mapping

`build_dispense_payload()` accepts only `dispense_id`, `prescription_id`, `quantity`, `lifecycle_state` and optional `allowed_fields`.

| Record field | Source / rule |
|---|---|
| `external_dispense_id` | `synthetic_external_reference("dispense", dispense_id)` |
| `external_prescription_id` | `synthetic_external_reference("prescription", prescription_id)` |
| `quantity` | Caller-supplied integer; must be greater than zero. |
| `contract_version` | `v1-synthetic` |
| `record_status` | `synthetic` |
| `lifecycle_state` | Caller-supplied synthetic lifecycle label. |
| optional `policy_status` | Only allowed extra field. |
| optional `tenant_token` | Only allowed extra field. |

Zero, negative or non-integer quantity is rejected. Unknown extra fields are rejected. No drug, dose, schedule, patient or prescription detail is added.

## 5. Identifier transformation

`synthetic_external_reference(kind, internal_id)` accepts only the kinds `prescription`, `facility` and `dispense`. It requires a non-empty string identifier, computes:

```text
sha256("<kind>:<internal_id>")[:16]
```

and returns:

```text
SYN-KIMADIA-<KIND>-<16 lowercase hex characters>
```

Examples of prefix shape, not real values:

- `SYN-KIMADIA-PRESCRIPTION-<digest>`
- `SYN-KIMADIA-FACILITY-<digest>`
- `SYN-KIMADIA-DISPENSE-<digest>`

The original internal identifier is never included in the returned token or in the payload. This is a local, deterministic, non-reversible test mapping; it is not encryption, pseudonymization approval, an official identifier or a KIMADIA identifier contract.

## 6. Approval boundary

| Authority requested | Required decision before any real use | Current status |
|---|---|---|
| Named KIMADIA/external contract owner | Confirm whether any contract exists, field semantics, message direction, versioning and replaceability | `BLOCKED` / `NOT APPROVED` |
| Legal and Privacy owner | Lawful basis, data-sharing authority, patient-identifier policy and retention | `BLOCKED` / `NOT APPROVED` |
| Security owner | Transport, credential storage, tenant isolation, audit and threat model | `BLOCKED` / `NOT APPROVED` |
| Architecture owner | Adapter placement, no vendor lock-in and event/domain boundary | `BLOCKED` / `NOT APPROVED` |
| Regulator / Pharmacy quality owner | Any controlled medicine, cold chain or recall content | `BLOCKED` / `NOT APPROVED` |
| Program Director | Release decision only after all named authorities approve | `BLOCKED` / `NOT APPROVED` |

This document requests those decisions; it does not supply or infer them. No endpoint, payload acceptance, credential or production mapping may be added until the named owners record approval.

## 7. Verification evidence

Tests in `backend/tests/wave04_pharmacy/test_offline_replay_events.py`:

- `test_kimadia_payload_is_versioned_synthetic_and_transport_free` proves exact envelope values, absence of raw internal identifiers, stable contract fields and a raised error on any socket creation.
- `test_kimadia_contract_rejects_unknown_fields_and_non_positive_quantity` proves the allowlist, positive-quantity rule and unknown-kind rejection.

Focused command and result (full log `/tmp/opencode/wave04_b/focused_tests.log`):

```bash
ENV=test RUNTIME_MODE=test DATABASE_URL=sqlite:// PYTHONPATH=/home/samertts/workspace/projects/gula-integration/backend:/home/samertts/workspace/projects/gula-integration /home/samertts/.cache/gula-int-py312/bin/python -m pytest backend/tests/wave04_pharmacy -q
```

Exit `0`; `39 passed`, `1 warning` (third-party `StarletteDeprecationWarning`), `3.00s`.

SHA-256:

- `26187f11384ca893b3a1d44a1d7481619da26263ef60a672390622d6e6288726` `backend/app/pharmacy/wave04_kimadia_adapter.py`
- `c22b14513efa3cd7ee96cc803b4778e45cd9b5cd60901d2ab4b7a14f29c871a7` `backend/tests/wave04_pharmacy/test_offline_replay_events.py`
- `6d6246c4b1dc3c3100cdd233da1d12a0f4e3649c3338278e85bb47de44138c26` `/tmp/opencode/wave04_b/focused_tests.log`

## 8. Hold declaration

The adapter is `IMPLEMENTED` only as a synthetic, transport-free contract shape and `TESTED` only against synthetic harness assertions. It is `PROPOSED`, `BLOCKED` and `NOT APPROVED` as an integration. **HOLD remains in force; no gate is awarded; no KIMADIA integration or external contract approval is claimed.**
