"""dispatch D0: Mine Dispatch fields on the shared equipment registry

Revision ID: e6b8d0f2a4c7
Revises: d5a7c9e1f3b4
Create Date: 2026-11-11

Mine Dispatch V1, Phase D0 (tech plan decision T2): three optional
columns on the shared `equipment` table, so Dispatch reuses the
registry Fuel built instead of keeping its own list.
"""
from alembic import op
import sqlalchemy as sa


revision = "e6b8d0f2a4c7"
down_revision = "d5a7c9e1f3b4"
branch_labels = None
depends_on = None


def upgrade():
    # haul | load | support; null = not used by Dispatch.
    op.add_column(
        "equipment",
        sa.Column("dispatch_role", sa.String(length=20), nullable=True),
    )
    # Rated payload (t): checks load factors, never a tonnage fallback.
    op.add_column(
        "equipment",
        sa.Column("nominal_payload_t", sa.Numeric(8, 1), nullable=True),
    )
    op.add_column(
        "equipment",
        sa.Column(
            "has_driver_phone",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_equipment_dispatch_role",
        "equipment",
        "dispatch_role IS NULL OR dispatch_role IN ('haul', 'load', 'support')",
    )


def downgrade():
    op.drop_constraint("ck_equipment_dispatch_role", "equipment", type_="check")
    op.drop_column("equipment", "has_driver_phone")
    op.drop_column("equipment", "nominal_payload_t")
    op.drop_column("equipment", "dispatch_role")
