"""fuel phase 5: planning, offline fills, feed and telematics

Revision ID: e6b8d0f2a4c5
Revises: d5a7c9e1f3b4
Create Date: 2026-11-11

Fuel Management V1, Phase 5 (Target Design board 09, offline M1/M2,
connectors).
"""
from alembic import op
import sqlalchemy as sa


revision = "e6b8d0f2a4c5"
down_revision = "d5a7c9e1f3b4"
branch_labels = None
depends_on = None


def _tenant_columns():
    return [
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("company_settings.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("mine_id", sa.Integer(), sa.ForeignKey("mine_settings.id", ondelete="RESTRICT"), nullable=False),
    ]


def upgrade():
    op.add_column("fuel_transactions", sa.Column("client_ref", sa.String(length=64), nullable=True))
    op.add_column("fuel_transactions", sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=True))
    op.create_unique_constraint(
        "uq_fuel_transactions_client_ref", "fuel_transactions", ["company_id", "mine_id", "client_ref"]
    )

    op.add_column("fuel_settings", sa.Column("safety_stock_l", sa.Numeric(12, 1), nullable=True))
    op.add_column("fuel_settings", sa.Column("supplier_lead_days", sa.Integer(), server_default="2", nullable=False))
    op.add_column("fuel_settings", sa.Column("order_size_l", sa.Numeric(12, 1), server_default="18000", nullable=False))
    op.add_column("fuel_settings", sa.Column("default_supplier", sa.String(length=120), nullable=True))

    op.create_table(
        "fuel_feed_keys",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("key_prefix", sa.String(length=16), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by_name", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("key_hash", name="uq_fuel_feed_keys_hash"),
    )

    op.create_table(
        "fuel_feed_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("source", sa.String(length=60), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("external_id", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("record_type", sa.String(length=20), nullable=True),
        sa.Column("record_id", sa.Integer(), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("company_id", "mine_id", "source", "kind", "external_id", name="uq_fuel_feed_events_external"),
    )
    op.create_index("ix_fuel_feed_events_tenant_time", "fuel_feed_events", ["company_id", "mine_id", "received_at"])

    op.create_table(
        "fuel_telematics_readings",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("equipment_id", sa.Integer(), sa.ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("engine_hours", sa.Numeric(12, 1), nullable=True),
        sa.Column("odometer_km", sa.Numeric(12, 1), nullable=True),
        sa.Column("fuel_level_l", sa.Numeric(12, 1), nullable=True),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_fuel_telematics_unit_time", "fuel_telematics_readings", ["company_id", "mine_id", "equipment_id", "at"])

    op.create_table(
        "fuel_connectors",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("host", sa.String(length=255), nullable=True),
        sa.Column("match_by", sa.String(length=10), server_default="name", nullable=False),
        sa.Column("fuel_sensor", sa.String(length=120), nullable=True),
        sa.Column("token_encrypted", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="new", nullable=False),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=300), nullable=True),
        sa.Column("updated_by_name", sa.String(length=255), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("company_id", "mine_id", "kind", name="uq_fuel_connectors_tenant_kind"),
    )


def downgrade():
    op.drop_table("fuel_connectors")
    op.drop_index("ix_fuel_telematics_unit_time", table_name="fuel_telematics_readings")
    op.drop_table("fuel_telematics_readings")
    op.drop_index("ix_fuel_feed_events_tenant_time", table_name="fuel_feed_events")
    op.drop_table("fuel_feed_events")
    op.drop_table("fuel_feed_keys")
    for column in ("default_supplier", "order_size_l", "supplier_lead_days", "safety_stock_l"):
        op.drop_column("fuel_settings", column)
    op.drop_constraint("uq_fuel_transactions_client_ref", "fuel_transactions", type_="unique")
    op.drop_column("fuel_transactions", "recorded_at")
    op.drop_column("fuel_transactions", "client_ref")
