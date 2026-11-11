"""dispatch D5: extra email addresses per alert rule

Revision ID: d7f9b1c3e5a8
Revises: c5e7a9b1d3f6
Create Date: 2026-11-11

Mine Dispatch V1, Phase D5 (migration DM3c, decision D5-2). One nullable
column: dispatch_alert_rules.recipient_emails, for people who get an
alert by email but have no app role (maintenance lead, safety officer).
Nothing else changes.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d7f9b1c3e5a8"
down_revision: Union[str, Sequence[str], None] = "c5e7a9b1d3f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("dispatch_alert_rules", sa.Column("recipient_emails", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("dispatch_alert_rules") as batch:
        batch.drop_column("recipient_emails")
