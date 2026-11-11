"""dispatch D3: Excel import batches and remembered name matches

Revision ID: b3d5f7a9c1e4
Revises: a8d0f2b4c6e9
Create Date: 2026-11-11

Mine Dispatch V1, Phase D3 (tech plan section 2.4, migration DM3a).
Only the two new Dispatch import tables: nothing else in the schema
changes. The D4 report, alert, close and handover tables follow in
DM3b.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b3d5f7a9c1e4"
down_revision: Union[str, Sequence[str], None] = "a8d0f2b4c6e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dispatch_import_batches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("dataset", sa.String(length=20), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("columns", sa.JSON(), nullable=False),
        sa.Column("rows", sa.JSON(), nullable=False),
        sa.Column("mapping", sa.JSON(), nullable=True),
        sa.Column("options", sa.JSON(), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("records", sa.JSON(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_by_name", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("undone_by_name", sa.String(length=255), nullable=True),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("mine_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["company_settings.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["mine_id"], ["mine_settings.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_dispatch_import_batches_id"), "dispatch_import_batches", ["id"], unique=False)
    op.create_index("ix_dispatch_import_batches_tenant", "dispatch_import_batches", ["company_id", "mine_id"], unique=False)

    op.create_table(
        "dispatch_import_aliases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("raw_value", sa.String(length=120), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("mine_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["company_settings.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["mine_id"], ["mine_settings.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "mine_id", "kind", "raw_value", name="uq_dispatch_import_aliases_tenant_value"),
    )
    op.create_index(op.f("ix_dispatch_import_aliases_id"), "dispatch_import_aliases", ["id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_dispatch_import_aliases_id"), table_name="dispatch_import_aliases")
    op.drop_table("dispatch_import_aliases")
    op.drop_index("ix_dispatch_import_batches_tenant", table_name="dispatch_import_batches")
    op.drop_index(op.f("ix_dispatch_import_batches_id"), table_name="dispatch_import_batches")
    op.drop_table("dispatch_import_batches")
