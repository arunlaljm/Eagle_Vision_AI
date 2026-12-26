from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    account_number: Mapped[str] = mapped_column(
        String(24), unique=True, index=True
    )
    upi_id: Mapped[str | None] = mapped_column(
        String(80), unique=True, index=True
    )
    account_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="VIRTUAL"
    )
    balance: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0.00")
    )
    reserved_balance: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0.00")
    )
    daily_transfer_limit: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False
    )
    behaviour_profile: Mapped[str] = mapped_column(
        String(40), nullable=False, default="REGULAR_CUSTOMER"
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="ACTIVE"
    )
    balance_is_synthetic: Mapped[bool] = mapped_column(
        default=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    owner: Mapped["User"] = relationship(back_populates="account")

    @property
    def available_balance(self) -> Decimal:
        return max(self.balance - self.reserved_balance, Decimal("0.00"))
