"""add account type

Revision ID: d7a2c1b8e4f0
Revises: c49d8a31e0f2
Create Date: 2026-12-21
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d7a2c1b8e4f0"
down_revision: Union[str, None] = "c49d8a31e0f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column(
            "account_type",
            sa.String(length=32),
            nullable=False,
            server_default="VIRTUAL"
        )
    )


def downgrade() -> None:
    op.drop_column("accounts", "account_type")
