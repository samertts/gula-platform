"""Tighten canonical human-account/person consistency.

Revision ID: 20270101_0002
Revises: 20270101_0001

Human accounts must reference exactly one active natural-person record.
Non-human machine/service/system principals must not occupy a person's unique
account slot. The unique constraint already supplies the lookup index, so the
separate non-unique index is removed.
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20270101_0002"
down_revision = "20270101_0001"
branch_labels = None
depends_on = None

_TABLE = "niam_accounts"
_OLD_CHECK = "ck_niam_accounts_human_person_required"
_NEW_CHECK = "ck_niam_accounts_person_type_consistency"
_PERSON_INDEX = "ix_niam_accounts_person_id"


def _inspector():
    return sa.inspect(op.get_bind())


def upgrade() -> None:
    inspector = _inspector()
    if _TABLE not in inspector.get_table_names():
        raise RuntimeError("NIAM accounts table is missing; refusing account consistency migration")

    invalid_rows = op.get_bind().execute(
        sa.text(
            """
            SELECT COUNT(*)
              FROM niam_accounts
             WHERE (account_type = 'human' AND person_id IS NULL)
                OR (account_type <> 'human' AND person_id IS NOT NULL)
            """
        )
    ).scalar_one()
    if invalid_rows:
        raise RuntimeError(
            f"Refusing account consistency migration: {invalid_rows} account/person type mismatch(es)"
        )

    checks = {
        item.get("name") for item in inspector.get_check_constraints(_TABLE)
    }
    if _OLD_CHECK in checks:
        op.drop_constraint(_OLD_CHECK, _TABLE, type_="check")
    if _NEW_CHECK not in checks:
        op.create_check_constraint(
            _NEW_CHECK,
            _TABLE,
            "(account_type = 'human' AND person_id IS NOT NULL) "
            "OR (account_type <> 'human' AND person_id IS NULL)",
        )

    indexes = {item.get("name") for item in inspector.get_indexes(_TABLE)}
    if _PERSON_INDEX in indexes:
        op.drop_index(_PERSON_INDEX, table_name=_TABLE)


def downgrade() -> None:
    inspector = _inspector()
    checks = {
        item.get("name") for item in inspector.get_check_constraints(_TABLE)
    }
    if _NEW_CHECK in checks:
        op.drop_constraint(_NEW_CHECK, _TABLE, type_="check")
    if _OLD_CHECK not in checks:
        op.create_check_constraint(
            _OLD_CHECK,
            _TABLE,
            "account_type != 'human' OR person_id IS NOT NULL",
        )
    indexes = {item.get("name") for item in inspector.get_indexes(_TABLE)}
    if _PERSON_INDEX not in indexes:
        op.create_index(_PERSON_INDEX, _TABLE, ["person_id"])
