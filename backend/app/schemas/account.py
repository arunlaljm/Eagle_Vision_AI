from datetime import datetime
from decimal import Decimal

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AccountDecisionRequest(BaseModel):
    action: Literal[
        "APPROVE",
        "UNDER_REVIEW",
        "BLOCK",
        "UNBLOCK",
        "FREEZE",
        "UNFREEZE"
    ]
    reason: str = Field(min_length=3, max_length=4000)
    confirmed: bool

    @model_validator(mode="after")
    def require_confirmation(self):
        if not self.confirmed:
            raise ValueError("Confirm the account action.")
        return self


class AccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    account_number: str
    upi_id: str | None = None
    balance: Decimal
    reserved_balance: Decimal
    available_balance: Decimal
    daily_transfer_limit: Decimal
    behaviour_profile: str
    account_type: str = "VIRTUAL"
    status: str
    balance_is_synthetic: bool
    created_at: datetime


class AccountDetailResponse(AccountResponse):
    user_id: str
    owner_username: str
    owner_display_name: str | None = None
    owner_email: str | None = None
    incoming_total: Decimal = Decimal("0.00")
    outgoing_total: Decimal = Decimal("0.00")


class RecipientValidationResponse(BaseModel):
    account_number: str
    upi_id: str | None = None
    owner_username: str
    display_name: str | None = None
    status: str
