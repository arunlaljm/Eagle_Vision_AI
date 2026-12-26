from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, aliased, joinedload

from app.api.dependencies import get_current_user, require_roles
from app.core.errors import ApplicationError
from app.database.database import get_db
from app.models.account import Account
from app.models.transaction import Transaction
from app.models.ledger_entry import LedgerEntry
from app.models.prediction import Prediction
from app.models.user import User
from app.models.investigation import Investigation
from app.schemas.transaction import (
    CustomerTransactionResponse,
    TransactionDecisionRequest,
    TransactionResponse,
    TransferRequest
)
from app.services.transaction_service import create_transfer, decide_transaction
from app.services.transaction_explanation_service import (
    build_transaction_explanation
)
router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.post("", response_model=CustomerTransactionResponse, status_code=201)
def transfer(
    payload: TransferRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    sender_account = db.query(Account).filter(
        Account.user_id == user.id
    ).first()
    is_demo_customer = (
        sender_account is not None
        and sender_account.behaviour_profile == "SIMULATION_CUSTOMER"
    )
    receiver_account_number = payload.receiver_account_number
    if payload.receiver_upi_id:
        recipient_query = db.query(Account).filter(
            Account.upi_id == payload.receiver_upi_id.strip().lower(),
            Account.status == "ACTIVE"
        )
        if not is_demo_customer:
            recipient_query = recipient_query.filter(
                Account.behaviour_profile != "SIMULATION_CUSTOMER"
            )
        recipient = recipient_query.first()
        if recipient is None:
            raise ApplicationError(
                404,
                "RECEIVER_NOT_FOUND",
                "An active recipient with that UPI ID was not found."
            )
        receiver_account_number = recipient.account_number
    if receiver_account_number is None:
        raise ApplicationError(
            400,
            "RECIPIENT_REQUIRED",
            "Provide a recipient UPI ID or account number."
        )
    return create_transfer(
        db=db,
        sender=user,
        receiver_account_number=receiver_account_number,
        amount=payload.amount,
        idempotency_key=payload.idempotency_key,
        transaction_pin=payload.transaction_pin,
        source="SIMULATED_DEMO" if is_demo_customer else "PRODUCTION"
    )


@router.get("/me", response_model=list[CustomerTransactionResponse])
def get_my_transactions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0)
):
    account = db.query(Account).filter(Account.user_id == user.id).first()
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account was not found."
        )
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


@router.post(
    "/{transaction_id}/decision",
    response_model=TransactionResponse,
    dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))]
)
def decide_transaction_endpoint(
    transaction_id: str,
    payload: TransactionDecisionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return decide_transaction(
        db=db,
        transaction_id=transaction_id,
        investigator=user,
        decision=payload.decision,
        reason=payload.reason
    )


@router.get(
    "/{transaction_id}/detail",
    dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))]
)
def transaction_detail(transaction_id: str, db: Session = Depends(get_db)):
    transaction = db.get(Transaction, transaction_id)
    if transaction is None:
        raise HTTPException(status_code=404, detail="Transaction was not found.")
    prediction = db.query(Prediction).filter(
        Prediction.transaction_id == transaction.id
    ).first()
    investigation = db.query(Investigation).filter(
        Investigation.transaction_id == transaction.id
    ).first()
    decision_actor = (
        db.get(User, transaction.decided_by_user_id)
        if transaction.decided_by_user_id else None
    )
    related_history = db.query(Transaction).filter(
        or_(
            Transaction.sender_account_id == transaction.receiver_account_id,
            Transaction.receiver_account_id == transaction.receiver_account_id,
            *(
                [
                    Transaction.sender_account_id == transaction.sender_account_id,
                    Transaction.receiver_account_id == transaction.sender_account_id
                ] if transaction.sender_account_id is not None else []
            )
        ),
        Transaction.id != transaction.id,
        Transaction.source.in_(
            ("SIMULATION", "SIMULATED_DEMO", "DEMO_BOOTSTRAP")
            if transaction.source in {
                "SIMULATION",
                "SIMULATED_DEMO",
                "DEMO_BOOTSTRAP"
            }
            else ("PRODUCTION",)
        )
    ).order_by(Transaction.created_at.desc()).limit(10).all()
    return {
        "transaction": TransactionResponse.model_validate(transaction, from_attributes=True).model_dump(mode="json"),
        "decision_actor": (
            {
                "user_id": decision_actor.id,
                "username": decision_actor.username,
                "role": decision_actor.role
            } if decision_actor else None
        ),
        "prediction": {
            "ml_result": prediction.ml_result if prediction else None,
            "dl_result": prediction.dl_result if prediction else None,
            "graph_result": prediction.graph_result if prediction else None,
            "decision_result": prediction.decision_result if prediction else None,
            "model_versions": prediction.model_versions if prediction else None
        } if prediction else None,
        "investigation": {
            "id": investigation.id,
            "status": investigation.status,
            "assigned_to_user_id": investigation.assigned_to_user_id,
            "notes": investigation.notes,
            "outcome": investigation.outcome,
            "evidence": investigation.evidence
        } if investigation else None,
        "related_history": [
            {
                "reference": item.reference,
                "amount": str(item.amount),
                "transaction_type": item.transaction_type,
                "status": item.status,
                "created_at": item.created_at.isoformat(),
                "sender_display_name": item.sender_display_name,
                "receiver_display_name": item.receiver_display_name,
                "sender_account_number": item.sender_account_number,
                "receiver_account_number": item.receiver_account_number
            } for item in related_history
        ]
    }

@router.get(
    "/{transaction_id}/explanation",
    dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))]
)
def explain_transaction(
    transaction_id: str,
    db: Session = Depends(get_db)
):
    transaction = db.get(Transaction, transaction_id)
    if transaction is None or transaction.source not in {
        "PRODUCTION",
        "SIMULATION",
        "SIMULATED_DEMO"
    }:
        raise HTTPException(status_code=404, detail="Transaction was not found.")
    prediction = db.query(Prediction).filter(
        Prediction.transaction_id == transaction.id
    ).first()
    if prediction is None:
        raise HTTPException(status_code=404, detail="No stored prediction is available.")
    decision_actor = (
        db.get(User, transaction.decided_by_user_id)
        if transaction.decided_by_user_id else None
    )
    explanation = build_transaction_explanation(
        transaction,
        prediction,
        db.query(LedgerEntry).filter(
            LedgerEntry.transaction_id == transaction.id
        ).all(),
        decision_actor
    )
    try:
        import pandas as pd
        from ai_engine.ml.predict import load_trained_model
        from ai_engine.ml.feature_pipeline import prepare_live_transaction
        from ai_engine.ml.explain import explain_xgboost, display_feature_importance

        model = load_trained_model()
        raw_frame = pd.DataFrame([{
            "step": transaction.step,
            "type": transaction.transaction_type,
            "amount": float(transaction.amount),
            "nameOrig": (
                transaction.sender_account.account_number
                if transaction.sender_account else "VIRTUAL_FUNDING"
            ),
            "oldbalanceOrg": float(transaction.sender_balance_before),
            "newbalanceOrig": float(transaction.sender_balance_before) - float(transaction.amount),
            "nameDest": transaction.receiver_account.account_number,
            "oldbalanceDest": float(transaction.receiver_balance_before),
            "newbalanceDest": float(transaction.receiver_balance_before) + float(transaction.amount)
        }])
        live_features = prepare_live_transaction(raw_frame)
        _explainer, shap_values, explained_frame = explain_xgboost(
            model,
            live_features,
            max_samples=1
        )
        if isinstance(shap_values, list) and len(shap_values) == 2:
            positive_or_negative = shap_values[1]
        elif isinstance(shap_values, list):
            positive_or_negative = shap_values[0]
        else:
            positive_or_negative = shap_values
        if hasattr(positive_or_negative, "shape") and positive_or_negative.shape and positive_or_negative.shape[0] > 1:
            positive_or_negative = positive_or_negative[0]
        importance = display_feature_importance(
            positive_or_negative,
            explained_frame
        ).head(15)
        return {
            "status": "READY",
            "stored_prediction": prediction.ml_result,
            "explanation": explanation,
            "feature_contributions": [
                {"feature": str(row.feature), "importance": float(row.importance)}
                for row in importance.itertuples(index=False)
            ]
        }
    except (FileNotFoundError, ImportError, OSError, RuntimeError, TypeError, ValueError) as error:
        return {
            "status": "UNAVAILABLE",
            "stored_prediction": prediction.ml_result,
            "explanation": explanation,
            "feature_contributions": [],
            "reason": f"SHAP explanation unavailable ({type(error).__name__})."
        }

@router.get(
    "",
    response_model=list[TransactionResponse],
    dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))]
)
def list_transactions(
    response: Response,
    db: Session = Depends(get_db),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    status_filter: str | None = Query(default=None, alias="status", max_length=80),
    query: str | None = Query(default=None, max_length=120),
    risk_level: str | None = Query(default=None, max_length=20),
    source: Literal[
        "PRODUCTION",
        "SIMULATION",
        "SIMULATED_DEMO",
        "DEMO_BOOTSTRAP",
        "DEMO",
        "ALL"
    ] = "PRODUCTION",
    sort_by: Literal["created_at", "amount", "status", "transaction_type", "reference"] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc"
):
    sender_user = aliased(User)
    receiver_user = aliased(User)
    receiver_account = aliased(Account)
    transactions_query = db.query(Transaction).outerjoin(
        Account, Transaction.sender_account_id == Account.id
    ).outerjoin(sender_user, Account.user_id == sender_user.id).join(
        receiver_account, Transaction.receiver_account_id == receiver_account.id
    ).join(receiver_user, receiver_account.user_id == receiver_user.id).options(
        joinedload(Transaction.sender_account).joinedload(Account.owner),
        joinedload(Transaction.receiver_account).joinedload(Account.owner)
    )
    if source == "DEMO":
        transactions_query = transactions_query.filter(
            Transaction.source.in_((
                "SIMULATION",
                "SIMULATED_DEMO",
                "DEMO_BOOTSTRAP"
            ))
        )
    elif source != "ALL":
        transactions_query = transactions_query.filter(
            Transaction.source == source
        )
    if source == "PRODUCTION":
        transactions_query = transactions_query.filter(
            or_(
                Account.id.is_(None),
                Account.behaviour_profile != "SIMULATION_CUSTOMER"
            ),
            receiver_account.behaviour_profile != "SIMULATION_CUSTOMER"
        )
    if status_filter:
        statuses = {value.strip().upper() for value in status_filter.split(",") if value.strip()}
        allowed_statuses = {
            "COMPLETED", "UNDER_REVIEW", "BLOCKED", "REJECTED", "DECLINED",
            "PROCESSING", "DECIDING"
        }
        if not statuses or not statuses.issubset(allowed_statuses):
            raise HTTPException(status_code=422, detail="One or more transaction statuses are invalid.")
        transactions_query = transactions_query.filter(Transaction.status.in_(statuses))
    if risk_level:
        transactions_query = transactions_query.filter(
            Transaction.risk_level == risk_level.strip().upper()
        )
    if query and query.strip():
        search = f"%{query.strip()}%"
        transactions_query = transactions_query.filter(or_(
            Transaction.id.ilike(search),
            Transaction.reference.ilike(search),
            sender_user.username.ilike(search),
            sender_user.display_name.ilike(search),
            Account.account_number.ilike(search),
            receiver_user.username.ilike(search),
            receiver_user.display_name.ilike(search),
            receiver_account.account_number.ilike(search)
        ))

    total = transactions_query.order_by(None).with_entities(
        Transaction.id
    ).distinct().count()
    response.headers["X-Total-Count"] = str(total)
    sort_column = getattr(Transaction, sort_by)
    ordering = sort_column.asc() if sort_order == "asc" else sort_column.desc()
    return transactions_query.order_by(ordering, Transaction.id.desc()).offset(offset).limit(limit).all()
