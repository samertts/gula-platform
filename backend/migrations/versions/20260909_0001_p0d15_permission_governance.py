"""P0-D15 governed data classification and request-to-permission aliases.

Revision ID: 20260909_0001
Revises: 20260908_0001

Additive governance migration:

* adds an explicit ``data_classification`` column to ``niam_permissions``
  (PHI / NON_PHI / MIXED / UNCLASSIFIED) kept separate from ``sensitivity``;
* backfills only explicitly reviewed catalog keys (no speculative clinical
  rows and no blanket classification of unknown rows);
* repairs the Phase 9 ``security.incident.*`` rows whose resource/action were
  split incorrectly by the original seed, without changing permission keys;
* creates ``niam_permission_aliases`` as a token-resolution contract, not a
  second permission registry, and seeds only the reviewed clinical-gateway
  aliases.

No role assignment is created or modified for any PHI permission.
"""

from __future__ import annotations

from datetime import UTC, datetime
from hashlib import sha256

from alembic import op
import sqlalchemy as sa

revision = "20260909_0001"
down_revision = "20260908_0001"
branch_labels = None
depends_on = None


def _inspector():
    return sa.inspect(op.get_bind())


def _has_table(name: str) -> bool:
    return name in _inspector().get_table_names()


def _has_column(table: str, column: str) -> bool:
    return any(item["name"] == column for item in _inspector().get_columns(table))


# Implemented + verified PHI claim capabilities. No speculative entries.
# Inventory source: ClinicalGatewayService.PERMISSIONS (patients/orders read).
PHI_PERMISSION_KEYS = ("patients.read", "orders.read")

# Explicitly reviewed non-PHI capabilities that are reachable from a tracked
# route/service today. Any other registry row intentionally stays UNCLASSIFIED
# so a new capability cannot inherit an allow classification by fallback.
NON_PHI_PERMISSION_KEYS = (
    "audit.export",
    "audit.read",
    "audit.read_sensitive",
    "audit.verify_integrity",
    "compliance.manage",
    "compliance.read",
    "compliance.report",
    "integration.manage",
    "membership.invite",
    "membership.read",
    "membership.revoke",
    "organization.manage",
    "organization.read",
    "role.assign",
    "security.incident.manage",
    "security.incident.read",
    "subscription.manage",
    "workspace.read",
)

# Reviewed clinical-gateway token resolution. Incoming tokens are legacy
# read-only gateway names; the canonical permission is the NIAM claim.
CLINICAL_GATEWAY_ALIASES = (
    ("clinical_patient", "read", "patients.read"),
    ("clinical_order", "read", "orders.read"),
)


def upgrade() -> None:
    bind = op.get_bind()
    now = datetime.now(UTC)

    if _has_table("niam_permissions") and not _has_column(
        "niam_permissions", "data_classification"
    ):
        op.add_column(
            "niam_permissions",
            sa.Column(
                "data_classification",
                sa.String(length=30),
                nullable=False,
                server_default="UNCLASSIFIED",
            ),
        )
        op.create_index(
            "ix_niam_permissions_data_classification",
            "niam_permissions",
            ["data_classification"],
        )

    if _has_table("niam_permissions"):
        # Explicit classification for the catalog this repository implements.
        # Everything else stays UNCLASSIFIED and fails closed in the decision
        # service until a governed classification is added.
        bind.execute(
            sa.text(
                "UPDATE niam_permissions SET data_classification = 'PHI' "
                "WHERE permission_key IN :keys"
            ).bindparams(sa.bindparam("keys", expanding=True)),
            {"keys": list(PHI_PERMISSION_KEYS)},
        )
        bind.execute(
            sa.text(
                "UPDATE niam_permissions SET data_classification = 'NON_PHI' "
                "WHERE permission_key IN :keys AND data_classification = 'UNCLASSIFIED'"
            ).bindparams(sa.bindparam("keys", expanding=True)),
            {"keys": list(NON_PHI_PERMISSION_KEYS)},
        )

        # Repair the Phase 9 rows: the original seed split on the first dot for
        # both columns, yielding resource='security', action='incident.read'.
        for permission_key, resource, action in (
            ("security.incident.read", "security_incident", "read"),
            ("security.incident.manage", "security_incident", "manage"),
        ):
            bind.execute(
                sa.text(
                    """UPDATE niam_permissions
                    SET resource = :resource,
                        action = :action,
                        version = version + 1,
                        updated_at = :updated_at
                    WHERE permission_key = :permission_key
                      AND resource = 'security'
                      AND action = :legacy_action"""
                ),
                {
                    "resource": resource,
                    "action": action,
                    "legacy_action": f"incident.{action}",
                    "permission_key": permission_key,
                    "updated_at": now,
                },
            )

    if not _has_table("niam_permission_aliases"):
        op.create_table(
            "niam_permission_aliases",
            sa.Column("id", sa.String(length=26), primary_key=True),
            sa.Column("namespace", sa.String(length=120), nullable=False),
            sa.Column("incoming_resource_type", sa.String(length=120), nullable=False),
            sa.Column("incoming_action", sa.String(length=80), nullable=False),
            sa.Column("canonical_permission_id", sa.String(length=26), nullable=False),
            sa.Column("canonical_permission_key", sa.String(length=160), nullable=False),
            sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(
                ["canonical_permission_id"],
                ["niam_permissions.id"],
                ondelete="RESTRICT",
            ),
            sa.UniqueConstraint(
                "namespace",
                "incoming_resource_type",
                "incoming_action",
                "version",
                "status",
                name="uq_niam_permission_aliases_active_scope",
            ),
        )
        op.create_index(
            "ix_niam_permission_aliases_namespace",
            "niam_permission_aliases",
            ["namespace"],
        )
        op.create_index(
            "ix_niam_permission_aliases_incoming_resource_type",
            "niam_permission_aliases",
            ["incoming_resource_type"],
        )
        op.create_index(
            "ix_niam_permission_aliases_incoming_action",
            "niam_permission_aliases",
            ["incoming_action"],
        )
        op.create_index(
            "ix_niam_permission_aliases_canonical_permission_id",
            "niam_permission_aliases",
            ["canonical_permission_id"],
        )

    if _has_table("niam_permissions") and _has_table("niam_permission_aliases"):
        for incoming_resource_type, incoming_action, canonical_key in CLINICAL_GATEWAY_ALIASES:
            permission_id = bind.execute(
                sa.text(
                    "SELECT id FROM niam_permissions "
                    "WHERE permission_key = :permission_key AND status = 'active'"
                ),
                {"permission_key": canonical_key},
            ).scalar_one_or_none()
            if permission_id is None:
                continue
            exists = bind.execute(
                sa.text(
                    """SELECT id FROM niam_permission_aliases
                    WHERE namespace = 'clinical_gateway'
                      AND incoming_resource_type = :incoming_resource_type
                      AND incoming_action = :incoming_action
                      AND version = 1"""
                ),
                {
                    "incoming_resource_type": incoming_resource_type,
                    "incoming_action": incoming_action,
                },
            ).scalar_one_or_none()
            if exists is not None:
                continue
            alias_id = (
                "PA"
                + sha256(f"clinical_gateway:{incoming_resource_type}:{incoming_action}".encode())
                .hexdigest()
                .upper()[:24]
            )
            bind.execute(
                sa.text(
                    """INSERT INTO niam_permission_aliases
                    (id, namespace, incoming_resource_type, incoming_action,
                     canonical_permission_id, canonical_permission_key, version,
                     status, notes, created_at, updated_at)
                    VALUES (:id, 'clinical_gateway', :incoming_resource_type,
                            :incoming_action, :canonical_permission_id,
                            :canonical_permission_key, 1, 'active',
                            'Reviewed clinical read gateway token resolution.',
                            :created_at, :updated_at)"""
                ),
                {
                    "id": alias_id,
                    "incoming_resource_type": incoming_resource_type,
                    "incoming_action": incoming_action,
                    "canonical_permission_id": permission_id,
                    "canonical_permission_key": canonical_key,
                    "created_at": now,
                    "updated_at": now,
                },
            )


def downgrade() -> None:
    # Forward-recovery: the security.incident.* normalization is intentionally
    # not reverted, because restoring malformed resource/action values would
    # reintroduce an ambiguous registry row. The alias table and the
    # classification column are additive and safe to drop.
    if _has_table("niam_permission_aliases"):
        op.drop_table("niam_permission_aliases")
    if _has_table("niam_permissions") and _has_column("niam_permissions", "data_classification"):
        index_name = "ix_niam_permissions_data_classification"
        if index_name in {index["name"] for index in _inspector().get_indexes("niam_permissions")}:
            op.drop_index(index_name, table_name="niam_permissions")
        if op.get_bind().dialect.name == "sqlite":
            with op.batch_alter_table("niam_permissions") as batch_op:
                batch_op.drop_column("data_classification")
        else:
            op.drop_column("niam_permissions", "data_classification")
