"""add master administrator flag

Revision ID: a6d32f4180b1
Revises: 892b3ab6154b
Create Date: 2026-12-18
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a6d32f4180b1"
down_revision: Union[str, None] = "892b3ab6154b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "is_master_admin",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False
        )
    )


def downgrade() -> None:
    op.drop_column("users", "is_master_admin")
