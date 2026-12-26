import secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy import update
from typing import Annotated

from app.api.dependencies import get_current_user
from app.database.database import get_db
from app.models.account import Account
from app.models.banking import (
    Beneficiary,
    ScheduledTransfer,
    SupportTicket,
    VirtualCard
)
from app.models.user import User
from app.models.audit_log import AuditLog
from app.models.ledger_entry import LedgerEntry
from app.models.live_event import LiveEvent
from app.models.notification import Notification
from app.models.transaction import Transaction
from app.core.security import hash_password
from app.services.transaction_service import create_transfer


router = APIRouter(prefix="/banking", tags=["virtual-banking"])


class DepositRequest(BaseModel):
    amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    idempotency_key: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
    ]


class DepositResponse(BaseModel):
    transaction_id: str
    reference: str
    status: str
    amount: Decimal
    balance: Decimal
    available_balance: Decimal
    source: str = "SIMULATED_DEMO"
    created_at: datetime


class DepositHistoryItem(BaseModel):
    transaction_id: str
    reference: str
    amount: Decimal
    status: str
    created_at: datetime
    source: str = "SIMULATED_DEMO"


def _deposit_response(transaction: Transaction, account: Account) -> DepositResponse:
    return DepositResponse(
        transaction_id=transaction.id,
        reference=transaction.reference,
        status=transaction.status,
        amount=transaction.amount,
        balance=account.balance,
        available_balance=account.available_balance,
        source=transaction.source,
        created_at=transaction.created_at
    )


@router.get("/deposits", response_model=list[DepositHistoryItem])
def list_deposits(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = 50,
    offset: int = 0
):
    account = db.query(Account).filter(Account.user_id == user.id).first()
    if account is None or account.behaviour_profile == "SIMULATION_CUSTOMER":
        raise HTTPException(status_code=404, detail="Account was not found.")
    records = db.query(Transaction).filter(
        Transaction.transaction_type == "DEPOSIT",
        Transaction.receiver_account_id == account.id,
        Transaction.source == "SIMULATED_DEMO"
    ).order_by(Transaction.created_at.desc()).offset(offset).limit(
        min(max(limit, 1), 100)
    ).all()
    return [
        DepositHistoryItem(
            transaction_id=item.id,
            reference=item.reference,
            amount=item.amount,
            status=item.status,
            source=item.source,
            created_at=item.created_at
        )
        for item in records
    ]


@router.post("/deposits", response_model=DepositResponse, status_code=201)
def create_deposit(
    payload: DepositRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    account = db.query(Account).filter(Account.user_id == user.id).first()
    if account is None or account.behaviour_profile == "SIMULATION_CUSTOMER":
        raise HTTPException(status_code=404, detail="Account was not found.")

    existing = db.query(Transaction).filter(
        Transaction.sender_user_id == user.id,
        Transaction.idempotency_key == payload.idempotency_key
    ).first()
    if existing is not None:
        if (
            existing.transaction_type != "DEPOSIT"
            or existing.source != "SIMULATED_DEMO"
            or existing.receiver_account_id != account.id
            or existing.amount != payload.amount
        ):
            raise HTTPException(
                status_code=409,
                detail="This request reference was already used for a different transaction."
            )
        db.refresh(account)
        return _deposit_response(existing, account)

    updated = db.query(Account).filter(
        Account.id == account.id,
        Account.status == "ACTIVE"
    ).update(
        {Account.balance: Account.balance + payload.amount},
        synchronize_session=False
    )
    if updated != 1:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Deposits are unavailable while this account is restricted."
        )
    db.refresh(account)
    balance_after = account.balance
    transaction = Transaction(
        reference=f"EVDEP-{secrets.token_hex(8).upper()}",
        idempotency_key=payload.idempotency_key,
        sender_user_id=user.id,
        sender_account_id=None,
        receiver_account_id=account.id,
        amount=payload.amount,
        transaction_type="DEPOSIT",
        source="SIMULATED_DEMO",
        status="COMPLETED",
        risk_level="NOT_APPLICABLE",
        risk_reasons=[],
        step=0,
        sender_balance_before=Decimal("0.00"),
        receiver_balance_before=balance_after - payload.amount
    )
    try:
        db.add(transaction)
        db.flush()
        db.add_all([
            LedgerEntry(
                transaction_id=transaction.id,
                account_id=None,
                side="DEBIT",
                amount=payload.amount,
                balance_after=Decimal("0.00"),
                entry_type="POSTING",
                reference=transaction.reference
            ),
            LedgerEntry(
                transaction_id=transaction.id,
                account_id=account.id,
                side="CREDIT",
                amount=payload.amount,
                balance_after=balance_after,
                entry_type="POSTING",
                reference=transaction.reference
            ),
            AuditLog(
                actor_user_id=user.id,
                action="DEPOSIT_COMPLETED",
                entity_type="Transaction",
                entity_id=transaction.id,
                details={
                    "reference": transaction.reference,
                    "amount": str(payload.amount),
                    "account_id": account.id,
                    "source": "SIMULATED_DEMO"
                }
            ),
            Notification(
                user_id=user.id,
                title="Demo deposit recorded",
                message=(
                    f"A simulated demo deposit of ₹{payload.amount:.2f} was recorded. "
                    "No external payment was processed."
                ),
                payload={
                    "transaction_id": transaction.id,
                    "reference": transaction.reference,
                    "event_type": "deposit.completed",
                    "source": "SIMULATED_DEMO"
                }
            ),
            LiveEvent(
                event_type="deposit.completed",
                entity_type="Transaction",
                entity_id=transaction.id,
                customer_user_id=user.id,
                staff_visible=True,
                payload={
                    "transaction_id": transaction.id,
                    "reference": transaction.reference,
                    "status": transaction.status,
                    "amount": str(transaction.amount),
                    "source": "SIMULATED_DEMO",
                    "customer_name": account.owner.display_name or account.owner.username,
                    "account_number": account.account_number
                }
            )
        ])
        db.commit()
    except IntegrityError as error:
        db.rollback()
        existing = db.query(Transaction).filter(
            Transaction.sender_user_id == user.id,
            Transaction.idempotency_key == payload.idempotency_key
        ).first()
        if (
            existing is not None
            and existing.transaction_type == "DEPOSIT"
            and existing.source == "SIMULATED_DEMO"
            and existing.receiver_account_id == account.id
            and existing.amount == payload.amount
        ):
            db.refresh(account)
            return _deposit_response(existing, account)
        raise HTTPException(
            status_code=409,
            detail="This request reference was already used or the deposit could not be recorded."
        ) from error
    db.refresh(transaction)
    db.refresh(account)
    return _deposit_response(transaction, account)


class TransactionPinRequest(BaseModel):
    pin: str = Field(pattern=r"^\d{4,8}$")


@router.post("/security/transaction-pin")
def set_transaction_pin(payload: TransactionPinRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.transaction_pin_hash = hash_password(payload.pin)
    db.commit()
    db.refresh(user)
    return {"status": "UPDATED"}


class BeneficiaryRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    account_number: str | None = Field(default=None, max_length=24)
    upi_id: str | None = Field(default=None, max_length=80)
    nickname: str | None = Field(default=None, max_length=40)
    is_favourite: bool = False


class VirtualCardRequest(BaseModel):
    daily_limit: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    online_enabled: bool = True


class ScheduledTransferRequest(BaseModel):
    receiver_account_number: str = Field(min_length=1, max_length=24)
    amount: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    frequency: str = Field(pattern="^(ONCE|DAILY|WEEKLY|MONTHLY)$")
    start_date: date
    end_date: date | None = None


class SupportTicketRequest(BaseModel):
    category: str = Field(min_length=2, max_length=80)
    subject: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=3, max_length=4000)


class LoanCalculationRequest(BaseModel):
    principal: Decimal = Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
    annual_rate_percent: Decimal = Field(gt=Decimal("0"), max_digits=6, decimal_places=2)
    tenure_months: int = Field(ge=1, le=360)


def _virtual_card_response(card: VirtualCard) -> dict:
    return {
        "id": card.id,
        "masked_number": card.masked_number,
        "cardholder_name": card.cardholder_name,
        "expiry_month": card.expiry_month,
        "expiry_year": card.expiry_year,
        "status": card.status,
        "daily_limit": str(card.daily_limit),
        "online_enabled": card.online_enabled,
        "created_at": card.created_at
    }


@router.post("/loans/calculate")
def calculate_virtual_loan(payload: LoanCalculationRequest, user: User = Depends(get_current_user)):
    monthly_rate = float(payload.annual_rate_percent) / 1200
    principal = float(payload.principal)
    if monthly_rate == 0:
        emi = principal / payload.tenure_months
    else:
        factor = (1 + monthly_rate) ** payload.tenure_months
        emi = principal * monthly_rate * factor / (factor - 1)
    total = emi * payload.tenure_months
    return {
        "disclaimer": "Virtual loan estimate only. No credit approval or real lending.",
        "emi": f"{emi:.2f}",
        "total_repayment": f"{total:.2f}",
        "total_interest": f"{total - principal:.2f}",
        "currency": "INR"
    }


@router.get("/beneficiaries")
def list_beneficiaries(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Beneficiary).filter(
        Beneficiary.owner_user_id == user.id,
        Beneficiary.is_active.is_(True)
    ).order_by(Beneficiary.is_favourite.desc(), Beneficiary.created_at.desc()).all()


@router.post("/beneficiaries", status_code=201)
def create_beneficiary(payload: BeneficiaryRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if bool(payload.account_number) == bool(payload.upi_id):
        raise HTTPException(status_code=400, detail="Provide exactly one account number or UPI ID.")
    receiver = db.query(Account).filter(Account.status == "ACTIVE")
    if payload.account_number:
        receiver = receiver.filter(Account.account_number == payload.account_number)
    else:
        receiver = receiver.filter(Account.upi_id == payload.upi_id.strip().lower())
    account = receiver.first()
    if account is None:
        raise HTTPException(status_code=404, detail="The virtual recipient account was not found.")
    if account.user_id == user.id:
        raise HTTPException(status_code=400, detail="You cannot add your own account as a beneficiary.")
    beneficiary = Beneficiary(
        owner_user_id=user.id,
        name=payload.name.strip(),
        account_number=account.account_number,
        upi_id=account.upi_id,
        nickname=payload.nickname.strip() if payload.nickname else None,
        is_favourite=payload.is_favourite
    )
    db.add(beneficiary)
    db.commit()
    db.refresh(beneficiary)
    return beneficiary


@router.delete("/beneficiaries/{beneficiary_id}", status_code=204)
def remove_beneficiary(beneficiary_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    beneficiary = db.query(Beneficiary).filter(
        Beneficiary.id == beneficiary_id,
        Beneficiary.owner_user_id == user.id
    ).first()
    if beneficiary is None:
        raise HTTPException(status_code=404, detail="Beneficiary was not found.")
    beneficiary.is_active = False
    db.commit()
    return None


@router.get("/cards")
def list_cards(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = db.query(Account).filter(Account.user_id == user.id).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account was not found.")
    cards = db.query(VirtualCard).filter(
        VirtualCard.account_id == account.id
    ).all()
    return [_virtual_card_response(card) for card in cards]


@router.post("/cards", status_code=201)
def create_card(payload: VirtualCardRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = db.query(Account).filter(Account.user_id == user.id).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account was not found.")
    if account.status != "ACTIVE":
        raise HTTPException(
            status_code=409,
            detail="A virtual card cannot be issued while the account is restricted."
        )
    existing = db.query(VirtualCard).filter(
        VirtualCard.account_id == account.id,
        VirtualCard.status != "CANCELLED"
    ).first()
    if existing:
        return _virtual_card_response(existing)
    now = datetime.now(timezone.utc)
    last_four = "".join(str(secrets.randbelow(10)) for _ in range(4))
    card = VirtualCard(
        account_id=account.id,
        token=f"VBV-{secrets.token_hex(12).upper()}",
        masked_number=f"VB**** **** **** {last_four}",
        cardholder_name=user.display_name or user.username,
        expiry_month=(now.month + 36 - 1) % 12 + 1,
        expiry_year=now.year + 3,
        status="ACTIVE",
        daily_limit=payload.daily_limit,
        online_enabled=payload.online_enabled
    )
    db.add(card)
    db.commit()
    db.refresh(card)
    return _virtual_card_response(card)


@router.post("/cards/{card_id}/freeze")
def freeze_card(card_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = db.query(Account).filter(Account.user_id == user.id).first()
    card = db.query(VirtualCard).filter(VirtualCard.id == card_id, VirtualCard.account_id == account.id).first() if account else None
    if card is None:
        raise HTTPException(status_code=404, detail="Virtual card was not found.")
    card.status = "FROZEN"
    db.commit()
    db.refresh(card)
    return _virtual_card_response(card)


@router.post("/cards/{card_id}/unfreeze")
def unfreeze_card(card_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    account = db.query(Account).filter(Account.user_id == user.id).first()
    card = db.query(VirtualCard).filter(VirtualCard.id == card_id, VirtualCard.account_id == account.id).first() if account else None
    if card is None:
        raise HTTPException(status_code=404, detail="Virtual card was not found.")
    card.status = "ACTIVE"
    db.commit()
    db.refresh(card)
    return _virtual_card_response(card)


@router.get("/scheduled")
def list_scheduled(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(ScheduledTransfer).filter(ScheduledTransfer.owner_user_id == user.id).order_by(ScheduledTransfer.next_run_date).all()


@router.post("/scheduled", status_code=201)
def create_scheduled(payload: ScheduledTransferRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sender_account = db.query(Account).filter(Account.user_id == user.id).first()
    if sender_account is None:
        raise HTTPException(status_code=404, detail="Account was not found.")
    if sender_account.status != "ACTIVE":
        raise HTTPException(
            status_code=409,
            detail="Your account is restricted. Scheduled transfers are unavailable. Please contact Vice Banks support."
        )
    receiver = db.query(Account).filter(
        Account.account_number == payload.receiver_account_number,
        Account.status == "ACTIVE"
    ).first()
    if receiver is None:
        raise HTTPException(status_code=404, detail="The virtual recipient account was not found.")
    if payload.end_date and payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="End date cannot precede start date.")
    scheduled = ScheduledTransfer(
        owner_user_id=user.id,
        receiver_account_number=payload.receiver_account_number,
        amount=payload.amount,
        frequency=payload.frequency,
        start_date=payload.start_date,
        end_date=payload.end_date,
        next_run_date=payload.start_date,
        status="ACTIVE"
    )
    db.add(scheduled)
    db.commit()
    db.refresh(scheduled)
    return scheduled


@router.post("/scheduled/{scheduled_id}/cancel")
def cancel_scheduled(scheduled_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    scheduled = db.query(ScheduledTransfer).filter(
        ScheduledTransfer.id == scheduled_id,
        ScheduledTransfer.owner_user_id == user.id
    ).first()
    if scheduled is None:
        raise HTTPException(status_code=404, detail="Scheduled transfer was not found.")
    scheduled.status = "CANCELLED"
    db.commit()
    db.refresh(scheduled)
    return scheduled


@router.post("/scheduled/{scheduled_id}/execute")
def execute_scheduled(scheduled_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    scheduled = db.query(ScheduledTransfer).filter(
        ScheduledTransfer.id == scheduled_id,
        ScheduledTransfer.owner_user_id == user.id
    ).first()
    if scheduled is None:
        raise HTTPException(status_code=404, detail="Scheduled transfer was not found.")
    if scheduled.status != "ACTIVE":
        raise HTTPException(status_code=409, detail="Scheduled transfer is not active.")
    if scheduled.end_date and scheduled.next_run_date > scheduled.end_date:
        scheduled.status = "COMPLETED"
        db.commit()
        raise HTTPException(status_code=409, detail="Scheduled transfer has ended.")
    transaction = create_transfer(
        db=db,
        sender=user,
        receiver_account_number=scheduled.receiver_account_number,
        amount=scheduled.amount,
        idempotency_key=f"scheduled:{scheduled.id}:{scheduled.next_run_date.isoformat()}"
    )
    scheduled.last_executed_at = datetime.now(timezone.utc)
    if scheduled.frequency == "DAILY":
        scheduled.next_run_date += timedelta(days=1)
    elif scheduled.frequency == "WEEKLY":
        scheduled.next_run_date += timedelta(days=7)
    elif scheduled.frequency == "MONTHLY":
        month = scheduled.next_run_date.month % 12 + 1
        year = scheduled.next_run_date.year + (1 if month == 1 else 0)
        scheduled.next_run_date = scheduled.next_run_date.replace(year=year, month=month)
    else:
        scheduled.status = "COMPLETED"
    db.commit()
    db.refresh(scheduled)
    return {"scheduled": scheduled, "transaction": transaction}


@router.get("/support")
def list_support(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(SupportTicket).filter(SupportTicket.user_id == user.id).order_by(SupportTicket.created_at.desc()).all()


@router.post("/support", status_code=201)
def create_support(payload: SupportTicketRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ticket = SupportTicket(
        user_id=user.id,
        reference=f"VB-{secrets.token_hex(4).upper()}",
        category=payload.category.strip(),
        subject=payload.subject.strip(),
        description=payload.description.strip(),
        status="OPEN"
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket
