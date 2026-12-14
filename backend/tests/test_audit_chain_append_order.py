"""Audit-chain append ordering.

Reserving a serial id and then reading the previous chain hash is a
read-then-write sequence. Concurrent appends used to interleave and fork the
chain: every row was individually well-formed, but verification reported
tampering that never happened. The PostgreSQL append path must take the
transaction-scoped advisory lock *before* reserving the id, so ids, previous
hashes, and commits share a single order.

These tests pin the ordering with a stubbed session so they run without a
database and without PostgreSQL.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.services import audit_service


@pytest.fixture()
def postgres_session() -> MagicMock:
    db = MagicMock()
    db.get_bind.return_value = SimpleNamespace(
        dialect=SimpleNamespace(name="postgresql"),
    )

    statements: list[str] = []

    def _execute(statement, params=None):  # noqa: ANN001, ANN202 - test stub
        sql = str(statement)
        statements.append(sql)
        result = MagicMock()
        if "nextval" in sql:
            result.scalar_one.return_value = 4242
        elif "chain_hash IS NOT NULL" in sql:
            result.fetchone.return_value = ("a" * 64,)
        return result

    db.execute.side_effect = _execute
    db.attr_statements = statements  # type: ignore[attr-defined]

    def _add(entry):  # noqa: ANN001, ANN202 - test stub
        # Emulate the serial id a real flush would assign on SQLite.
        if getattr(entry, "id", None) is None:
            entry.id = 7

    db.add.side_effect = _add
    return db


def test_postgres_append_locks_before_reserving_id(postgres_session: MagicMock) -> None:
    audit_service.log_action(
        postgres_session,
        action="pilot_order_validated",
        resource_type="lab_order",
        resource_id=1,
        user_id=1,
        user_role="lab_admin",
        lab_id=1,
    )

    statements = postgres_session.attr_statements  # type: ignore[attr-defined]
    lock_index = next(
        index for index, sql in enumerate(statements)
        if "pg_advisory_xact_lock" in sql
    )
    nextval_index = next(
        index for index, sql in enumerate(statements) if "nextval" in sql
    )
    prev_index = next(
        index for index, sql in enumerate(statements) if "chain_hash IS NOT NULL" in sql
    )

    assert lock_index < nextval_index < prev_index
    postgres_session.add.assert_called_once()


def test_sqlite_append_does_not_take_postgres_lock(postgres_session: MagicMock) -> None:
    postgres_session.get_bind.return_value = SimpleNamespace(
        dialect=SimpleNamespace(name="sqlite"),
    )

    audit_service.log_action(
        postgres_session,
        action="pilot_patient_registered",
        resource_type="patient",
        resource_id=2,
        user_id=1,
        user_role="lab_admin",
        lab_id=1,
    )

    statements = postgres_session.attr_statements  # type: ignore[attr-defined]
    assert not any("pg_advisory_xact_lock" in sql for sql in statements)
