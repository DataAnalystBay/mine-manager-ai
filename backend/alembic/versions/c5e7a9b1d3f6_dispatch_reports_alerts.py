"""dispatch D4: shift report, shift close, handover notes, alerts, email log

Revision ID: c5e7a9b1d3f6
Revises: b3d5f7a9c1e4
Create Date: 2026-11-11

Mine Dispatch V1, Phase D4 (tech plan section 2.4, migration DM3b).
Five new Dispatch tables and one nullable settings column
(dispatch_settings.report_approver_roles, decision D8 kept in Setup).
Nothing outside Dispatch changes.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c5e7a9b1d3f6"
down_revision: Union[str, Sequence[str], None] = "b3d5f7a9c1e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _tenant():
    return [
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("mine_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["company_settings.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["mine_id"], ["mine_settings.id"], ondelete="RESTRICT"),
    ]


def upgrade() -> None:
    op.add_column("dispatch_settings", sa.Column("report_approver_roles", sa.JSON(), nullable=True))

    op.create_table(
        "dispatch_shift_closes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shift_id", sa.Integer(), nullable=False),
        sa.Column("loader_equipment_id", sa.Integer(), nullable=False),
        sa.Column("checker_user_id", sa.Integer(), nullable=True),
        sa.Column("checker_name", sa.String(length=255), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("counts", sa.JSON(), nullable=False),
        sa.Column("server_counts", sa.JSON(), nullable=False),
        sa.Column("confirmed", sa.Boolean(), nullable=False),
        sa.Column("device_id", sa.String(length=64), nullable=True),
        sa.Column("client_uuid", sa.String(length=64), nullable=True),
        *_tenant(),
        sa.ForeignKeyConstraint(["shift_id"], ["dispatch_shifts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["loader_equipment_id"], ["equipment.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "mine_id", "client_uuid", name="uq_dispatch_shift_closes_tenant_client_uuid"),
    )
    op.create_index(op.f("ix_dispatch_shift_closes_id"), "dispatch_shift_closes", ["id"], unique=False)
    op.create_index("ix_dispatch_shift_closes_shift", "dispatch_shift_closes", ["company_id", "mine_id", "shift_id"], unique=False)

    op.create_table(
        "dispatch_handover_notes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shift_id", sa.Integer(), nullable=False),
        sa.Column("author_user_id", sa.Integer(), nullable=True),
        sa.Column("author_name", sa.String(length=255), nullable=True),
        sa.Column("author_role", sa.String(length=20), nullable=False),
        sa.Column("equipment_id", sa.Integer(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("client_uuid", sa.String(length=64), nullable=True),
        *_tenant(),
        sa.ForeignKeyConstraint(["shift_id"], ["dispatch_shifts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["equipment_id"], ["equipment.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "mine_id", "client_uuid", name="uq_dispatch_handover_notes_tenant_client_uuid"),
    )
    op.create_index(op.f("ix_dispatch_handover_notes_id"), "dispatch_handover_notes", ["id"], unique=False)
    op.create_index("ix_dispatch_handover_notes_shift", "dispatch_handover_notes", ["company_id", "mine_id", "shift_id"], unique=False)

    op.create_table(
        "dispatch_shift_reports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("shift_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=True),
        sa.Column("approved_by_user_id", sa.Integer(), nullable=True),
        sa.Column("approved_by_name", sa.String(length=255), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("returned_reason", sa.Text(), nullable=True),
        sa.Column("returned_by_name", sa.String(length=255), nullable=True),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("changed_after_approval", sa.Boolean(), nullable=False),
        sa.Column("changes", sa.JSON(), nullable=False),
        sa.Column("emailed_at", sa.DateTime(timezone=True), nullable=True),
        *_tenant(),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["shift_id"], ["dispatch_shifts.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "mine_id", "shift_id", name="uq_dispatch_shift_reports_tenant_shift"),
    )
    op.create_index(op.f("ix_dispatch_shift_reports_id"), "dispatch_shift_reports", ["id"], unique=False)

    op.create_table(
        "dispatch_alerts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("rule_key", sa.String(length=40), nullable=False),
        sa.Column("shift_id", sa.Integer(), nullable=True),
        sa.Column("subject_type", sa.String(length=20), nullable=False),
        sa.Column("subject_id", sa.String(length=64), nullable=False),
        sa.Column("subject_label", sa.String(length=120), nullable=True),
        sa.Column("dedupe_key", sa.String(length=200), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("raised_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cleared_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_by_user_id", sa.Integer(), nullable=True),
        sa.Column("acknowledged_by_name", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("notify_status", sa.String(length=20), nullable=False),
        sa.Column("last_notified_at", sa.DateTime(timezone=True), nullable=True),
        *_tenant(),
        sa.ForeignKeyConstraint(["shift_id"], ["dispatch_shifts.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_dispatch_alerts_id"), "dispatch_alerts", ["id"], unique=False)
    op.create_index("ix_dispatch_alerts_tenant_status", "dispatch_alerts", ["company_id", "mine_id", "status"], unique=False)
    op.create_index("ix_dispatch_alerts_dedupe", "dispatch_alerts", ["company_id", "mine_id", "dedupe_key"], unique=False)

    op.create_table(
        "dispatch_email_log",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("period_key", sa.String(length=40), nullable=False),
        sa.Column("automatic", sa.Boolean(), nullable=False),
        sa.Column("recipients", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("subject", sa.String(length=255), nullable=True),
        sa.Column("sent_by_name", sa.String(length=255), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        *_tenant(),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_dispatch_email_log_id"), "dispatch_email_log", ["id"], unique=False)
    op.create_index("ix_dispatch_email_log_tenant_kind", "dispatch_email_log", ["company_id", "mine_id", "kind", "period_key"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_dispatch_email_log_tenant_kind", table_name="dispatch_email_log")
    op.drop_index(op.f("ix_dispatch_email_log_id"), table_name="dispatch_email_log")
    op.drop_table("dispatch_email_log")
    op.drop_index("ix_dispatch_alerts_dedupe", table_name="dispatch_alerts")
    op.drop_index("ix_dispatch_alerts_tenant_status", table_name="dispatch_alerts")
    op.drop_index(op.f("ix_dispatch_alerts_id"), table_name="dispatch_alerts")
    op.drop_table("dispatch_alerts")
    op.drop_index(op.f("ix_dispatch_shift_reports_id"), table_name="dispatch_shift_reports")
    op.drop_table("dispatch_shift_reports")
    op.drop_index("ix_dispatch_handover_notes_shift", table_name="dispatch_handover_notes")
    op.drop_index(op.f("ix_dispatch_handover_notes_id"), table_name="dispatch_handover_notes")
    op.drop_table("dispatch_handover_notes")
    op.drop_index("ix_dispatch_shift_closes_shift", table_name="dispatch_shift_closes")
    op.drop_index(op.f("ix_dispatch_shift_closes_id"), table_name="dispatch_shift_closes")
    op.drop_table("dispatch_shift_closes")
    with op.batch_alter_table("dispatch_settings") as batch:
        batch.drop_column("report_approver_roles")
