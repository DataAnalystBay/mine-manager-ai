"""fuel phase 4: actions, savings and email

Revision ID: d5a7c9e1f3b4
Revises: c4f6a8b0d2e3
Create Date: 2026-11-10

Fuel Management V1, Phase 4 (Target Design boards 06 and 12).
"""
from alembic import op
import sqlalchemy as sa


revision = "d5a7c9e1f3b4"
down_revision = "c4f6a8b0d2e3"
branch_labels = None
depends_on = None


def _tenant_columns():
    return [
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("company_settings.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "mine_id",
            sa.Integer(),
            sa.ForeignKey("mine_settings.id", ondelete="RESTRICT"),
            nullable=False,
        ),
    ]


def upgrade():
    op.add_column("fuel_settings", sa.Column("email_morning_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.add_column("fuel_settings", sa.Column("email_morning_time", sa.String(length=5), server_default="07:30", nullable=False))
    op.add_column("fuel_settings", sa.Column("email_monthly_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.add_column("fuel_settings", sa.Column("email_monthly_day", sa.Integer(), server_default="2", nullable=False))
    op.add_column("fuel_settings", sa.Column("email_alerts_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.add_column("fuel_settings", sa.Column("email_roles", sa.JSON(), nullable=True))
    op.add_column("fuel_settings", sa.Column("report_language", sa.String(length=5), server_default="mn", nullable=False))

    op.create_table(
        "fuel_actions",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "anomaly_id",
            sa.Integer(),
            sa.ForeignKey("fuel_anomalies.id", ondelete="SET NULL", name="fk_fuel_actions_anomaly"),
            nullable=True,
        ),
        sa.Column("subject_type", sa.String(length=20), server_default="none", nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=True),
        sa.Column("subject_code", sa.String(length=60), nullable=True),
        sa.Column("owner_user_id", sa.Integer(), nullable=True),
        sa.Column("owner_name", sa.String(length=255), nullable=True),
        sa.Column("owner_team", sa.String(length=120), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="assigned", nullable=False),
        sa.Column("savings_type", sa.String(length=20), server_default="none", nullable=False),
        sa.Column("expected_litres_month", sa.Numeric(12, 1), nullable=True),
        sa.Column("expected_cost", sa.Numeric(14, 0), nullable=True),
        sa.Column("expected_period", sa.String(length=10), nullable=True),
        sa.Column("started_on", sa.Date(), nullable=True),
        sa.Column("done_on", sa.Date(), nullable=True),
        sa.Column("measurement", sa.JSON(), nullable=True),
        sa.Column("verified_litres", sa.Numeric(12, 1), nullable=True),
        sa.Column("verified_cost", sa.Numeric(14, 0), nullable=True),
        sa.Column("verified_by_id", sa.Integer(), nullable=True),
        sa.Column("verified_by_name", sa.String(length=255), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("history", sa.JSON(), nullable=False),
        sa.Column("executive_action_id", sa.Integer(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("created_by_name", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_fuel_actions_tenant_status", "fuel_actions", ["company_id", "mine_id", "status"])

    op.create_table(
        "fuel_email_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("period_key", sa.String(length=40), nullable=False),
        sa.Column("automatic", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("recipients", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("sent_by_name", sa.String(length=255), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_fuel_email_log_tenant_kind", "fuel_email_log", ["company_id", "mine_id", "kind", "period_key"])


def downgrade():
    op.drop_index("ix_fuel_email_log_tenant_kind", table_name="fuel_email_log")
    op.drop_table("fuel_email_log")
    op.drop_index("ix_fuel_actions_tenant_status", table_name="fuel_actions")
    op.drop_table("fuel_actions")
    for column in (
        "report_language",
        "email_roles",
        "email_alerts_enabled",
        "email_monthly_day",
        "email_monthly_enabled",
        "email_morning_time",
        "email_morning_enabled",
    ):
        op.drop_column("fuel_settings", column)
