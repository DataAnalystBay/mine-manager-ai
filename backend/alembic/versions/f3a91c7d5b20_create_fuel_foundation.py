"""create fuel foundation: module licensing, equipment registry, fuel tables

Revision ID: f3a91c7d5b20
Revises: b7d2e4f6a8c1
Create Date: 2026-11-10

Fuel Management V1, Phase 1 (Target Design canvas v17).
"""
from alembic import op
import sqlalchemy as sa


revision = "f3a91c7d5b20"
down_revision = "b7d2e4f6a8c1"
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


def _timestamps():
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade():
    op.create_table(
        "mine_modules",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("module_key", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column(
            "activated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("notes", sa.String(length=500), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint(
            "company_id", "mine_id", "module_key",
            name="uq_mine_modules_tenant_module",
        ),
    )
    op.create_index("ix_mine_modules_tenant", "mine_modules", ["company_id", "mine_id"])

    op.create_table(
        "equipment",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=True),
        sa.Column("equipment_class", sa.String(length=30), server_default="other", nullable=False),
        sa.Column("fuel_tank_l", sa.Numeric(10, 1), nullable=True),
        sa.Column("usage_meter", sa.String(length=10), server_default="hours", nullable=False),
        sa.Column("baseline_lph", sa.Numeric(8, 2), nullable=True),
        sa.Column("baseline_source", sa.String(length=20), nullable=True),
        sa.Column("telematics_ref", sa.String(length=120), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("company_id", "mine_id", "code", name="uq_equipment_tenant_code"),
    )
    op.create_index("ix_equipment_tenant", "equipment", ["company_id", "mine_id"])

    op.create_table(
        "fuel_tanks",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=True),
        sa.Column("kind", sa.String(length=20), server_default="storage", nullable=False),
        sa.Column("capacity_l", sa.Numeric(12, 1), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("company_id", "mine_id", "code", name="uq_fuel_tanks_tenant_code"),
    )
    op.create_index("ix_fuel_tanks_tenant", "fuel_tanks", ["company_id", "mine_id"])

    op.create_table(
        "fuel_tank_calibrations",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column(
            "tank_id",
            sa.Integer(),
            sa.ForeignKey("fuel_tanks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("points", sa.JSON(), nullable=False),
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Integer(), nullable=True),
        sa.Column("uploaded_by_name", sa.String(length=255), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint(
            "tank_id", "version",
            name="uq_fuel_tank_calibrations_tank_version",
        ),
    )
    op.create_index(
        "ix_fuel_tank_calibrations_tenant",
        "fuel_tank_calibrations",
        ["company_id", "mine_id"],
    )

    op.create_table(
        "fuel_prices",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("fuel_type", sa.String(length=30), server_default="diesel", nullable=False),
        sa.Column("price_per_l", sa.Numeric(12, 2), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_by_name", sa.String(length=255), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint(
            "company_id", "mine_id", "fuel_type", "effective_from",
            name="uq_fuel_prices_tenant_type_date",
        ),
    )
    op.create_index("ix_fuel_prices_tenant", "fuel_prices", ["company_id", "mine_id"])

    op.create_table(
        "fuel_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("stock_tolerance_pct", sa.Numeric(5, 2), server_default="0.5", nullable=False),
        sa.Column("lph_alert_pct", sa.Numeric(5, 1), server_default="15", nullable=False),
        sa.Column("lph_alert_days", sa.Integer(), server_default="3", nullable=False),
        sa.Column("duplicate_window_min", sa.Integer(), server_default="10", nullable=False),
        sa.Column("late_entry_hours", sa.Integer(), server_default="24", nullable=False),
        sa.Column("savings_min_days_after", sa.Integer(), server_default="7", nullable=False),
        sa.Column(
            "operator_pin_required",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "timezone",
            sa.String(length=50),
            server_default="Asia/Ulaanbaatar",
            nullable=False,
        ),
        *_timestamps(),
        sa.UniqueConstraint("company_id", "mine_id", name="uq_fuel_settings_tenant"),
    )

    op.create_table(
        "fuel_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("txn_type", sa.String(length=20), server_default="fill", nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "equipment_id",
            sa.Integer(),
            sa.ForeignKey("equipment.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "tank_id",
            sa.Integer(),
            sa.ForeignKey("fuel_tanks.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "dest_tank_id",
            sa.Integer(),
            sa.ForeignKey("fuel_tanks.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("litres", sa.Numeric(12, 1), nullable=False),
        sa.Column("hour_meter", sa.Numeric(12, 1), nullable=True),
        sa.Column("odometer", sa.Numeric(12, 1), nullable=True),
        sa.Column("meter_broken", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("operator_ref", sa.String(length=120), nullable=True),
        sa.Column("supplier", sa.String(length=120), nullable=True),
        sa.Column("reference", sa.String(length=120), nullable=True),
        sa.Column("invoiced_l", sa.Numeric(12, 1), nullable=True),
        sa.Column("fuel_temperature_c", sa.Numeric(5, 1), nullable=True),
        sa.Column("attendant_user_id", sa.Integer(), nullable=True),
        sa.Column("attendant_name", sa.String(length=255), nullable=True),
        sa.Column("source", sa.String(length=20), server_default="web", nullable=False),
        sa.Column("import_batch_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="validated", nullable=False),
        sa.Column("flags", sa.JSON(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_fuel_transactions_tenant", "fuel_transactions", ["company_id", "mine_id"])
    op.create_index(
        "ix_fuel_transactions_tenant_time",
        "fuel_transactions",
        ["company_id", "mine_id", "occurred_at"],
    )
    op.create_index(
        "ix_fuel_transactions_equipment_time",
        "fuel_transactions",
        ["equipment_id", "occurred_at"],
    )

    op.create_table(
        "fuel_transaction_revisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column(
            "transaction_id",
            sa.Integer(),
            sa.ForeignKey("fuel_transactions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("before", sa.JSON(), nullable=False),
        sa.Column("after", sa.JSON(), nullable=False),
        sa.Column("changed_by_user_id", sa.Integer(), nullable=True),
        sa.Column("changed_by_name", sa.String(length=255), nullable=True),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_fuel_transaction_revisions_tenant",
        "fuel_transaction_revisions",
        ["company_id", "mine_id"],
    )
    op.create_index(
        "ix_fuel_transaction_revisions_transaction",
        "fuel_transaction_revisions",
        ["transaction_id"],
    )

    op.create_table(
        "fuel_tank_dips",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column(
            "tank_id",
            sa.Integer(),
            sa.ForeignKey("fuel_tanks.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("measured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dip_cm", sa.Numeric(8, 1), nullable=True),
        sa.Column("litres", sa.Numeric(12, 1), nullable=False),
        sa.Column("calibration_version", sa.Integer(), nullable=True),
        sa.Column("water_found", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("measured_by_user_id", sa.Integer(), nullable=True),
        sa.Column("measured_by_name", sa.String(length=255), nullable=True),
        sa.Column("source", sa.String(length=20), server_default="phone", nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_fuel_tank_dips_tenant", "fuel_tank_dips", ["company_id", "mine_id"])
    op.create_index("ix_fuel_tank_dips_tank_time", "fuel_tank_dips", ["tank_id", "measured_at"])


def downgrade():
    op.drop_index("ix_fuel_tank_dips_tank_time", table_name="fuel_tank_dips")
    op.drop_index("ix_fuel_tank_dips_tenant", table_name="fuel_tank_dips")
    op.drop_table("fuel_tank_dips")

    op.drop_index(
        "ix_fuel_transaction_revisions_transaction",
        table_name="fuel_transaction_revisions",
    )
    op.drop_index(
        "ix_fuel_transaction_revisions_tenant",
        table_name="fuel_transaction_revisions",
    )
    op.drop_table("fuel_transaction_revisions")

    op.drop_index("ix_fuel_transactions_equipment_time", table_name="fuel_transactions")
    op.drop_index("ix_fuel_transactions_tenant_time", table_name="fuel_transactions")
    op.drop_index("ix_fuel_transactions_tenant", table_name="fuel_transactions")
    op.drop_table("fuel_transactions")

    op.drop_table("fuel_settings")

    op.drop_index("ix_fuel_prices_tenant", table_name="fuel_prices")
    op.drop_table("fuel_prices")

    op.drop_index("ix_fuel_tank_calibrations_tenant", table_name="fuel_tank_calibrations")
    op.drop_table("fuel_tank_calibrations")

    op.drop_index("ix_fuel_tanks_tenant", table_name="fuel_tanks")
    op.drop_table("fuel_tanks")

    op.drop_index("ix_equipment_tenant", table_name="equipment")
    op.drop_table("equipment")

    op.drop_index("ix_mine_modules_tenant", table_name="mine_modules")
    op.drop_table("mine_modules")
