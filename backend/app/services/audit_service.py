"""Audit logging service — canonical shared.audit with backend-specific extensions.

Hash-chained audit log for tamper detection (ISO 27001 A.8.15).
Each entry's chain_hash = SHA-256(previous_chain_hash + this_record_data).

Delegates core chain computation and entry creation to shared.audit,
while maintaining backend-specific anchor file HMAC checkpoints.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app._compat import UTC

from ..config import AUDIT_ANCHOR_KEY
from ..models.audit_log import AuditLog

logger = logging.getLogger("gula.audit")

_GENESIS_HASH = "0" * 64

_ANCHOR_DIR = Path(os.getenv("AUDIT_ANCHOR_DIR", "/app/data/anchors"))
_ANCHOR_INTERVAL = 100

_ANCHOR_KEY_VERSION = int(os.getenv("ANCHOR_KEY_VERSION", "1"))

_raw_anchor_key = os.getenv("AUDIT_ANCHOR_KEY", "")
if not _raw_anchor_key:
    if not AUDIT_ANCHOR_KEY:
        sys.exit(1)
    _raw_anchor_key = AUDIT_ANCHOR_KEY
_ANCHOR_HMAC_KEY = _raw_anchor_key.encode("utf-8")
_ANCHOR_HMAC_KEY_PREV = os.getenv("AUDIT_ANCHOR_KEY_PREV", "").encode("utf-8")
_KEY_TAG = f"v{_ANCHOR_KEY_VERSION}"


def _canonical_audit_timestamp(value: datetime | None) -> str | None:
    """Return a dialect-independent UTC timestamp for chain hashing.

    PostgreSQL preserves timezone information while SQLite may return a naive
    datetime for DateTime(timezone=True). Treating a naive persisted value as
    UTC makes write-time and verification-time hashes identical across both
    supported dialects without changing the stored schema.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    else:
        value = value.astimezone(UTC)
    return value.isoformat(timespec="microseconds")


def _current_anchor_file() -> Path:
    month_tag = datetime.now(UTC).strftime("%Y-%m")
    return _ANCHOR_DIR / f"audit_anchors_{month_tag}.log"


def _all_anchor_files() -> list[Path]:
    if not _ANCHOR_DIR.exists():
        return []
    files = sorted(_ANCHOR_DIR.glob("audit_anchors_*.log"), reverse=True)
    return list(files)


def _anchor_hmac(data: str, key: bytes | None = None) -> str:
    k = key if key is not None else _ANCHOR_HMAC_KEY
    return hmac.new(k, data.encode("utf-8"), hashlib.sha256).hexdigest()


def _verify_anchor_hmac(data: str, expected_hmac: str) -> bool:
    if hmac.compare_digest(_anchor_hmac(data, _ANCHOR_HMAC_KEY), expected_hmac):
        return True
    if _ANCHOR_HMAC_KEY_PREV:
        return hmac.compare_digest(_anchor_hmac(data, _ANCHOR_HMAC_KEY_PREV), expected_hmac)
    return False


def _compute_chain_hash(prev_hash: str, entry: AuditLog) -> str:
    record = {
        "id": entry.id,
        "user_id": entry.user_id,
        "user_role": entry.user_role,
        "action": entry.action,
        "resource_type": entry.resource_type,
        "resource_id": entry.resource_id,
        "details": entry.details,
        "ip_address": entry.ip_address,
        "created_at": _canonical_audit_timestamp(entry.created_at),
    }
    payload = prev_hash + json.dumps(record, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _get_last_chain_hash(db: Session) -> str:
    """Return the newest non-NULL chain hash (the anchor for the next entry).

    The row currently being appended may already be flushed with a NULL hash,
    so it must be excluded or the chain would restart from genesis.
    """
    result = db.execute(
        text(
            "SELECT chain_hash FROM audit_logs "
            "WHERE chain_hash IS NOT NULL ORDER BY id DESC LIMIT 1"
        ),
    ).fetchone()
    if result and result[0]:
        return result[0]
    return _GENESIS_HASH


# Transaction-scoped advisory lock that serializes audit-chain appends.
#
# Reserving a serial ID and then reading the previous chain hash is a
# read-then-write sequence: two concurrent requests can reserve 61 and 62,
# both read the hash of 60, and each link to 60. The resulting rows are
# individually well-formed but the chain forks, so verification reports
# tampering that never happened. Holding one advisory lock for the whole
# append transaction forces the id reservation, hash computation, and insert
# to happen in a single order and is released automatically at commit/rollback.
_AUDIT_CHAIN_LOCK_KEY = 0x47554C41  # "GULA"


def _lock_audit_chain(db: Session) -> None:
    """Serialize audit-chain appends on PostgreSQL; no-op elsewhere."""
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(:key)"),
            {"key": _AUDIT_CHAIN_LOCK_KEY},
        )


def _write_anchor(entry_id: int, chain_hash: str) -> None:
    try:
        anchor_file = _current_anchor_file()
        anchor_file.parent.mkdir(parents=True, exist_ok=True)
        data = f"{_KEY_TAG}|{datetime.now(UTC).isoformat()}|{entry_id}|{chain_hash}"
        sig = _anchor_hmac(data)
        with open(anchor_file, "a", encoding="utf-8") as f:
            f.write(f"{data}|{sig}\n")
    except Exception as e:
        logger.error("AUDIT ANCHOR WRITE FAILED (id=%s): %s", entry_id, e)


def get_latest_anchor() -> dict | None:
    try:
        files = _all_anchor_files()
        if not files:
            return None

        all_lines: list[str] = []
        for f_path in files:
            with open(f_path, encoding="utf-8") as f:
                chunk = [line.strip() for line in f if line.strip()]
            all_lines = chunk + all_lines

        if not all_lines:
            return None

        hmac_failures = 0
        for raw_line in all_lines:
            parts = raw_line.split("|")
            if len(parts) == 5:
                if not _verify_anchor_hmac("|".join(parts[:4]), parts[4]):
                    hmac_failures += 1
            elif len(parts) == 4 and not _verify_anchor_hmac("|".join(parts[:3]), parts[3]):
                hmac_failures += 1

        last = all_lines[-1].split("|")
        if len(last) == 5:
            hmac_ok = _verify_anchor_hmac("|".join(last[:4]), last[4])
            key_version = last[0]
            timestamp, entry_id_str, chain_hash = last[1], last[2], last[3]
        elif len(last) == 4:
            hmac_ok = _verify_anchor_hmac("|".join(last[:3]), last[3])
            key_version = "v0-legacy"
            timestamp, entry_id_str, chain_hash = last[0], last[1], last[2]
        elif len(last) == 3:
            hmac_ok = None
            key_version = "v0-legacy"
            timestamp, entry_id_str, chain_hash = last[0], last[1], last[2]
        else:
            return None

        return {
            "timestamp": timestamp,
            "entry_id": int(entry_id_str),
            "chain_hash": chain_hash,
            "total_anchors": len(all_lines),
            "total_monthly_files": len(files),
            "hmac_verified": hmac_ok,
            "hmac_failures": hmac_failures,
            "key_version": key_version,
            "anchor_dir": str(_ANCHOR_DIR),
            "current_file": str(_current_anchor_file().name),
        }
    except Exception as e:
        logger.warning("Could not read anchor file: %s", e)
        return None


def log_action(
    db: Session,
    action: str,
    resource_type: str,
    resource_id: int | None = None,
    user_id: int | None = None,
    user_role: str | None = None,
    lab_id: int | None = None,
    details: str | dict[str, object] | None = None,
    ip_address: str | None = None,
):
    """Log an action to the tamper-evident audit trail. Delegates chain hash
    computation to shared.audit while maintaining backend anchor files.
    """
    serialized_details = (
        json.dumps(details, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        if isinstance(details, dict)
        else details
    )
    entry = AuditLog(
        user_id=user_id,
        user_role=user_role,
        lab_id=lab_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=serialized_details,
        ip_address=ip_address,
        created_at=datetime.now(UTC),
    )
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        # The append-only trigger correctly rejects UPDATE, so reserve the
        # serial ID before INSERT and compute the hash on the final row image.
        _lock_audit_chain(db)
        next_id = db.execute(
            text("SELECT nextval(pg_get_serial_sequence('audit_logs', 'id'))"),
        ).scalar_one()
        entry.id = int(next_id)
        prev_hash = _get_last_chain_hash(db)
        entry.chain_hash = _compute_chain_hash(prev_hash, entry)
        db.add(entry)
        db.flush()
    else:
        db.add(entry)
        db.flush()
        prev_hash = _get_last_chain_hash(db)
        entry.chain_hash = _compute_chain_hash(prev_hash, entry)
        db.flush()
    # Write anchor checkpoint every N entries
    if entry.id % _ANCHOR_INTERVAL == 0:
        _write_anchor(entry.id, entry.chain_hash)


def verify_audit_chain(db: Session, limit: int | None = None) -> dict:
    """Verify the complete chain by default; bounded checks are explicitly partial.

    Legacy rows with a missing hash are reported as unverified rather than
    silently skipped. The expected hash is used to continue checking later
    rows, but the overall result can never be reported as fully verified.
    """
    query = db.query(AuditLog).order_by(AuditLog.id.asc())
    if limit is not None:
        query = query.limit(limit + 1)

    entries = query.yield_per(1000)
    broken_at = []
    legacy_entries = []
    prev_hash = _GENESIS_HASH
    entries_checked = 0
    truncated = False

    for entry in entries:
        if limit is not None and entries_checked >= limit:
            truncated = True
            break

        expected = _compute_chain_hash(prev_hash, entry)
        entries_checked += 1

        if entry.chain_hash is None:
            legacy_entries.append(
                {
                    "id": entry.id,
                    "action": entry.action,
                    "created_at": entry.created_at.isoformat() if entry.created_at else None,
                    "expected_hash": expected,
                },
            )
            prev_hash = expected
            continue

        if entry.chain_hash != expected:
            broken_at.append(
                {
                    "id": entry.id,
                    "action": entry.action,
                    "created_at": entry.created_at.isoformat() if entry.created_at else None,
                    "stored_hash": entry.chain_hash,
                    "expected_hash": expected,
                },
            )
        prev_hash = entry.chain_hash

    if entries_checked == 0:
        return {"status": "empty", "verified": True, "entries_checked": 0}

    if broken_at:
        status = "tampered"
    elif legacy_entries:
        status = "legacy_unverified"
    elif truncated:
        status = "partial"
    else:
        status = "intact"

    return {
        "status": status,
        "verified": status == "intact",
        "entries_checked": entries_checked,
        "broken_entries": broken_at,
        "legacy_entries": legacy_entries,
        "truncated": truncated,
        "last_verified_hash": prev_hash,
    }
