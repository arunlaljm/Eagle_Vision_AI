"""persist demo generator runs and synthetic label provenance

Revision ID: e1c3f6a8b2d4
Revises: 9c4d2e7a1b6f
Create Date: 2026-12-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e1c3f6a8b2d4"
down_revision: Union[str, None] = "9c4d2e7a1b6f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column("synthetic_label_source", sa.String(length=80), nullable=True)
    )
    op.create_table(
        "simulation_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "created_by_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True
        ),
        sa.Column("scenario", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("transaction_count", sa.Integer(), nullable=False),
        sa.Column(
            "processed_transactions",
            sa.Integer(),
            nullable=False,
            server_default="0"
        ),
        sa.Column(
            "failed_transactions",
            sa.Integer(),
            nullable=False,
            server_default="0"
        ),
        sa.Column("account_count", sa.Integer(), nullable=False),
        sa.Column("accounts_created", sa.Integer(), nullable=False),
        sa.Column("interval_ms", sa.Integer(), nullable=False),
        sa.Column("participants", sa.JSON(), nullable=False),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("last_transaction_id", sa.String(length=36), nullable=True),
        sa.Column("active_slot", sa.Integer(), nullable=True, unique=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False
        )
    )
    op.create_index(
        "ix_simulation_runs_status",
        "simulation_runs",
        ["status"]
    )


def downgrade() -> None:
    op.drop_index("ix_simulation_runs_status", table_name="simulation_runs")
    op.drop_table("simulation_runs")
    op.drop_column("transactions", "synthetic_label_source")
