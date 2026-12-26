from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.core.errors import ApplicationError
from app.database.database import get_db
from app.models.account import Account
from app.models.audit_log import AuditLog
from app.models.prediction import Prediction
from app.models.transaction import Transaction
from app.models.user import User
from app.services.customer_ecosystem_service import (
    SIMULATION_PROFILE,
    TARGET_SIMULATED_CUSTOMERS,
    ensure_simulated_customers
)
from app.services.live_simulation import live_simulation
from app.services.demo_history_bootstrap import bootstrap_demo_history


router = APIRouter(
    prefix="/admin/simulation",
    tags=["simulation"],
    dependencies=[Depends(require_roles("ADMIN"))]
)
MAX_LIVE_TRANSACTIONS_PER_RUN = 500
MAX_LIVE_TRANSACTIONS_PER_DAY = 1000


class SimulationStartRequest(BaseModel):
    transaction_count: int = Field(
        default=200,
        ge=1,
        le=MAX_LIVE_TRANSACTIONS_PER_RUN
    )
    scenario: Literal[
        "NORMAL",
        "MIXED",
        "FAN_IN",
        "FAN_OUT",
        "LAYERING",
        "CIRCULAR",
        "RAPID_SUCCESSION",
        "AMOUNT_DEVIATION"
    ] = "MIXED"
    interval_ms: int = Field(default=0, ge=0, le=5000)


class SyntheticLabelRequest(BaseModel):
    label: Literal[
        "CONFIRMED_FRAUD",
        "CONFIRMED_LEGITIMATE",
        "UNKNOWN"
    ]
    reason: str = Field(min_length=3, max_length=4000)


def _account_payload(account: Account) -> dict[str, object]:
    owner = account.owner
    return {
        "display_name": owner.display_name or owner.username,
        "username": owner.username,
        "upi_id": account.upi_id,
        "account_number": account.account_number,
        "balance": str(account.balance),
        "status": account.status
    }


def _transaction_payload(
    transaction: Transaction,
    prediction: Prediction | None
) -> dict[str, object]:
    return {
        "id": transaction.id,
        "reference": transaction.reference,
        "amount": str(transaction.amount),
        "currency": "INR",
        "source": transaction.source,
        "synthetic_scenario": transaction.synthetic_scenario,
        "synthetic_ground_truth": transaction.synthetic_ground_truth,
        "synthetic_label_source": transaction.synthetic_label_source,
        "live_inference": transaction.source != "DEMO_BOOTSTRAP",
        "status": transaction.status,
        "risk_level": transaction.risk_level,
        "risk_reasons": transaction.risk_reasons,
        "created_at": transaction.created_at,
        "sender_name": transaction.sender_display_name,
        "sender_upi_id": transaction.sender_upi_id,
        "receiver_name": transaction.receiver_display_name,
        "receiver_upi_id": transaction.receiver_upi_id,
        "prediction": {
            "ml_result": prediction.ml_result,
            "dl_result": prediction.dl_result,
            "graph_result": prediction.graph_result,
            "decision_result": prediction.decision_result,
            "model_versions": prediction.model_versions
        } if prediction else None
    }


def _audit_generator_action(
    db: Session,
    admin: User,
    action: str,
    entity_id: str,
    details: dict[str, object]
) -> None:
    db.add(AuditLog(
        actor_user_id=admin.id,
        action=action,
        entity_type="DemoDataGenerator",
        entity_id=entity_id,
        details={"synthetic": True, **details}
    ))
    db.commit()


@router.post("/customers")
def generate_customers(
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db)
):
    accounts, created_count = ensure_simulated_customers(db)
    _audit_generator_action(
        db,
        _admin,
        "DEMO_CUSTOMERS_GENERATED",
        "synthetic-customer-cohort",
        {"created": created_count, "total": len(accounts)}
    )
    return {
        "created": created_count,
        "total": len(accounts),
        "customers": [_account_payload(account) for account in accounts],
        "synthetic": True
    }


@router.post("/preview")
def preview_simulation(
    payload: SimulationStartRequest,
    db: Session = Depends(get_db)
):
    live_simulation.restore(db)
    live_since = datetime.now(timezone.utc) - timedelta(days=1)
    live_generated_today = db.query(func.count(Transaction.id)).filter(
        Transaction.source.in_(("SIMULATION", "SIMULATED_DEMO")),
        Transaction.idempotency_key.like("sim:%"),
        Transaction.created_at >= live_since
    ).scalar() or 0
    existing_customers = db.query(func.count(Account.id)).filter(
        Account.behaviour_profile == SIMULATION_PROFILE
    ).scalar() or 0
    remaining_daily_capacity = max(
        MAX_LIVE_TRANSACTIONS_PER_DAY - live_generated_today,
        0
    )
    estimated_seconds = (
        max(payload.transaction_count - 1, 0)
        * payload.interval_ms
        / 1000
    )
    active = live_simulation.snapshot()["status"] in {
        "RUNNING",
        "PAUSED",
        "STOPPING",
        "INTERRUPTED"
    }
    return {
        "scenario": payload.scenario,
        "transaction_count": payload.transaction_count,
        "interval_ms": payload.interval_ms,
        "estimated_interval_duration_seconds": estimated_seconds,
        "existing_synthetic_customers": existing_customers,
        "customers_to_create_on_start": max(
            TARGET_SIMULATED_CUSTOMERS - existing_customers,
            0
        ),
        "live_generated_last_24h": live_generated_today,
        "remaining_daily_capacity": remaining_daily_capacity,
        "run_limit": MAX_LIVE_TRANSACTIONS_PER_RUN,
        "daily_limit": MAX_LIVE_TRANSACTIONS_PER_DAY,
        "can_start": (
            not active
            and payload.transaction_count <= remaining_daily_capacity
        ),
        "blocked_reason": (
            "Another generator run is active or interrupted."
            if active
            else "The requested run exceeds remaining daily capacity."
            if payload.transaction_count > remaining_daily_capacity
            else None
        ),
        "dry_run": True,
        "synthetic": True
    }


@router.post("/bootstrap-history")
def bootstrap_history(
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db)
):
    result = bootstrap_demo_history(db)
    _audit_generator_action(
        db,
        _admin,
        "DEMO_HISTORY_BOOTSTRAPPED",
        "synthetic-historical-transactions",
        result
    )
    return {**result, "synthetic": True, "live_inference": False}


@router.post("/transactions/{transaction_id}/label")
def label_synthetic_transaction(
    transaction_id: str,
    payload: SyntheticLabelRequest,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db)
):
    transaction = db.get(Transaction, transaction_id)
    if transaction is None or transaction.source not in {
        "SIMULATION",
        "SIMULATED_DEMO",
        "DEMO_BOOTSTRAP"
    }:
        raise ApplicationError(
            404,
            "SYNTHETIC_TRANSACTION_NOT_FOUND",
            "A synthetic transaction with that ID was not found."
        )
    label_value = {
        "CONFIRMED_FRAUD": True,
        "CONFIRMED_LEGITIMATE": False,
        "UNKNOWN": None
    }[payload.label]
    transaction.synthetic_ground_truth = label_value
    transaction.synthetic_label_source = "ADMIN_REVIEW"
    db.add(AuditLog(
        actor_user_id=admin.id,
        action="SYNTHETIC_GROUND_TRUTH_ASSIGNED",
        entity_type="Transaction",
        entity_id=transaction.id,
        details={
            "label": payload.label,
            "reason": payload.reason.strip(),
            "source": "ADMIN_REVIEW"
        }
    ))
    db.commit()
    return {
        "transaction_id": transaction.id,
        "label": payload.label,
        "label_source": transaction.synthetic_label_source,
        "synthetic": True
    }


@router.post("/start")
async def start_simulation(
    payload: SimulationStartRequest,
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db)
):
    live_simulation.restore(db)
    live_simulation.ensure_startable()
    live_since = datetime.now(timezone.utc) - timedelta(days=1)
    live_generated_today = db.query(func.count(Transaction.id)).filter(
        Transaction.source.in_(("SIMULATION", "SIMULATED_DEMO")),
        Transaction.idempotency_key.like("sim:%"),
        Transaction.created_at >= live_since
    ).scalar() or 0
    if live_generated_today + payload.transaction_count > MAX_LIVE_TRANSACTIONS_PER_DAY:
        raise ApplicationError(
            429,
            "DEMO_GENERATION_RATE_LIMIT",
            "The live synthetic generation limit is 1,000 transactions per rolling 24 hours."
        )
    accounts, created_count = ensure_simulated_customers(db)
    participants = [
        {
            "user_id": account.user_id,
            "account_id": account.id,
            "account_number": account.account_number
        }
        for account in accounts
    ]
    state = live_simulation.start(
        participants,
        payload.transaction_count,
        payload.scenario,
        payload.interval_ms,
        created_count,
        str(_admin.id)
    )
    _audit_generator_action(
        db,
        _admin,
        "DEMO_LIVE_GENERATION_STARTED",
        str(state["run_id"]),
        {
            "scenario": payload.scenario,
            "transaction_count": payload.transaction_count,
            "interval_ms": payload.interval_ms
        }
    )
    return {
        **state,
        "accounts": [_account_payload(account) for account in accounts]
    }


@router.post("/pause")
async def pause_simulation(
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db)
):
    live_simulation.restore(db)
    state = live_simulation.pause()
    _audit_generator_action(
        db, _admin, "DEMO_LIVE_GENERATION_PAUSED",
        str(state.get("run_id") or "unknown"), {}
    )
    return state


@router.post("/resume")
async def resume_simulation(
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db)
):
    live_simulation.restore(db)
    state = live_simulation.resume()
    _audit_generator_action(
        db, _admin, "DEMO_LIVE_GENERATION_RESUMED",
        str(state.get("run_id") or "unknown"), {}
    )
    return state


@router.post("/stop")
async def stop_simulation(
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db)
):
    live_simulation.restore(db)
    state = live_simulation.stop()
    _audit_generator_action(
        db, _admin, "DEMO_LIVE_GENERATION_STOPPED",
        str(state.get("run_id") or "unknown"), {}
    )
    return state


@router.get("/status")
def simulation_status(
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db)
):
    live_simulation.restore(db)
    state = live_simulation.snapshot()
    run_id = state.get("run_id")
    key_prefix = f"sim:{run_id}:%" if run_id else "sim:%"
    transactions = db.query(Transaction).filter(
        Transaction.idempotency_key.like(key_prefix)
    ).order_by(Transaction.created_at.desc()).limit(500).all()
    predictions = {
        item.transaction_id: item
        for item in db.query(Prediction).filter(
            Prediction.transaction_id.in_(
                [transaction.id for transaction in transactions]
            )
        ).all()
    } if transactions else {}

    account_query = db.query(Account).join(User).filter(
        Account.behaviour_profile == SIMULATION_PROFILE
    ).order_by(Account.id)
    accounts = account_query.all()
    all_synthetic_transactions = db.query(Transaction).filter(
        Transaction.source.in_(
            ("SIMULATION", "SIMULATED_DEMO", "DEMO_BOOTSTRAP")
        )
    )
    status_counts = {
        status: count
        for status, count in all_synthetic_transactions.with_entities(
            Transaction.status,
            func.count(Transaction.id)
        ).group_by(Transaction.status).all()
    }
    scenario_counts = {
        scenario: count
        for scenario, count in all_synthetic_transactions.with_entities(
            Transaction.synthetic_scenario,
            func.count(Transaction.id)
        ).filter(
            Transaction.synthetic_scenario.is_not(None)
        ).group_by(Transaction.synthetic_scenario).all()
    }
    prediction_count = db.query(func.count(Prediction.id)).join(
        Transaction,
        Prediction.transaction_id == Transaction.id
    ).filter(
        Transaction.source.in_(
            ("SIMULATION", "SIMULATED_DEMO", "DEMO_BOOTSTRAP")
        )
    ).scalar() or 0
    ground_truth_count = all_synthetic_transactions.filter(
        Transaction.synthetic_ground_truth.is_not(None)
    ).count()
    confirmed_fraud_count = all_synthetic_transactions.filter(
        Transaction.synthetic_ground_truth.is_(True)
    ).count()
    confirmed_legitimate_count = all_synthetic_transactions.filter(
        Transaction.synthetic_ground_truth.is_(False)
    ).count()
    unknown_label_count = all_synthetic_transactions.filter(
        Transaction.synthetic_ground_truth.is_(None),
        Transaction.synthetic_label_source.is_not(None)
    ).count()
    live_generated_today = db.query(func.count(Transaction.id)).filter(
        Transaction.source.in_(("SIMULATION", "SIMULATED_DEMO")),
        Transaction.idempotency_key.like("sim:%"),
        Transaction.created_at >= datetime.now(timezone.utc) - timedelta(days=1)
    ).scalar() or 0
    recent_synthetic_transactions = all_synthetic_transactions.order_by(
        Transaction.created_at.desc(),
        Transaction.id.desc()
    ).limit(10).all()
    recent_predictions = {
        item.transaction_id: item
        for item in db.query(Prediction).filter(
            Prediction.transaction_id.in_(
                [item.id for item in recent_synthetic_transactions]
            )
        ).all()
    } if recent_synthetic_transactions else {}
    flagged_accounts: dict[str, dict[str, object]] = {}
    all_events = [
        _transaction_payload(transaction, predictions.get(transaction.id))
        for transaction in transactions
    ]
    for event in all_events:
        if event["risk_level"] not in {"HIGH", "MEDIUM"}:
            continue
        for name_key, upi_key in (
            ("sender_name", "sender_upi_id"),
            ("receiver_name", "receiver_upi_id")
        ):
            upi_id = str(event[upi_key] or event[name_key])
            account_flag = flagged_accounts.setdefault(upi_id, {
                "display_name": event[name_key],
                "upi_id": event[upi_key],
                "risk_level": event["risk_level"],
                "flagged_transactions": 0
            })
            account_flag["flagged_transactions"] = (
                int(account_flag["flagged_transactions"]) + 1
            )
            if event["risk_level"] == "HIGH":
                account_flag["risk_level"] = "HIGH"

    return {
        **state,
        "generated_at": datetime.now(timezone.utc),
        "statistics": {
            "customers": len(accounts),
            "transactions": all_synthetic_transactions.count(),
            "normal_transactions": scenario_counts.get("NORMAL", 0),
            "suspicious_scenario_transactions": sum(
                count for scenario, count in scenario_counts.items()
                if scenario != "NORMAL"
            ),
            "blocked_transactions": status_counts.get("BLOCKED", 0),
            "pending_review_transactions": status_counts.get("UNDER_REVIEW", 0),
            "completed_transactions": status_counts.get("COMPLETED", 0),
            "transactions_with_live_prediction": prediction_count,
            "ground_truth_labels_assigned": ground_truth_count,
            "confirmed_fraud_labels": confirmed_fraud_count,
            "confirmed_legitimate_labels": confirmed_legitimate_count,
            "unknown_labels": unknown_label_count,
            "live_transactions_last_24h": live_generated_today,
            "live_transaction_limit_per_24h": MAX_LIVE_TRANSACTIONS_PER_DAY
        },
        "accounts": [_account_payload(account) for account in accounts],
        "recent_transactions": all_events[:25],
        "recent_generation_activity": [
            _transaction_payload(item, recent_predictions.get(item.id))
            for item in recent_synthetic_transactions
        ],
        "flagged_accounts": list(flagged_accounts.values())
    }
