"""fuel phase 2: deliveries, transfers, shift closes, imports

Revision ID: b9e2d4c6a8f1
Revises: f3a91c7d5b20
Create Date: 2026-11-10

Fuel Management V1, Phase 2 (Target Design boards 03, M5, M6, 07).
"""
from alembic import op
import sqlalchemy as sa


revision = "b9e2d4c6a8f1"
down_revision = "f3a91c7d5b20"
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
    op.add_column(
        "fuel_settings",
        sa.Column("delivery_tolerance_pct", sa.Numeric(5, 2), server_default="0.5", nullable=False),
    )

    op.add_column("fuel_transactions", sa.Column("vehicle_plate", sa.String(length=30), nullable=True))
    op.add_column("fuel_transactions", sa.Column("driver_name", sa.String(length=120), nullable=True))
    op.add_column(
        "fuel_transactions",
        sa.Column(
            "dip_before_id",
            sa.Integer(),
            sa.ForeignKey("fuel_tank_dips.id", ondelete="SET NULL", name="fk_fuel_transactions_dip_before"),
            nullable=True,
        ),
    )
    op.add_column(
        "fuel_transactions",
        sa.Column(
            "dip_after_id",
            sa.Integer(),
            sa.ForeignKey("fuel_tank_dips.id", ondelete="SET NULL", name="fk_fuel_transactions_dip_after"),
            nullable=True,
        ),
    )

    op.add_column("fuel_tank_dips", sa.Column("import_batch_id", sa.Integer(), nullable=True))
    op.add_column(
        "fuel_tank_dips",
        sa.Column("is_void", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )

    op.create_table(
        "fuel_shift_closes",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("attendant_user_id", sa.Integer(), nullable=True),
        sa.Column("attendant_name", sa.String(length=255), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("handover_to_user_id", sa.Integer(), nullable=True),
        sa.Column("handover_to_name", sa.String(length=255), nullable=True),
        sa.Column("lines", sa.JSON(), nullable=False),
        sa.Column("fills", sa.Integer(), server_default="0", nullable=False),
        sa.Column("litres", sa.Numeric(12, 1), server_default="0", nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_fuel_shift_closes_tenant", "fuel_shift_closes", ["company_id", "mine_id"])
    op.create_index("ix_fuel_shift_closes_attendant", "fuel_shift_closes", ["attendant_user_id", "closed_at"])

    op.create_table(
        "fuel_import_batches",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("dataset", sa.String(length=20), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("columns", sa.JSON(), nullable=False),
        sa.Column("rows", sa.JSON(), nullable=False),
        sa.Column("mapping", sa.JSON(), nullable=True),
        sa.Column("options", sa.JSON(), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_by_name", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("undone_by_name", sa.String(length=255), nullable=True),
    )
    op.create_index("ix_fuel_import_batches_tenant", "fuel_import_batches", ["company_id", "mine_id"])

    op.create_table(
        "fuel_import_aliases",
        sa.Column("id", sa.Integer(), primary_key=True),
        *_tenant_columns(),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("raw_value", sa.String(length=120), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint(
            "company_id", "mine_id", "kind", "raw_value",
            name="uq_fuel_import_aliases_tenant_value",
        ),
    )


def downgrade():
    op.drop_table("fuel_import_aliases")
    op.drop_index("ix_fuel_import_batches_tenant", table_name="fuel_import_batches")
    op.drop_table("fuel_import_batches")
    op.drop_index("ix_fuel_shift_closes_attendant", table_name="fuel_shift_closes")
    op.drop_index("ix_fuel_shift_closes_tenant", table_name="fuel_shift_closes")
    op.drop_table("fuel_shift_closes")

    op.drop_column("fuel_tank_dips", "is_void")
    op.drop_column("fuel_tank_dips", "import_batch_id")

    op.drop_constraint("fk_fuel_transactions_dip_after", "fuel_transactions", type_="foreignkey")
    op.drop_constraint("fk_fuel_transactions_dip_before", "fuel_transactions", type_="foreignkey")
    op.drop_column("fuel_transactions", "dip_after_id")
    op.drop_column("fuel_transactions", "dip_before_id")
    op.drop_column("fuel_transactions", "driver_name")
    op.drop_column("fuel_transactions", "vehicle_plate")

    op.drop_column("fuel_settings", "delivery_tolerance_pct")
