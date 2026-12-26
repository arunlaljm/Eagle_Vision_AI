import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    Numeric,
    String,
    UniqueConstraint,
    func
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint(
            "sender_user_id",
            "idempotency_key",
            name="uq_transaction_idempotency"
        ),
        Index("ix_transaction_created_status", "created_at", "status"),
        Index(
            "ix_tx_sender_src_type_created",
            "sender_account_id",
            "source",
            "transaction_type",
            "created_at"
        ),
        Index(
            "ix_tx_source_type_status_created",
            "source",
            "transaction_type",
            "status",
            "created_at"
        )
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    reference: Mapped[str] = mapped_column(
        String(40), unique=True, index=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(100))
    sender_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"), index=True
    )
    sender_account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"))
    receiver_account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id"), index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    transaction_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="TRANSFER"
    )
    source: Mapped[str] = mapped_column(
        String(20), nullable=False, default="PRODUCTION"
    )
    synthetic_scenario: Mapped[str | None] = mapped_column(String(32))
    synthetic_ground_truth: Mapped[bool | None] = mapped_column(Boolean)
    synthetic_label_source: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="UNDER_REVIEW", index=True
    )
    risk_level: Mapped[str] = mapped_column(
        String(20), nullable=False, default="INCOMPLETE"
    )
    risk_reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    step: Mapped[int] = mapped_column(nullable=False)
    sender_balance_before: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False
    )
    receiver_balance_before: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))

    sender: Mapped["User"] = relationship(foreign_keys=[sender_user_id])
    sender_account: Mapped["Account | None"] = relationship(
        foreign_keys=[sender_account_id]
    )
    receiver_account: Mapped["Account"] = relationship(
        foreign_keys=[receiver_account_id]
    )

    @property
    def sender_account_number(self) -> str | None:
        return (
            self.sender_account.account_number
            if self.sender_account else None
        )

    @property
    def receiver_account_number(self) -> str:
        return self.receiver_account.account_number

    @property
    def sender_display_name(self) -> str:
        if self.sender_account is None:
            return "Virtual funding"
        owner = self.sender_account.owner
        return owner.display_name or owner.username

    @property
    def receiver_display_name(self) -> str:
        owner = self.receiver_account.owner
        return owner.display_name or owner.username

    @property
    def sender_upi_id(self) -> str | None:
        return self.sender_account.upi_id if self.sender_account else None

    @property
    def receiver_upi_id(self) -> str | None:
        return self.receiver_account.upi_id
