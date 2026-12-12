"""Create surgical safety checklists.

Revision ID: 20260820_0004
Revises: 20260819_0003

NR-009: ``hospital_operation_theaters`` has no migration in either lineage
(the hospital ORM schema is unmigrated), so the foreign key is created only
when that table exists. The column and unique constraint are always created.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260820_0004"
down_revision = "20260819_0003"
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    fk_args = []
    if _has_table("hospital_operation_theaters"):
        fk_args.append(
            sa.ForeignKeyConstraint(
                ["operation_theater_id"],
                ["hospital_operation_theaters.id"],
                ondelete="CASCADE",
            )
        )

    op.create_table(
        "hospital_surgical_safety_checklists",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("operation_theater_id", sa.Integer(), nullable=False),
        sa.Column("surgery_id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("procedure_name", sa.String(length=300), nullable=False),
        sa.Column("procedure_site", sa.String(length=200), nullable=False),
        sa.Column(
            "planned_laterality",
            sa.String(length=20),
            nullable=False,
            server_default="not_applicable",
        ),
        sa.Column(
            "patient_identity_confirmed", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("procedure_confirmed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("site_marked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("consent_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "anesthesia_assessment_complete",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("allergy_reviewed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "antibiotic_prophylaxis_confirmed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "blood_products_confirmed", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("imaging_reviewed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "team_time_out_completed", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_by", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lab_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        *fk_args,
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "lab_id",
            "operation_theater_id",
            "surgery_id",
            name="uq_surgical_checklist_per_theater_case",
        ),
    )
    op.create_index(
        "ix_surgical_checklist_theater_surgery",
        "hospital_surgical_safety_checklists",
        ["lab_id", "operation_theater_id", "surgery_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_surgical_checklist_theater_surgery",
        table_name="hospital_surgical_safety_checklists",
    )
    op.drop_table("hospital_surgical_safety_checklists")
