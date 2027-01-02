"""Enforce one human login account per canonical natural person.

Revision ID: 20270101_0001
Revises: 20260909_0001

Existing human accounts are linked to their Person through IdentityRecord.
The migration fails closed if it encounters missing links or duplicate human
accounts; it never chooses or merges a canonical account automatically.
Non-human machine/service/system principals keep person_id NULL.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20270101_0001"
down_revision = "20260909_0001"
branch_labels = None
depends_on = None

_TABLE = "niam_accounts"
_INDEX = "uq_niam_accounts_person_id"


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return any(item["name"] == column for item in inspector.get_columns(table))


def _has_unique_constraint(name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return any(
        item.get("name") == name for item in inspector.get_unique_constraints(_TABLE)
    )


def _has_index(name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return any(item.get("name") == name for item in inspector.get_indexes(_TABLE))


def _has_check_constraint(name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return any(
        item.get("name") == name for item in inspector.get_check_constraints(_TABLE)
    )


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if _TABLE not in inspector.get_table_names():
        raise RuntimeError("NIAM accounts table is missing; refusing canonical-account migration")

    if not _has_column(_TABLE, "person_id"):
        op.add_column(
            _TABLE,
            sa.Column(
                "person_id",
                sa.String(length=26),
                sa.ForeignKey("niam_persons.id", ondelete="RESTRICT"),
                nullable=True,
            ),
        )
    if not _has_index("ix_niam_accounts_person_id"):
        op.create_index("ix_niam_accounts_person_id", _TABLE, ["person_id"])

    # Backfill only from the existing canonical identity relation.
    op.execute(
        sa.text(
            """
            UPDATE niam_accounts
               SET person_id = (
                   SELECT niam_identities.person_id
                     FROM niam_identities
                    WHERE niam_identities.id = niam_accounts.identity_id
               )
             WHERE account_type = 'human'
               AND person_id IS NULL
            """
        )
    )

    missing = op.get_bind().execute(
        sa.text(
            """
            SELECT COUNT(*)
              FROM niam_accounts
             WHERE account_type = 'human'
               AND person_id IS NULL
            """
        )
    ).scalar_one()
    if missing:
        raise RuntimeError(
            f"Refusing canonical-account migration: {missing} human account(s) have no resolvable Person"
        )

    mismatched = op.get_bind().execute(
        sa.text(
            """
            SELECT COUNT(*)
              FROM niam_accounts AS accounts
              JOIN niam_identities AS identities
                ON identities.id = accounts.identity_id
             WHERE accounts.account_type = 'human'
               AND accounts.person_id <> identities.person_id
            """
        )
    ).scalar_one()
    if mismatched:
        raise RuntimeError(
            f"Refusing canonical-account migration: {mismatched} human account(s) have conflicting Person links",
        )

    duplicates = op.get_bind().execute(
        sa.text(
            """
            SELECT COUNT(*)
              FROM (
                    SELECT person_id
                      FROM niam_accounts
                     WHERE account_type = 'human'
                     GROUP BY person_id
                    HAVING COUNT(*) > 1
              ) AS duplicate_people
            """
        )
    ).scalar_one()
    if duplicates:
        raise RuntimeError(
            f"Refusing canonical-account migration: {duplicates} Person record(s) have multiple human accounts; manual reconciliation required",
        )

    if not _has_unique_constraint(_INDEX) or not _has_check_constraint(
        "ck_niam_accounts_human_person_required"
    ):
        with op.batch_alter_table(_TABLE) as batch_op:
            if not _has_unique_constraint(_INDEX):
                batch_op.create_unique_constraint(_INDEX, ["person_id"])
            if not _has_check_constraint("ck_niam_accounts_human_person_required"):
                batch_op.create_check_constraint(
                    "ck_niam_accounts_human_person_required",
                    "account_type != 'human' OR person_id IS NOT NULL",
                )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    unique_names = {item.get("name") for item in inspector.get_unique_constraints(_TABLE)}
    check_names = {item.get("name") for item in inspector.get_check_constraints(_TABLE)}
    if _INDEX in unique_names or "ck_niam_accounts_human_person_required" in check_names:
        with op.batch_alter_table(_TABLE) as batch_op:
            if _INDEX in unique_names:
                batch_op.drop_constraint(_INDEX, type_="unique")
            if "ck_niam_accounts_human_person_required" in check_names:
                batch_op.drop_constraint("ck_niam_accounts_human_person_required", type_="check")
    if _has_column(_TABLE, "person_id"):
        if _has_index("ix_niam_accounts_person_id"):
            op.drop_index("ix_niam_accounts_person_id", table_name=_TABLE)
        op.drop_column(_TABLE, "person_id")
