"""add indexes for transaction history and graph reads

Revision ID: c8e3f7a912bd
Revises: f2a7c8d9e013
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op


revision: str = "c8e3f7a912bd"
down_revision: Union[str, None] = "f2a7c8d9e013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_tx_sender_src_type_created",
        "transactions",
        ["sender_account_id", "source", "transaction_type", "created_at"],
        unique=False
    )
    op.create_index(
        "ix_tx_source_type_status_created",
        "transactions",
        ["source", "transaction_type", "status", "created_at"],
        unique=False
    )


def downgrade() -> None:
    op.drop_index(
        "ix_tx_source_type_status_created",
        table_name="transactions"
    )
    op.drop_index(
        "ix_tx_sender_src_type_created",
        table_name="transactions"
    )
