from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Prediction(Base):
    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    transaction_id: Mapped[str] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), unique=True
    )
    ml_result: Mapped[dict | None] = mapped_column(JSON)
    dl_result: Mapped[dict | None] = mapped_column(JSON)
    graph_result: Mapped[dict | None] = mapped_column(JSON)
    model_versions: Mapped[dict] = mapped_column(JSON, nullable=False)
    decision_result: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
