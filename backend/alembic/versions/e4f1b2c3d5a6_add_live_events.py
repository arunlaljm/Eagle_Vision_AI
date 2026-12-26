"""add persisted live events

Revision ID: e4f1b2c3d5a6
Revises: d7a2c1b8e4f0
Create Date: 2026-12-21
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e4f1b2c3d5a6"
down_revision: Union[str, None] = "d7a2c1b8e4f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "live_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_id", sa.String(length=36), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("entity_id", sa.String(length=80), nullable=False),
        sa.Column("customer_user_id", sa.String(length=36), nullable=True),
        sa.Column("staff_visible", sa.Boolean(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["customer_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id")
    )
    op.create_index("ix_live_events_event_id", "live_events", ["event_id"], unique=True)
    op.create_index("ix_live_events_event_type", "live_events", ["event_type"], unique=False)
    op.create_index("ix_live_events_entity_id", "live_events", ["entity_id"], unique=False)
    op.create_index("ix_live_events_customer_user_id", "live_events", ["customer_user_id"], unique=False)
    op.create_index("ix_live_events_created_at", "live_events", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_live_events_created_at", table_name="live_events")
    op.drop_index("ix_live_events_customer_user_id", table_name="live_events")
    op.drop_index("ix_live_events_entity_id", table_name="live_events")
    op.drop_index("ix_live_events_event_type", table_name="live_events")
    op.drop_index("ix_live_events_event_id", table_name="live_events")
    op.drop_table("live_events")
