"""dispatch D1: settings and master data

Revision ID: f7c9e1a3b5d8
Revises: e6b8d0f2a4c7
Create Date: 2026-11-11

Mine Dispatch V1, Phase D1 (tech plan section 2.1, migration DM1):
site settings, shift patterns, crews, materials, dated load factors,
load and dump points, routes, delay reasons and alert rules.
Defaults are created per site by app/services/dispatch/defaults.py,
not seeded here.
"""
from alembic import op
import sqlalchemy as sa


revision = "f7c9e1a3b5d8"
down_revision = "e6b8d0f2a4c7"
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
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def _id():
    return sa.Column("id", sa.Integer(), primary_key=True)


def upgrade():
    op.create_table(
        "dispatch_settings",
        _id(),
        *_tenant_columns(),
        sa.Column("timezone", sa.String(length=50), server_default="Asia/Ulaanbaatar", nullable=False),
        sa.Column("checker_undo_minutes", sa.Integer(), server_default="2", nullable=False),
        sa.Column("min_load_interval_min", sa.Numeric(5, 1), server_default="3.0", nullable=False),
        sa.Column("radio_match_window_min", sa.Integer(), server_default="5", nullable=False),
        sa.Column("report_approval_minutes", sa.Integer(), server_default="30", nullable=False),
        sa.Column("morning_email_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("morning_email_time", sa.String(length=5), server_default="08:15", nullable=False),
        sa.Column("morning_email_roles", sa.JSON(), nullable=True),
        sa.Column("alert_repeat_minutes", sa.Integer(), server_default="15", nullable=False),
        sa.Column("crew_rotation_days", sa.Integer(), server_default="14", nullable=False),
        sa.Column("crew_rotation_anchor", sa.Date(), nullable=True),
        sa.Column("report_language", sa.String(length=5), server_default="mn", nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("company_id", "mine_id", name="uq_dispatch_settings_tenant"),
    )
    op.create_index("ix_dispatch_settings_id", "dispatch_settings", ["id"])

    op.create_table(
        "dispatch_shift_patterns",
        _id(),
        *_tenant_columns(),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("name_en", sa.String(length=120), nullable=True),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("sort", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("company_id", "mine_id", "code", name="uq_dispatch_shift_patterns_tenant_code"),
    )
    op.create_index("ix_dispatch_shift_patterns_id", "dispatch_shift_patterns", ["id"])
    op.create_index("ix_dispatch_shift_patterns_tenant", "dispatch_shift_patterns", ["company_id", "mine_id"])

    op.create_table(
        "dispatch_crews",
        _id(),
        *_tenant_columns(),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("company_id", "mine_id", "code", name="uq_dispatch_crews_tenant_code"),
    )
    op.create_index("ix_dispatch_crews_id", "dispatch_crews", ["id"])
    op.create_index("ix_dispatch_crews_tenant", "dispatch_crews", ["company_id", "mine_id"])

    op.create_table(
        "dispatch_materials",
        _id(),
        *_tenant_columns(),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("name_en", sa.String(length=120), nullable=True),
        sa.Column("kind", sa.String(length=20), server_default="other", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("company_id", "mine_id", "code", name="uq_dispatch_materials_tenant_code"),
    )
    op.create_index("ix_dispatch_materials_id", "dispatch_materials", ["id"])
    op.create_index("ix_dispatch_materials_tenant", "dispatch_materials", ["company_id", "mine_id"])

    op.create_table(
        "dispatch_load_factors",
        _id(),
        *_tenant_columns(),
        sa.Column(
            "material_id",
            sa.Integer(),
            sa.ForeignKey("dispatch_materials.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("truck_model", sa.String(length=120), nullable=False),
        sa.Column("tonnes", sa.Numeric(8, 2), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=False),
        sa.Column("source", sa.String(length=255), nullable=True),
        sa.Column("sample_trips", sa.Integer(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_by_name", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("is_void", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("void_reason", sa.Text(), nullable=True),
        sa.Column("voided_by_name", sa.String(length=255), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        # One active row per material, model and date is enforced in the
        # service, so a voided row can be re-entered.
    )
    op.create_index("ix_dispatch_load_factors_id", "dispatch_load_factors", ["id"])
    op.create_index("ix_dispatch_load_factors_tenant", "dispatch_load_factors", ["company_id", "mine_id"])
    op.create_index(
        "ix_dispatch_load_factors_lookup",
        "dispatch_load_factors",
        ["material_id", "truck_model", "valid_from"],
    )

    op.create_table(
        "dispatch_points",
        _id(),
        *_tenant_columns(),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("bench", sa.String(length=30), nullable=True),
        sa.Column("allowed_material_ids", sa.JSON(), nullable=True),
        sa.Column("capacity_tph", sa.Numeric(8, 1), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("status_note", sa.String(length=255), nullable=True),
        sa.Column("min_load_interval_min", sa.Numeric(5, 1), nullable=True),
        sa.Column("diagram_x", sa.Numeric(7, 2), nullable=True),
        sa.Column("diagram_y", sa.Numeric(7, 2), nullable=True),
        sa.Column("lat", sa.Numeric(10, 7), nullable=True),
        sa.Column("lon", sa.Numeric(10, 7), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("company_id", "mine_id", "code", name="uq_dispatch_points_tenant_code"),
    )
    op.create_index("ix_dispatch_points_id", "dispatch_points", ["id"])
    op.create_index("ix_dispatch_points_tenant", "dispatch_points", ["company_id", "mine_id"])

    op.create_table(
        "dispatch_routes",
        _id(),
        *_tenant_columns(),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=True),
        sa.Column(
            "from_point_id",
            sa.Integer(),
            sa.ForeignKey("dispatch_points.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "to_point_id",
            sa.Integer(),
            sa.ForeignKey("dispatch_points.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("distance_km", sa.Numeric(6, 2), nullable=True),
        sa.Column("cycle_min_minutes", sa.Numeric(6, 1), nullable=True),
        sa.Column("cycle_max_minutes", sa.Numeric(6, 1), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint(
            "company_id", "mine_id", "from_point_id", "to_point_id", "code",
            name="uq_dispatch_routes_tenant_points_code",
        ),
    )
    op.create_index("ix_dispatch_routes_id", "dispatch_routes", ["id"])
    op.create_index("ix_dispatch_routes_tenant", "dispatch_routes", ["company_id", "mine_id"])

    op.create_table(
        "dispatch_delay_reasons",
        _id(),
        *_tenant_columns(),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("name_en", sa.String(length=120), nullable=True),
        sa.Column("category", sa.String(length=20), nullable=False),
        sa.Column("recorded_by", sa.JSON(), nullable=False),
        sa.Column("is_computed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("notify_maintenance", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("note_required", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("sort", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("company_id", "mine_id", "code", name="uq_dispatch_delay_reasons_tenant_code"),
    )
    op.create_index("ix_dispatch_delay_reasons_id", "dispatch_delay_reasons", ["id"])
    op.create_index("ix_dispatch_delay_reasons_tenant", "dispatch_delay_reasons", ["company_id", "mine_id"])

    op.create_table(
        "dispatch_alert_rules",
        _id(),
        *_tenant_columns(),
        sa.Column("rule_key", sa.String(length=40), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("severity", sa.String(length=20), server_default="warning", nullable=False),
        sa.Column("recipient_roles", sa.JSON(), nullable=False),
        sa.Column("channels", sa.JSON(), nullable=False),
        sa.Column("requires", sa.String(length=20), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("company_id", "mine_id", "rule_key", name="uq_dispatch_alert_rules_tenant_key"),
    )
    op.create_index("ix_dispatch_alert_rules_id", "dispatch_alert_rules", ["id"])
    op.create_index("ix_dispatch_alert_rules_tenant", "dispatch_alert_rules", ["company_id", "mine_id"])


def downgrade():
    for table, indexes in (
        ("dispatch_alert_rules", ("ix_dispatch_alert_rules_tenant", "ix_dispatch_alert_rules_id")),
        ("dispatch_delay_reasons", ("ix_dispatch_delay_reasons_tenant", "ix_dispatch_delay_reasons_id")),
        ("dispatch_routes", ("ix_dispatch_routes_tenant", "ix_dispatch_routes_id")),
        ("dispatch_points", ("ix_dispatch_points_tenant", "ix_dispatch_points_id")),
        (
            "dispatch_load_factors",
            ("ix_dispatch_load_factors_lookup", "ix_dispatch_load_factors_tenant", "ix_dispatch_load_factors_id"),
        ),
        ("dispatch_materials", ("ix_dispatch_materials_tenant", "ix_dispatch_materials_id")),
        ("dispatch_crews", ("ix_dispatch_crews_tenant", "ix_dispatch_crews_id")),
        ("dispatch_shift_patterns", ("ix_dispatch_shift_patterns_tenant", "ix_dispatch_shift_patterns_id")),
        ("dispatch_settings", ("ix_dispatch_settings_id",)),
    ):
        for index in indexes:
            op.drop_index(index, table_name=table)
        op.drop_table(table)
