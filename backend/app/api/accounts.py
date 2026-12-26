from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.api.dependencies import get_current_user, require_roles
from app.database.database import get_db
from app.models.account import Account
from app.models.user import User
from app.models.ledger_entry import LedgerEntry
from app.models.transaction import Transaction
from datetime import datetime
from decimal import Decimal
from app.schemas.account import (
    AccountDecisionRequest,
    AccountDetailResponse,
    AccountResponse,
    RecipientValidationResponse
)
from app.schemas.transaction import TransactionResponse
from app.models.audit_log import AuditLog
from app.services.account_control_service import decide_account


router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get(
    "/recipients/{account_number}",
    response_model=RecipientValidationResponse
)
def validate_recipient(
    account_number: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    sender_account = db.query(Account).filter(
        Account.user_id == user.id
    ).first()
    visible_recipients = db.query(Account)
    if (
        sender_account is None
        or sender_account.behaviour_profile != "SIMULATION_CUSTOMER"
    ):
        visible_recipients = visible_recipients.filter(
            Account.behaviour_profile != "SIMULATION_CUSTOMER"
        )
    recipient_query = visible_recipients.filter(Account.status == "ACTIVE")
    normalized_account_number = account_number.strip().lower()
    account = recipient_query.filter(
        Account.upi_id == normalized_account_number
    ).first()
    if account is None:
        account = recipient_query.filter(
            Account.account_number == account_number
        ).first()
    if account is None:
        blocked_recipient = visible_recipients.filter(
            Account.status == "BLOCKED"
        ).filter(
            or_(
                Account.upi_id == normalized_account_number,
                Account.account_number == account_number
            )
        ).first()
        if blocked_recipient is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Recipient account is blocked."
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active recipient account was not found."
        )
    return RecipientValidationResponse(
        account_number=account.account_number,
        upi_id=account.upi_id,
        owner_username=account.owner.username,
        display_name=account.owner.display_name or account.owner.username,
        status=account.status
    )


@router.get("/me", response_model=AccountResponse)
def get_my_account(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    account = db.query(Account).filter(Account.user_id == user.id).first()
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account was not found."
        )
    return account


@router.get("/me/summary")
def get_account_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    account = db.query(Account).filter(Account.user_id == user.id).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account was not found.")
    sources = (
        ("SIMULATION", "SIMULATED_DEMO", "DEMO_BOOTSTRAP")
        if account.behaviour_profile == "SIMULATION_CUSTOMER"
        else ("PRODUCTION",)
    )
    outgoing = db.query(Transaction).filter(
        Transaction.sender_account_id == account.id,
        Transaction.transaction_type == "TRANSFER",
        Transaction.status == "COMPLETED",
        Transaction.source.in_(sources)
    ).all()
    incoming = db.query(Transaction).filter(
        Transaction.receiver_account_id == account.id,
        Transaction.transaction_type == "TRANSFER",
        Transaction.status == "COMPLETED",
        Transaction.source.in_(sources)
    ).all()
    deposits = db.query(Transaction).filter(
        Transaction.receiver_account_id == account.id,
        Transaction.transaction_type == "DEPOSIT",
        Transaction.status == "COMPLETED",
        Transaction.source == "SIMULATED_DEMO"
    ).all()
    return {
        "account_number": account.account_number,
        "upi_id": account.upi_id,
        "ledger_balance": str(account.balance),
        "available_balance": str(account.available_balance),
        "reserved_balance": str(account.reserved_balance),
        "status": account.status,
        "deposit_total": str(sum((tx.amount for tx in deposits), Decimal("0.00"))),
        "incoming_total": str(sum((tx.amount for tx in incoming), Decimal("0.00"))),
        "outgoing_total": str(sum((tx.amount for tx in outgoing), Decimal("0.00"))),
        "recent_transactions": [
            {
                "reference": tx.reference,
                "amount": str(tx.amount),
                "status": tx.status,
                "created_at": tx.created_at
            }
            for tx in sorted(
                outgoing + incoming + deposits,
                key=lambda tx: tx.created_at,
                reverse=True
            )[:10]
        ]
    }


@router.get("/me/statement")
def get_account_statement(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    start: datetime | None = None,
    end: datetime | None = None
):
    account = db.query(Account).filter(Account.user_id == user.id).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account was not found.")
    sources = (
        ("SIMULATION", "SIMULATED_DEMO", "DEMO_BOOTSTRAP")
        if account.behaviour_profile == "SIMULATION_CUSTOMER"
        else ("PRODUCTION", "SIMULATED_DEMO")
    )
    entries = db.query(LedgerEntry).join(Transaction).filter(
        LedgerEntry.account_id == account.id,
        LedgerEntry.entry_type == "POSTING",
        Transaction.source.in_(sources)
    )
    if start:
        entries = entries.filter(LedgerEntry.created_at >= start)
    if end:
        entries = entries.filter(LedgerEntry.created_at <= end)
    entries = entries.order_by(LedgerEntry.created_at.asc()).all()
    opening = account.balance
    for entry in entries:
        if entry.side == "CREDIT":
            opening -= entry.amount
        else:
            opening += entry.amount
    total_credits = sum(
        (entry.amount for entry in entries if entry.side == "CREDIT"),
        Decimal("0.00")
    )
    total_debits = sum(
        (entry.amount for entry in entries if entry.side == "DEBIT"),
        Decimal("0.00")
    )
    return {
        "account_number": account.account_number,
        "opening_balance": str(opening),
        "closing_balance": str(account.balance),
        "total_credits": str(total_credits),
        "total_debits": str(total_debits),
        "entries": [
            {
                "reference": entry.reference,
                "side": entry.side,
                "amount": str(entry.amount),
                "balance_after": str(entry.balance_after),
                "entry_type": entry.entry_type,
                "created_at": entry.created_at
            }
            for entry in entries
        ]
    }


@router.get(
    "/{account_number}",
    response_model=AccountDetailResponse
)
def get_account(
    account_number: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    account = db.query(Account).filter(
        Account.account_number == account_number
    ).first()
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account was not found."
        )
    if account.user_id != user.id and user.role not in {"ADMIN", "INVESTIGATOR"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot access another customer's account."
        )
    return AccountDetailResponse(
        user_id=account.user_id,
        account_number=account.account_number,
        upi_id=account.upi_id,
        account_type=account.account_type,
        balance=account.balance,
        reserved_balance=account.reserved_balance,
        available_balance=account.available_balance,
        daily_transfer_limit=account.daily_transfer_limit,
        behaviour_profile=account.behaviour_profile,
        status=account.status,
        balance_is_synthetic=account.balance_is_synthetic,
        created_at=account.created_at,
        owner_username=account.owner.username,
        owner_display_name=account.owner.display_name or account.owner.username,
        owner_email=account.owner.email,
        incoming_total=str(sum(
            (tx.amount for tx in db.query(Transaction).filter(
                Transaction.receiver_account_id == account.id,
                Transaction.status == "COMPLETED",
                Transaction.source.in_(
                    ("SIMULATION", "SIMULATED_DEMO", "DEMO_BOOTSTRAP")
                    if account.behaviour_profile == "SIMULATION_CUSTOMER"
                    else ("PRODUCTION",)
                )
            ).all()),
            Decimal("0.00")
        )),
        outgoing_total=str(sum(
            (tx.amount for tx in db.query(Transaction).filter(
                Transaction.sender_account_id == account.id,
                Transaction.status == "COMPLETED",
                Transaction.source.in_(
                    ("SIMULATION", "SIMULATED_DEMO", "DEMO_BOOTSTRAP")
                    if account.behaviour_profile == "SIMULATION_CUSTOMER"
                    else ("PRODUCTION",)
                )
            ).all()),
            Decimal("0.00")
        ))
    )


@router.get(
    "",
    response_model=list[AccountDetailResponse],
    dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))]
)
def list_accounts(
    response: Response,
    db: Session = Depends(get_db),
    query: str | None = Query(default=None, max_length=120),
    account_status: str | None = Query(default=None, alias="status", max_length=20),
    account_type: str | None = Query(default=None, alias="account_type", max_length=32),
    include_demo: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0)
):
    accounts_query = db.query(Account).join(User).options(
        joinedload(Account.owner)
    )
    if not include_demo:
        accounts_query = accounts_query.filter(
            Account.behaviour_profile != "SIMULATION_CUSTOMER"
        )
    if query:
        search = f"%{query.strip()}%"
        accounts_query = accounts_query.filter(or_(
            Account.account_number.ilike(search),
            Account.upi_id.ilike(search),
            User.username.ilike(search),
            User.display_name.ilike(search)
        ))
    if account_status:
        accounts_query = accounts_query.filter(
            Account.status == account_status.upper()
        )
    if account_type:
        accounts_query = accounts_query.filter(
            Account.account_type == account_type.upper()
        )
    total = accounts_query.order_by(None).with_entities(func.count(Account.id)).scalar() or 0
    response.headers["X-Total-Count"] = str(total)
    accounts = accounts_query.order_by(Account.id).offset(offset).limit(limit).all()
    return [
        AccountDetailResponse(
            user_id=account.user_id,
            account_number=account.account_number,
            upi_id=account.upi_id,
            account_type=account.account_type,
            balance=account.balance,
            reserved_balance=account.reserved_balance,
            available_balance=account.available_balance,
            daily_transfer_limit=account.daily_transfer_limit,
            behaviour_profile=account.behaviour_profile,
            status=account.status,
            balance_is_synthetic=account.balance_is_synthetic,
            created_at=account.created_at,
            owner_username=account.owner.username,
            owner_display_name=account.owner.display_name or account.owner.username,
            owner_email=account.owner.email
        )
        for account in accounts
    ]


@router.post(
    "/{account_number}/actions",
    response_model=AccountDetailResponse,
    dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))]
)
def account_action(
    account_number: str,
    payload: AccountDecisionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    account = db.query(Account).filter(
        Account.account_number == account_number
    ).first()
    if account is None or account.behaviour_profile == "SIMULATION_CUSTOMER":
        raise HTTPException(status_code=404, detail="Account was not found.")
    account = decide_account(
        db=db,
        account_number=account_number,
        investigator=user,
        action=payload.action,
        reason=payload.reason
    )
    return AccountDetailResponse(
        user_id=account.user_id,
        account_number=account.account_number,
        upi_id=account.upi_id,
        account_type=account.account_type,
        balance=account.balance,
        reserved_balance=account.reserved_balance,
        available_balance=account.available_balance,
        daily_transfer_limit=account.daily_transfer_limit,
        behaviour_profile=account.behaviour_profile,
        status=account.status,
        balance_is_synthetic=account.balance_is_synthetic,
        created_at=account.created_at,
        owner_username=account.owner.username,
        owner_display_name=account.owner.display_name or account.owner.username,
        owner_email=account.owner.email
    )


@router.get(
    "/{account_number}/actions",
    dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))]
)
def account_action_history(account_number: str, db: Session = Depends(get_db)):
    account = db.query(Account).filter(
        Account.account_number == account_number
    ).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account was not found.")
    return db.query(AuditLog).filter(
        AuditLog.entity_type == "Account",
        AuditLog.entity_id == str(account.id)
    ).order_by(AuditLog.created_at.asc(), AuditLog.id.asc()).all()


@router.get(
    "/{account_number}/transactions",
    response_model=list[TransactionResponse],
    dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))]
)
def account_transaction_history(
    account_number: str,
    db: Session = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):
    account = db.query(Account).filter(
        Account.account_number == account_number
    ).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Account was not found.")
    sources = (
        ("SIMULATION", "SIMULATED_DEMO", "DEMO_BOOTSTRAP")
        if account.behaviour_profile == "SIMULATION_CUSTOMER"
        else ("PRODUCTION", "SIMULATED_DEMO")
    )
    return db.query(Transaction).filter(
        (Transaction.sender_account_id == account.id)
        | (Transaction.receiver_account_id == account.id),
        Transaction.source.in_(sources)
    ).order_by(Transaction.created_at.desc()).offset(offset).limit(limit).all()


@router.get(
    "/reconciliation/status",
    dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))]
)
def reconciliation_status(db: Session = Depends(get_db)):
    completed = db.query(Transaction).filter(
        Transaction.status == "COMPLETED",
        Transaction.source == "PRODUCTION"
    ).all()
    missing = []
    for transaction in completed:
        debit = db.query(LedgerEntry).filter(
            LedgerEntry.transaction_id == transaction.id,
            LedgerEntry.side == "DEBIT",
            LedgerEntry.entry_type == "POSTING"
        ).first()
        credit = db.query(LedgerEntry).filter(
            LedgerEntry.transaction_id == transaction.id,
            LedgerEntry.side == "CREDIT",
            LedgerEntry.entry_type == "POSTING"
        ).first()
        if debit is None or credit is None or debit.amount != credit.amount:
            missing.append({
                "reference": transaction.reference,
                "transaction_id": transaction.id
            })
    return {
        "completed_transactions": len(completed),
        "missing_or_inbalanced_postings": missing,
        "status": "RECONCILED" if not missing else "ATTENTION_REQUIRED"
    }
