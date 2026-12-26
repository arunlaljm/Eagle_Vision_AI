from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class ModelCandidate(Base):
    __tablename__ = "model_candidates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    dataset_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    artifact_path: Mapped[str] = mapped_column(String(500), nullable=False)
    previous_artifact_path: Mapped[str | None] = mapped_column(String(500))
    baseline_metrics: Mapped[dict] = mapped_column(JSON, nullable=False)
    candidate_metrics: Mapped[dict] = mapped_column(JSON, nullable=False)
    feature_names: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    approved_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    promotion_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
