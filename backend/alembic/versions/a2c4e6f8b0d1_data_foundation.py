"""data management phase 1: sources, batches, issues, record versions

Revision ID: a2c4e6f8b0d1
Revises: d7f9b1c3e5a8
Create Date: 2026-11-12

Data Management V1, Phase 1 (Data Foundation). Four new tables; nothing
existing changes. Core's *_daily tables stay the trusted (Gold) tables;
these record what arrived (data_batches), what the checks found
(data_issues) and what each day held before a change
(data_record_versions), plus each source's owner (data_sources).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a2c4e6f8b0d1"
down_revision: Union[str, Sequence[str], None] = "d7f9b1c3e5a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _tenant():
    return [
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("company_settings.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("mine_id", sa.Integer(), sa.ForeignKey("mine_settings.id", ondelete="RESTRICT"), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "data_sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant(),
        sa.Column("key", sa.String(60), nullable=False),
        sa.Column("owner_user_id", sa.Integer(), nullable=True),
        sa.Column("owner_name", sa.String(255), nullable=True),
        sa.Column("expected", sa.String(20), nullable=False, server_default="daily"),
        sa.Column("note", sa.String(300), nullable=True),
        sa.Column("updated_by_name", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("company_id", "mine_id", "key", name="uq_data_sources_key"),
    )
    op.create_index("ix_data_sources_id", "data_sources", ["id"])

    op.create_table(
        "data_batches",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant(),
        sa.Column("dataset", sa.String(40), nullable=False),
        sa.Column("channel", sa.String(20), nullable=False, server_default="wizard"),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("file_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("columns", sa.JSON(), nullable=False),
        sa.Column("rows", sa.JSON(), nullable=False),
        sa.Column("mapping", sa.JSON(), nullable=True),
        sa.Column("options", sa.JSON(), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_by_name", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_by_name", sa.String(255), nullable=True),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("undone_by_name", sa.String(255), nullable=True),
    )
    op.create_index("ix_data_batches_id", "data_batches", ["id"])
    op.create_index("ix_data_batches_tenant_dataset", "data_batches", ["company_id", "mine_id", "dataset"])

    op.create_table(
        "data_issues",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant(),
        sa.Column("dataset", sa.String(40), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("data_batches.id", ondelete="CASCADE"), nullable=True),
        sa.Column("record_date", sa.Date(), nullable=True),
        sa.Column("row_number", sa.Integer(), nullable=True),
        sa.Column("field", sa.String(60), nullable=True),
        sa.Column("rule", sa.String(40), nullable=False),
        sa.Column("severity", sa.String(10), nullable=False),
        sa.Column("params", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("owner_name", sa.String(255), nullable=True),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("resolved_by_name", sa.String(255), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_data_issues_id", "data_issues", ["id"])
    op.create_index("ix_data_issues_tenant_status", "data_issues", ["company_id", "mine_id", "status"])

    op.create_table(
        "data_record_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant(),
        sa.Column("dataset", sa.String(40), nullable=False),
        sa.Column("record_date", sa.Date(), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("data_batches.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("old_values", sa.JSON(), nullable=True),
        sa.Column("new_values", sa.JSON(), nullable=True),
        sa.Column("changed_by_name", sa.String(255), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("reason", sa.String(300), nullable=True),
    )
    op.create_index("ix_data_record_versions_id", "data_record_versions", ["id"])
    op.create_index("ix_data_record_versions_day", "data_record_versions", ["company_id", "mine_id", "dataset", "record_date"])


def downgrade() -> None:
    op.drop_index("ix_data_record_versions_day", table_name="data_record_versions")
    op.drop_index("ix_data_record_versions_id", table_name="data_record_versions")
    op.drop_table("data_record_versions")
    op.drop_index("ix_data_issues_tenant_status", table_name="data_issues")
    op.drop_index("ix_data_issues_id", table_name="data_issues")
    op.drop_table("data_issues")
    op.drop_index("ix_data_batches_tenant_dataset", table_name="data_batches")
    op.drop_index("ix_data_batches_id", table_name="data_batches")
    op.drop_table("data_batches")
    op.drop_index("ix_data_sources_id", table_name="data_sources")
    op.drop_table("data_sources")
