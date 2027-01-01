#!/usr/bin/env python3
"""GULA Platform - Audit Integrity Verifier.

Verifies the SHA-256 hash chain of the ``audit_logs`` table using the exact
same canonical record serialization as ``app.services.audit_service``. Detects
unauthorized modification or deletion of clinical audit records.

Usage:
    DATABASE_URL=postgresql://... python scripts/audit_verifier.py
    AUDIT_VERIFY_LIMIT=100000 python scripts/audit_verifier.py  # explicit partial check; exits non-zero
"""

from __future__ import annotations

import json
import os
import sys

sys.path.append(os.path.join(os.path.dirname(__file__), "..", "backend"))

try:
    # Import every model package so SQLAlchemy can resolve string-based
    # relationships (for example CitizenLink -> Citizen) before any query runs.
    import app.identity.models  # noqa: F401
    import app.models  # noqa: F401
    import app.services.mpi.models  # noqa: F401
    from sqlalchemy.orm import configure_mappers

    configure_mappers()

    from app.database import SessionLocal
    from app.services.audit_service import verify_audit_chain
except ImportError as exc:  # pragma: no cover - CLI boundary
    print(f"Error: could not import backend modules ({exc}). Run from the repository root.")
    raise SystemExit(2) from exc


def main() -> int:
    raw_limit = os.getenv("AUDIT_VERIFY_LIMIT")
    limit: int | None = None
    if raw_limit:
        try:
            limit = int(raw_limit)
        except ValueError:
            print("AUDIT_VERIFY_LIMIT must be a positive integer when provided.")
            return 2
        if limit < 1:
            print("AUDIT_VERIFY_LIMIT must be a positive integer when provided.")
            return 2

    db = SessionLocal()
    try:
        result = verify_audit_chain(db, limit=limit)
    finally:
        db.close()

    print(json.dumps(result, indent=2))
    if result["status"] == "empty":
        print("[!] Audit log is empty; nothing to verify.")
        return 0
    if result["verified"]:
        print(
            f"[OK] Integrity verified. {result['entries_checked']} records valid; "
            f"terminal hash {result['last_verified_hash']}."
        )
        return 0
    if result["status"] == "partial":
        print(
            f"[FAIL] Partial audit check only: {result['entries_checked']} records checked; "
            "the full chain was not verified."
        )
    elif result["status"] == "legacy_unverified":
        print(
            f"[FAIL] {len(result['legacy_entries'])} legacy records lack chain hashes; "
            f"{result['entries_checked']} records checked."
        )
    else:
        print(
            f"[FAIL] {len(result['broken_entries'])} corrupted or tampered records detected; "
            f"{result['entries_checked']} records checked."
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
