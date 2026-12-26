from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class SimulationRun(Base):
    __tablename__ = "simulation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    scenario: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    transaction_count: Mapped[int] = mapped_column(Integer, nullable=False)
    processed_transactions: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    failed_transactions: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    account_count: Mapped[int] = mapped_column(Integer, nullable=False)
    accounts_created: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    participants: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(500))
    last_transaction_id: Mapped[str | None] = mapped_column(String(36))
    active_slot: Mapped[int | None] = mapped_column(Integer, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
