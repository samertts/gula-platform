# Wave 04 Workstream A — Patch Proposals for Protected Files (2026-11-29)

## Resolution (2026-12-12)

Both findings are now **resolved and enforced**:

- `F-APP-003` — `update_risk_policy`, `update_session_policy` and
  `SessionGovernanceService.update_session_policy` validate every update with
  `wave04_policy_schemas` before any ORM assignment; unknown, relationship,
  server-managed and null values are rejected with HTTP 422.
- `F-APP-004` — `OfflineService.apply_batch` validates every device change with
  `validate_batch_change`, rejects unknown entities/fields, derives `lab_id`,
  `created_by`, `updated_by` and timestamps from server context, and records
  rejected changes as `FAILED`.

Direct regression tests: `backend/tests/unit/test_fapp003_policy_update_wiring.py`
and `backend/tests/unit/test_fapp004_offline_batch_wiring.py`. Both also assert
that every allowlisted field is a real mapped ORM attribute, so the audited
allowlists cannot silently drift from the models. The text below is retained as
the original proposal record; the "not applied" posture no longer applies.

---

## Status (original proposal record, 2026-11-29)

**Posture at the time of writing:** `HOLD=TRUE`. These were reviewable patch
proposals only. They were **not applied** at that time.
The target files were pre-existing dirty/protected files and were read only:

- `backend/app/identity/adaptive_auth/routes.py`
- `backend/app/identity/adaptive_auth/services.py`
- `backend/app/nhdw/offline.py`

The standalone validators that implement the allowlists are:

- `backend/app/identity/adaptive_auth/wave04_policy_schemas.py`
- `backend/app/nhdw/wave04_batch_schemas.py`

At the time of writing they were not imported by the protected files, so
production behavior was unchanged by the Workstream A patch set. See the
Resolution section above for the current, enforced state.

---

## F-APP-003 — Adaptive-auth policy update

### Root cause and exploit path

`update_risk_policy()` and `SessionPolicyService.update_session_policy()` accept
caller-controlled mappings and apply every existing, non-`None` attribute with
`setattr`. `hasattr()` is not an authorization or schema boundary: it admits
SQLAlchemy instrumentation and relationship attributes. An authenticated
control-plane caller can corrupt ORM state or policy semantics.

### Patch 1 — `backend/app/identity/adaptive_auth/routes.py`

Add the import beside the other `app.identity.adaptive_auth` imports:

```python
from app.identity.adaptive_auth.wave04_policy_schemas import (
    validate_risk_policy_update,
    validate_session_policy_update,
)
```

Replace the body loop in `update_risk_policy()`:

```python
    validated = validate_risk_policy_update(body).changes()
    for key, value in validated.items():
        # The validator is the only allowlist; this is defense in depth.
        if not hasattr(entity, key):
            continue
        setattr(entity, key, value)
```

For the session-policy update route, do **not** add an `entity` loop: the route
as written only calls the service and has no `entity` in scope. Replace the
service call with a validated mapping, after rejecting non-mapping bodies with
HTTP 400:

```python
    validated = validate_session_policy_update(body).changes()
    service = SessionGovernanceService(db)
    entity = await service.update_session_policy(policy_id, validated)
    if not entity:
        return {"error": "not_found"}
    return entity.to_dict()
```

Reject non-mapping bodies with HTTP 400 before calling the validators if the
route signature remains `dict[str, Any]`. The validators already raise
`ValueError` for explicit None, unknown/relationship/internal keys, wrong
types, and out-of-range values; map those failures to HTTP 400. Do not log the
raw body.

### Patch 2 — `backend/app/identity/adaptive_auth/services.py`

In `SessionPolicyService.update_session_policy()`, replace `**kwargs: Any` with
an explicit mapping and reuse the same validator:

```python
from app.identity.adaptive_auth.wave04_policy_schemas import (
    validate_session_policy_update,
)

    async def update_session_policy(
        self, policy_id: str, updates: dict[str, Any],
    ) -> SessionPolicy | None:
        ...
        validated = validate_session_policy_update(updates).changes()
        for key, value in validated.items():
            if not hasattr(entity, key):
                continue
            setattr(entity, key, value)
        await self.session.flush()
        return entity
```

### Owner verification checklist

- Run `test_wave04_adaptive_policy_allowlist.py`.
- Add route-level tests for known keys, unknown keys, `is_active`,
  `_sa_instance_state`, explicit null, wrong type, out-of-range value, and
  tenant isolation.
- Confirm no raw request body is logged.

---

## F-APP-004 — NHDW offline batch application

### Root cause and exploit path

`SyncBatch.from_dict()` accepts client-shaped entity type/action/data, and
`OfflineService.apply_batch()` builds a model name from `entity_type`, then
applies arbitrary `setattr` calls or `model(**data)`. The five-key denylist does
not cover mapped relationships or future columns. No remote route is wired in
the current tree, so this is latent; a future sync endpoint would permit
lab-scoped clinical record corruption.

### Patch 1 — `backend/app/nhdw/offline.py`

Add the import:

```python
from app.nhdw.wave04_batch_schemas import validate_batch_change
```

In `SyncBatch.from_dict()`, validate each change envelope before constructing
`OfflineChange`. The per-entity data allowlist is applied in `apply_batch()`
because it needs the trusted lab/user context:

```python
        for cd in changes_dicts:
            # Reject malformed envelopes and unknown entity types early.
            if not isinstance(cd.get("entity_type"), str):
                raise ValueError("invalid offline change entity_type")
            if cd.get("action") not in {"upsert", "delete"}:
                raise ValueError("invalid offline change action")
            ...
```

Replace the two `setattr` loops and the new-instance construction in
`apply_batch()` with the validated result:

```python
            validated = validate_batch_change(
                {
                    "id": change.id,
                    "entity_type": change.entity_type,
                    "entity_id": change.entity_id,
                    "action": change.action,
                    "data": change.data,
                    "timestamp": change.timestamp.isoformat()
                    if change.timestamp else None,
                    "device_id": change.device_id,
                    "sync_status": change.sync_status,
                },
                lab_id=lab_id,
                user_id=user_id,
                now=datetime.now(UTC),
            )
            client_fields = validated.client_fields
            server_fields = validated.server_fields

            if existing and change.action == "upsert":
                for k, v in client_fields.items():
                    setattr(existing, k, v)
                for k, v in server_fields.items():
                    setattr(existing, k, v)
                db.flush()
                applied += 1
            elif not existing and change.action == "upsert":
                instance = model(
                    **client_fields,
                    **server_fields,
                    id=validated.entity_id,
                )
                db.add(instance)
                db.flush()
                applied += 1
```

The current lexical `updated_at` conflict logic may be retained, but it must
compare parsed datetimes from trusted server state, not client-provided text.
Do not accept `lab_id`, `created_by`, `updated_by`, `created_at`, `updated_at`,
`id`, `version`, or `uuid` from the client; the validator strips and rejects
those keys and derives them from `lab_id`, `user_id`, and `now`.

### Patch 2 — wire the batch endpoint only after owner approval

No HTTP route was added by Workstream A. If an endpoint is introduced, it must:

- authenticate the device/user;
- derive `lab_id` and `user_id` from the authenticated context;
- call `validate_batch_change()` before any ORM assignment;
- cap batch size;
- audit only safe metadata (batch ID, counts, device ID), never clinical data.

### Owner verification checklist

- Run `test_wave04_nhdw_batch_allowlist.py`.
- Add route-level tests for every entity type, unknown entity type, unknown
  field, cross-entity field, relationship attribute, server-managed field, and
  cross-lab isolation.
- Confirm `lab_id` cannot be overridden by a client payload.

---

## Non-applied-change proof

Protected SHA-256 values were captured before work and rechecked afterward with
`sha256sum -c /tmp/opencode/wave04_a/protected_baseline_sha256.txt`; all files
returned `OK`. Final `git status --porcelain=v1` diff against the baseline shows
only the owned Wave A EDIT/NEW paths. No git staging, commit, checkout, reset,
clean, stash, or force-push was performed.
