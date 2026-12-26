"""add customer display names and UPI IDs

Revision ID: c49d8a31e0f2
Revises: a6d32f4180b1
Create Date: 2026-12-19
"""
import re
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c49d8a31e0f2"
down_revision: Union[str, None] = "a6d32f4180b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("display_name", sa.String(length=100)))
    op.add_column("accounts", sa.Column("upi_id", sa.String(length=80)))

    connection = op.get_bind()
    connection.execute(sa.text(
        "UPDATE users SET display_name = username WHERE display_name IS NULL"
    ))
    rows = connection.execute(sa.text(
        "SELECT accounts.id, users.username FROM accounts "
        "JOIN users ON users.id = accounts.user_id"
    )).mappings()
    used_handles: set[str] = set()
    for row in rows:
        base = re.sub(r"[^a-z0-9]+", ".", row["username"].lower()).strip(".")
        base = base[:48].strip(".") or "customer"
        handle = f"{base}@vicebanks"
        suffix = 1
        while handle in used_handles:
            handle = f"{base}.{suffix}@vicebanks"
            suffix += 1
        used_handles.add(handle)
        connection.execute(
            sa.text("UPDATE accounts SET upi_id = :upi_id WHERE id = :id"),
            {"upi_id": handle, "id": row["id"]}
        )

    op.create_index("ix_accounts_upi_id", "accounts", ["upi_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_accounts_upi_id", table_name="accounts")
    op.drop_column("accounts", "upi_id")
    op.drop_column("users", "display_name")
