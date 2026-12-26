"""raise the default daily transfer limit to five lakh

Revision ID: a8f3c1d9e6b2
Revises: f4a6c8e0b2d1
Create Date: 2026-12-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a8f3c1d9e6b2"
down_revision: Union[str, None] = "f4a6c8e0b2d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE accounts SET daily_transfer_limit = 500000.00 "
            "WHERE daily_transfer_limit = 100000.00"
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE accounts SET daily_transfer_limit = 100000.00 "
            "WHERE daily_transfer_limit = 500000.00"
        )
    )
