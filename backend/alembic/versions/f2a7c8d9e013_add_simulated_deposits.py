"""allow external simulated deposit ledger entries

Revision ID: f2a7c8d9e013
Revises: e4f1b2c3d5a6
Create Date: 2026-12-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2a7c8d9e013"
down_revision: Union[str, None] = "e4f1b2c3d5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column(
            "source",
            sa.String(length=20),
            nullable=False,
            server_default="PRODUCTION"
        )
    )
    op.execute(
        "UPDATE transactions SET source = 'SIMULATION' "
        "WHERE idempotency_key LIKE 'sim:%'"
    )
    if "ledger_entries" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "ledger_entries",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("transaction_id", sa.String(length=36), nullable=False),
            sa.Column("account_id", sa.Integer(), nullable=True),
            sa.Column("side", sa.String(length=6), nullable=False),
            sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
            sa.Column("balance_after", sa.Numeric(precision=18, scale=2), nullable=False),
            sa.Column("entry_type", sa.String(length=24), nullable=False),
            sa.Column("reversal_of_entry_id", sa.String(length=36), nullable=True),
            sa.Column("reference", sa.String(length=40), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False
            ),
            sa.ForeignKeyConstraint(
                ["account_id"], ["accounts.id"]
            ),
            sa.ForeignKeyConstraint(
                ["reversal_of_entry_id"], ["ledger_entries.id"]
            ),
            sa.ForeignKeyConstraint(
                ["transaction_id"],
                ["transactions.id"],
                ondelete="CASCADE"
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "transaction_id",
                "account_id",
                "side",
                name="uq_ledger_transaction_account_side"
            )
        )
        op.create_index(
            "ix_ledger_entries_account_id",
            "ledger_entries",
            ["account_id"],
            unique=False
        )
        op.create_index(
            "ix_ledger_entries_created_at",
            "ledger_entries",
            ["created_at"],
            unique=False
        )
        op.create_index(
            "ix_ledger_entries_transaction_id",
            "ledger_entries",
            ["transaction_id"],
            unique=False
        )
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.alter_column(
            "sender_account_id",
            existing_type=sa.Integer(),
            nullable=True
        )
    with op.batch_alter_table("ledger_entries") as batch_op:
        batch_op.alter_column(
            "account_id",
            existing_type=sa.Integer(),
            nullable=True
        )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.execute(
        sa.text(
            "SELECT count(*) FROM transactions "
            "WHERE sender_account_id IS NULL"
        )
    ).scalar_one() or connection.execute(
        sa.text("SELECT count(*) FROM ledger_entries WHERE account_id IS NULL")
    ).scalar_one():
        raise RuntimeError(
            "Cannot downgrade while simulated deposit records use external ledger entries."
        )
    op.drop_column("transactions", "source")
    with op.batch_alter_table("ledger_entries") as batch_op:
        batch_op.alter_column(
            "account_id",
            existing_type=sa.Integer(),
            nullable=False
        )
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.alter_column(
            "sender_account_id",
            existing_type=sa.Integer(),
            nullable=False
        )
