from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


IdempotencyKey = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
AccountNumber = Annotated[
    str,
    StringConstraints(pattern=r"^EV\d{16}$")
]


class TransferRequest(BaseModel):
    receiver_account_number: AccountNumber | None = None
    receiver_upi_id: Annotated[str, StringConstraints(min_length=3, max_length=80)] | None = None
    amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    idempotency_key: IdempotencyKey
    transaction_pin: str | None = Field(default=None, min_length=4, max_length=8)

    @model_validator(mode="after")
    def require_one_recipient(self):
        if bool(self.receiver_account_number) == bool(self.receiver_upi_id):
            raise ValueError("Provide exactly one recipient account number or UPI ID.")
        return self


class TransactionDecisionRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    reason: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=3, max_length=4000)
    ]
    confirmed: bool

    @model_validator(mode="after")
    def require_confirmation(self):
        if not self.confirmed:
            raise ValueError("Confirm the transaction decision.")
        return self


class CustomerTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    reference: str
    amount: Decimal
    transaction_type: str
    source: str
    synthetic_scenario: str | None = None
    synthetic_ground_truth: bool | None = None
    status: str
    sender_account_number: str | None
    receiver_account_number: str
    sender_display_name: str | None = None
    receiver_display_name: str | None = None
    created_at: datetime
    decided_at: datetime | None = None


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    reference: str
    amount: Decimal
    transaction_type: str
    source: str
    synthetic_scenario: str | None = None
    synthetic_ground_truth: bool | None = None
    synthetic_label_source: str | None = None
    status: str
    risk_level: str
    risk_reasons: list[str]
    step: int
    sender_account_id: int | None
    receiver_account_id: int
    sender_account_number: str | None
    receiver_account_number: str
    sender_display_name: str | None = None
    receiver_display_name: str | None = None
    sender_upi_id: str | None = None
    receiver_upi_id: str | None = None
    created_at: datetime
    decided_at: datetime | None = None
