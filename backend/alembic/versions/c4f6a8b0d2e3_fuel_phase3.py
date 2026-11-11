"""fuel phase 3: anomalies and monthly plans

Revision ID: c4f6a8b0d2e3
Revises: b9e2d4c6a8f1
Create Date: 2026-11-10

Fuel Management V1, Phase 3 (Target Design boards 01, 04, 05, 11).
"""
from alembic import op
import sqlalchemy as sa


revision = "c4f6a8b0d2e3"
down_revision = "b9e2d4c6a8f1"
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
    op.create_table(
        "fuel_anomalies",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("key", sa.String(length=120), nullable=False),
        sa.Column("severity", sa.String(length=10), server_default="medium", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="open", nullable=False),
        sa.Column("subject_type", sa.String(length=20), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=True),
        sa.Column("subject_code", sa.String(length=60), nullable=True),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("est_litres", sa.Numeric(12, 1), nullable=True),
        sa.Column("est_cost", sa.Numeric(14, 0), nullable=True),
        sa.Column("rule", sa.String(length=60), nullable=False),
        sa.Column("first_day", sa.Date(), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("close_kind", sa.String(length=20), nullable=True),
        sa.Column("close_reason", sa.String(length=40), nullable=True),
        sa.Column("close_note", sa.Text(), nullable=True),
        sa.Column("evidence_refs", sa.JSON(), nullable=True),
        sa.Column("closed_by_id", sa.Integer(), nullable=True),
        sa.Column("closed_by_name", sa.String(length=255), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("visibility", sa.String(length=20), server_default="team", nullable=False),
        sa.Column("history", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("company_id", "mine_id", "key", name="uq_fuel_anomalies_tenant_key"),
    )
    op.create_index("ix_fuel_anomalies_tenant_status", "fuel_anomalies", ["company_id", "mine_id", "status"])

    op.create_table(
        "fuel_monthly_plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("litres", sa.Numeric(14, 1), nullable=False),
        sa.Column("set_by_name", sa.String(length=255), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("company_id", "mine_id", "month", name="uq_fuel_monthly_plans_tenant_month"),
    )


def downgrade():
    op.drop_table("fuel_monthly_plans")
    op.drop_index("ix_fuel_anomalies_tenant_status", table_name="fuel_anomalies")
    op.drop_table("fuel_anomalies")
