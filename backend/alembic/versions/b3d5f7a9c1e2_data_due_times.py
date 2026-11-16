"""data management v2: report due times and the late-report email log

Revision ID: b3d5f7a9c1e2
Revises: a2c4e6f8b0d1
Create Date: 2026-11-13

Data Management Phase 1 v2 (Target Design v1). Each source gets a due
time (daily reports are due the next day at that time), a due day for
monthly reports, and an on/off switch for the late-report email. Every
email attempt is logged so one report never triggers two emails.
Nothing existing changes meaning: defaults are 10:00, the 5th, and on.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b3d5f7a9c1e2"
down_revision: Union[str, Sequence[str], None] = "a2c4e6f8b0d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("data_sources", sa.Column("due_time", sa.String(5), nullable=False, server_default="10:00"))
    op.add_column("data_sources", sa.Column("due_day", sa.Integer(), nullable=False, server_default="5"))
    op.add_column("data_sources", sa.Column("alert_enabled", sa.Boolean(), nullable=False, server_default=sa.true()))

    op.create_table(
        "data_email_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("company_settings.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("mine_id", sa.Integer(), sa.ForeignKey("mine_settings.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_key", sa.String(60), nullable=False),
        sa.Column("period_key", sa.String(20), nullable=False),
        sa.Column("recipients", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error", sa.String(500), nullable=True),
        sa.Column("subject", sa.String(255), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_data_email_log_id", "data_email_log", ["id"])
    op.create_index("ix_data_email_log_period", "data_email_log", ["company_id", "mine_id", "source_key", "period_key"])


def downgrade() -> None:
    op.drop_index("ix_data_email_log_period", table_name="data_email_log")
    op.drop_index("ix_data_email_log_id", table_name="data_email_log")
    op.drop_table("data_email_log")
    op.drop_column("data_sources", "alert_enabled")
    op.drop_column("data_sources", "due_day")
    op.drop_column("data_sources", "due_time")
