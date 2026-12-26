"""persist synthetic transaction scenario labels

Revision ID: 9c4d2e7a1b6f
Revises: c8e3f7a912bd
Create Date: 2026-12-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9c4d2e7a1b6f"
down_revision: Union[str, None] = "c8e3f7a912bd"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("transactions", sa.Column(
        "synthetic_scenario", sa.String(length=32), nullable=True
    ))
    op.add_column("transactions", sa.Column(
        "synthetic_ground_truth", sa.Boolean(), nullable=True
    ))


def downgrade() -> None:
    op.drop_column("transactions", "synthetic_ground_truth")
    op.drop_column("transactions", "synthetic_scenario")
