"""Runtime checks for the P0-D15 governance migration.

The suite builds the smallest NIAM permission catalog the migration touches in
an in-memory SQLite database, then executes the real Alembic upgrade and
downgrade bodies through an Alembic migration context. It asserts:

* only explicitly reviewed capabilities enter the PHI / NON_PHI catalog;
* unreviewed rows remain UNCLASSIFIED and therefore fail closed;
* the malformed Phase 9 ``security.incident.*`` resource/action split is
  repaired without changing permission keys;
* only the reviewed clinical gateway aliases are seeded, and each points at a
  real canonical permission;
* re-running upgrade is idempotent and downgrade removes only additive objects.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "migrations"
    / "versions"
    / "20260909_0001_p0d15_permission_governance.py"
)

PERMISSION_SEED = (
    ("patients.read", "patients", "read"),
    ("orders.read", "orders", "read"),
    ("audit.read", "audit", "read"),
    ("compliance.report", "compliance", "report"),
    ("security.incident.read", "security", "incident.read"),
    ("security.incident.manage", "security", "incident.manage"),
    ("future.capability", "future", "capability"),
)


def _load_migration():
    spec = importlib.util.spec_from_file_location("p0d15_governance_migration", MIGRATION_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _build_catalog(connection: sa.Connection) -> None:
    connection.execute(
        sa.text(
            """CREATE TABLE niam_permissions (
                id VARCHAR(26) PRIMARY KEY,
                permission_key VARCHAR(160) NOT NULL UNIQUE,
                resource VARCHAR(120) NOT NULL,
                action VARCHAR(80) NOT NULL,
                sensitivity VARCHAR(30) NOT NULL,
                status VARCHAR(30) NOT NULL,
                version INTEGER NOT NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            )"""
        )
    )
    for key, resource, action in PERMISSION_SEED:
        connection.execute(
            sa.text(
                """INSERT INTO niam_permissions
                (id, permission_key, resource, action, sensitivity, status, version,
                 created_at, updated_at)
                VALUES (:id, :key, :resource, :action, 'high', 'active', 1,
                        CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"""
            ),
            {"id": f"P-{key}", "key": key, "resource": resource, "action": action},
        )


def _run(module, connection: sa.Connection, operation: str) -> None:
    context = MigrationContext.configure(connection)
    with Operations.context(context):
        getattr(module, operation)()


@pytest.fixture()
def migrated_connection():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        _build_catalog(connection)
        module = _load_migration()
        _run(module, connection, "upgrade")
        yield connection, module


def test_reviewed_permissions_are_classified_and_unknown_rows_fail_closed(
    migrated_connection,
) -> None:
    connection, _ = migrated_connection
    rows = dict(
        connection.execute(
            sa.text("SELECT permission_key, data_classification FROM niam_permissions")
        ).all()
    )
    assert rows["patients.read"] == "PHI"
    assert rows["orders.read"] == "PHI"
    assert rows["audit.read"] == "NON_PHI"
    assert rows["compliance.report"] == "NON_PHI"
    assert rows["security.incident.read"] == "NON_PHI"
    assert rows["future.capability"] == "UNCLASSIFIED"


def test_security_incident_resource_action_is_repaired(migrated_connection) -> None:
    connection, _ = migrated_connection
    rows = {
        row.permission_key: (row.resource, row.action, row.version)
        for row in connection.execute(
            sa.text(
                "SELECT permission_key, resource, action, version FROM niam_permissions "
                "WHERE permission_key LIKE 'security.incident.%'"
            )
        )
    }
    assert rows["security.incident.read"] == ("security_incident", "read", 2)
    assert rows["security.incident.manage"] == ("security_incident", "manage", 2)


def test_only_reviewed_clinical_gateway_aliases_are_seeded(migrated_connection) -> None:
    connection, _ = migrated_connection
    rows = connection.execute(
        sa.text(
            "SELECT namespace, incoming_resource_type, incoming_action, "
            "canonical_permission_key, status FROM niam_permission_aliases "
            "ORDER BY incoming_resource_type"
        )
    ).all()
    assert [
        (
            row.namespace,
            row.incoming_resource_type,
            row.incoming_action,
            row.canonical_permission_key,
        )
        for row in rows
    ] == [
        ("clinical_gateway", "clinical_order", "read", "orders.read"),
        ("clinical_gateway", "clinical_patient", "read", "patients.read"),
    ]
    assert all(row.status == "active" for row in rows)


def test_upgrade_is_idempotent(migrated_connection) -> None:
    connection, module = migrated_connection
    _run(module, connection, "upgrade")
    count = connection.execute(sa.text("SELECT COUNT(*) FROM niam_permission_aliases")).scalar_one()
    assert count == 2


def test_downgrade_removes_only_additive_objects(migrated_connection) -> None:
    connection, module = migrated_connection
    _run(module, connection, "downgrade")
    tables = sa.inspect(connection).get_table_names()
    assert "niam_permission_aliases" not in tables
    columns = {column["name"] for column in sa.inspect(connection).get_columns("niam_permissions")}
    assert "data_classification" not in columns
    # The security.incident repair is deliberately forward-only.
    rows = {
        row.permission_key: (row.resource, row.action)
        for row in connection.execute(
            sa.text(
                "SELECT permission_key, resource, action FROM niam_permissions "
                "WHERE permission_key LIKE 'security.incident.%'"
            )
        )
    }
    assert rows["security.incident.read"] == ("security_incident", "read")
