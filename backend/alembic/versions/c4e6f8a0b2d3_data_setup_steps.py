"""data management v2: first-day setup steps marked done by hand

Revision ID: c4e6f8a0b2d3
Revises: b3d5f7a9c1e2
Create Date: 2026-11-13

Data Management Phase 1 v2 (Target Design v1, board 03). The six setup
steps of a new site are worked out from its data; this table only keeps
the ones a manager marked done by hand, such as starting without history
or the first-week check.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4e6f8a0b2d3"
down_revision: Union[str, Sequence[str], None] = "b3d5f7a9c1e2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "data_setup_steps",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("company_settings.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("mine_id", sa.Integer(), sa.ForeignKey("mine_settings.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("step", sa.String(30), nullable=False),
        sa.Column("done_by_name", sa.String(255), nullable=True),
        sa.Column("done_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("company_id", "mine_id", "step", name="uq_data_setup_steps_step"),
    )
    op.create_index("ix_data_setup_steps_id", "data_setup_steps", ["id"])


def downgrade() -> None:
    op.drop_index("ix_data_setup_steps_id", table_name="data_setup_steps")
    op.drop_table("data_setup_steps")
