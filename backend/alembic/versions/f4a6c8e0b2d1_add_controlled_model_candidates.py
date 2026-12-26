"""add controlled model candidate registry

Revision ID: f4a6c8e0b2d1
Revises: e1c3f6a8b2d4
Create Date: 2026-12-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f4a6c8e0b2d1"
down_revision: Union[str, None] = "e1c3f6a8b2d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "model_candidates",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("dataset_version", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("artifact_path", sa.String(length=500), nullable=False),
        sa.Column("previous_artifact_path", sa.String(length=500)),
        sa.Column("baseline_metrics", sa.JSON(), nullable=False),
        sa.Column("candidate_metrics", sa.JSON(), nullable=False),
        sa.Column("feature_names", sa.JSON(), nullable=False),
        sa.Column(
            "created_by_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL")
        ),
        sa.Column(
            "approved_by_user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL")
        ),
        sa.Column("promotion_reason", sa.Text()),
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
        "ix_model_candidates_status",
        "model_candidates",
        ["status"]
    )


def downgrade() -> None:
    op.drop_index("ix_model_candidates_status", table_name="model_candidates")
    op.drop_table("model_candidates")
