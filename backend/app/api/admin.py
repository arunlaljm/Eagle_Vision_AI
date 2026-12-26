from datetime import datetime, timezone
from decimal import Decimal
import os
import threading
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased, joinedload

from app.api.dependencies import require_master_admin, require_roles
from app.core.security import hash_password
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse
import csv
import io
from app.database.database import get_db
from app.models.account import Account
from app.models.audit_log import AuditLog
from app.models.investigation import Investigation
from app.models.transaction import Transaction
from app.models.user import User
from app.schemas.auth import RegisterRequest, UserResponse
from app.core.security import hash_password


router = APIRouter(prefix="/admin", tags=["administration"])

_rag_pipeline = None
_rag_pipeline_init_lock = threading.Lock()
_rag_request_gate = threading.BoundedSemaphore(1)


def _get_rag_pipeline():
    global _rag_pipeline
    if _rag_pipeline is None:
        with _rag_pipeline_init_lock:
            if _rag_pipeline is None:
                from ai_engine.rag.rag_pipeline import RAGPipeline

                _rag_pipeline = RAGPipeline()
    return _rag_pipeline


def _production_transactions(db: Session):
    sender_account = aliased(Account)
    receiver_account = aliased(Account)
    return db.query(Transaction).outerjoin(
        sender_account,
        Transaction.sender_account_id == sender_account.id
    ).join(
        receiver_account,
        Transaction.receiver_account_id == receiver_account.id
    ).filter(
        Transaction.source == "PRODUCTION",
        or_(
            sender_account.id.is_(None),
            sender_account.behaviour_profile != "SIMULATION_CUSTOMER"
        ),
        receiver_account.behaviour_profile != "SIMULATION_CUSTOMER"
    )


def _demo_transactions(db: Session):
    return db.query(Transaction).filter(
        Transaction.source.in_((
            "SIMULATION",
            "SIMULATED_DEMO",
            "DEMO_BOOTSTRAP"
        ))
    )


def _currency_amount(value) -> str:
    return f"{Decimal(str(value or 0)).quantize(Decimal('0.01')):.2f}"


def _transfer_value_by_status(transactions):
    rows = transactions.filter(
        Transaction.transaction_type == "TRANSFER"
    ).with_entities(
        Transaction.status,
        func.coalesce(func.sum(Transaction.amount), 0)
    ).group_by(Transaction.status).all()
    return {
        transaction_status: _currency_amount(amount)
        for transaction_status, amount in rows
    }


class RAGQueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=10)


@router.get("/rag/health", dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))])
def rag_health():
    try:
        import json
        from urllib.request import urlopen
        ollama_base_url = os.getenv(
            "OLLAMA_BASE_URL",
            "http://127.0.0.1:11434"
        ).rstrip("/")
        with urlopen(
            f"{ollama_base_url}/api/tags",
            timeout=1.5
        ) as response:
            payload = json.loads(response.read().decode("utf-8"))
        available = [
            model.get("name") or model.get("model") or ""
            for model in payload.get("models", [])
        ]
        return {
            "status": "READY" if any("finsight-llm" in name for name in available) else "UNAVAILABLE",
            "configured_model": "finsight-llm",
            "available_models": available,
            "reason": None if any("finsight-llm" in name for name in available) else "Configured Ollama model is not installed."
        }
    except Exception as error:
        return {
            "status": "UNAVAILABLE",
            "configured_model": "finsight-llm",
            "available_models": [],
            "reason": f"Local Ollama service unavailable ({type(error).__name__})."
        }


@router.post("/rag/query", dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))])
def rag_query(payload: RAGQueryRequest):
    if not _rag_request_gate.acquire(blocking=False):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="RAG assistant is busy. Retry shortly."
        )
    try:
        return _get_rag_pipeline().generate_answer(
            payload.question,
            top_k=payload.top_k
        )
    except RuntimeError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"RAG assistant is unavailable: {str(error)}"
        ) from error
    except (FileNotFoundError, ImportError, OSError, RuntimeError, TypeError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"RAG assistant is unavailable: {type(error).__name__}."
        ) from error
    finally:
        _rag_request_gate.release()


@router.get("/model-health", dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))])
def model_health():
    from pathlib import Path
    backend_dir = Path(__file__).resolve().parents[2]
    model_dir = backend_dir / "saved_models"
    root_model_dir = backend_dir.parent / "saved_models"
    xgboost_path = model_dir / "xgboost_pipeline.pkl"
    if not xgboost_path.exists():
        xgboost_path = root_model_dir / "xgboost_pipeline.pkl"
    if not xgboost_path.exists():
        xgboost_path = model_dir / "logistic_regression_pipeline.pkl"
    artifacts = {
        "xgboost": xgboost_path,
        "lstm": model_dir / "lstm_autoencoder_real.pth",
        "scaler": model_dir / "lstm_scaler.pkl",
        "threshold": model_dir / "lstm_threshold.json"
    }
    availability = {name: path.exists() for name, path in artifacts.items()}
    from ai_engine.ml.predict import get_deployed_model_version

    return {
        "generated_at": datetime.now(timezone.utc),
        "models": {
            "xgboost": {
                "status": "READY" if availability["xgboost"] else "UNAVAILABLE",
                "artifact": artifacts["xgboost"].name,
                "version": get_deployed_model_version()
            },
            "lstm": {
                "status": "READY" if availability["lstm"] and availability["scaler"] else "UNAVAILABLE",
                "artifact": artifacts["lstm"].name
            },
            "graph": {
                "status": "READY",
                "artifact": "NetworkX graph risk heuristics"
            }
        }
    }


@router.get("/reports/summary", dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))])
def reports_summary(db: Session = Depends(get_db)):
    transactions = _production_transactions(db)
    demo_transactions = _demo_transactions(db)
    status_counts = dict(transactions.with_entities(
        Transaction.status,
        func.count(Transaction.id)
    ).group_by(Transaction.status).all())
    transfer_values = _transfer_value_by_status(transactions)
    completed_transfer_value = transfer_values.get("COMPLETED", "0.00")
    return {
        "generated_at": datetime.now(timezone.utc),
        "transactions": transactions.with_entities(func.count(Transaction.id)).scalar() or 0,
        "approved": status_counts.get("COMPLETED", 0),
        "under_review": status_counts.get("UNDER_REVIEW", 0),
        "blocked": status_counts.get("BLOCKED", 0),
        "rejected": status_counts.get("REJECTED", 0),
        "declined": status_counts.get("DECLINED", 0),
        "transaction_value": {
            "completed_transfers": completed_transfer_value,
            "all_transfers": _currency_amount(
                sum((Decimal(value) for value in transfer_values.values()), Decimal("0.00"))
            ),
            "transfers_by_status": transfer_values
        },
        "demo_transactions": demo_transactions.with_entities(func.count(Transaction.id)).scalar() or 0,
        "investigations": db.query(func.count(Investigation.id)).join(
            Transaction,
            Investigation.transaction_id == Transaction.id
        ).filter(Transaction.source == "PRODUCTION").scalar() or 0,
        "open_investigations": db.query(func.count(Investigation.id)).join(
            Transaction,
            Investigation.transaction_id == Transaction.id
        ).filter(
            Transaction.source == "PRODUCTION",
            Investigation.status == "OPEN"
        ).scalar() or 0
    }


@router.get("/reports/export", dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))])
def export_transactions(db: Session = Depends(get_db)):
    transactions = _production_transactions(db).order_by(
        Transaction.created_at.desc()
    ).limit(10000).all()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["reference", "sender", "receiver", "amount", "status", "risk_level", "created_at"])
    for transaction in transactions:
        writer.writerow([
            transaction.reference,
            transaction.sender_account_number,
            transaction.receiver_account_number,
            str(transaction.amount),
            transaction.status,
            transaction.risk_level,
            transaction.created_at.isoformat() if transaction.created_at else ""
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=eagle-vision-transactions.csv"}
    )


@router.get("/dashboard", dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))])
def dashboard_summary(db: Session = Depends(get_db)):
    production_transactions = _production_transactions(db)
    demo_transactions = _demo_transactions(db)
    transaction_statuses = production_transactions.with_entities(
        Transaction.status,
        func.count(Transaction.id)
    ).group_by(Transaction.status).all()
    risk_distribution = production_transactions.with_entities(
        Transaction.risk_level,
        func.count(Transaction.id)
    ).group_by(Transaction.risk_level).all()
    transaction_types = production_transactions.with_entities(
        Transaction.transaction_type,
        func.count(Transaction.id)
    ).group_by(Transaction.transaction_type).all()
    transfer_values = _transfer_value_by_status(production_transactions)
    investigation_statuses = db.query(
        Investigation.status,
        func.count(Investigation.id)
    ).join(
        Transaction,
        Investigation.transaction_id == Transaction.id
    ).filter(
        Transaction.source == "PRODUCTION"
    ).group_by(Investigation.status).all()
    return {
        "generated_at": datetime.now(timezone.utc),
        "totals": {
            "users": db.query(func.count(User.id)).outerjoin(Account).filter(
                or_(
                    Account.id.is_(None),
                    Account.behaviour_profile != "SIMULATION_CUSTOMER"
                )
            ).scalar() or 0,
            "accounts": db.query(func.count(Account.id)).filter(
                Account.behaviour_profile != "SIMULATION_CUSTOMER"
            ).scalar() or 0,
            "transactions": production_transactions.with_entities(func.count(Transaction.id)).scalar() or 0,
            "demo_transactions": demo_transactions.with_entities(func.count(Transaction.id)).scalar() or 0,
            "investigations": db.query(func.count(Investigation.id)).scalar() or 0
        },
        "transactions_by_status": {
            status: count for status, count in transaction_statuses
        },
        "transactions_by_type": {
            transaction_type: count
            for transaction_type, count in transaction_types
        },
        "transaction_value": {
            "completed_transfers": transfer_values.get("COMPLETED", "0.00"),
            "all_transfers": _currency_amount(
                sum((Decimal(value) for value in transfer_values.values()), Decimal("0.00"))
            ),
            "transfers_by_status": transfer_values
        },
        "transactions_by_risk": {
            risk: count for risk, count in risk_distribution
        },
        "investigations_by_status": {
            status: count for status, count in investigation_statuses
        }
    }


@router.get(
    "/network",
    dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))]
)
def get_transaction_network(
    db: Session = Depends(get_db),
    source: Literal[
        "PRODUCTION",
        "SIMULATION",
        "SIMULATED_DEMO",
        "DEMO_BOOTSTRAP",
        "DEMO",
        "ALL"
    ] = "PRODUCTION"
):
    import pandas as pd

    from ai_engine.decision_engine.graph_integration import GraphRiskIntegration
    from ai_engine.graph.graph_analysis import run_graph_analysis

    selected_sources = (
        ("SIMULATION", "SIMULATED_DEMO", "DEMO_BOOTSTRAP")
        if source == "DEMO"
        else (
            "PRODUCTION",
            "SIMULATION",
            "SIMULATED_DEMO",
            "DEMO_BOOTSTRAP"
        )
        if source == "ALL"
        else (source,)
    )
    transaction_query = db.query(Transaction)
    if source == "PRODUCTION":
        transaction_query = _production_transactions(db)
    transactions = transaction_query.filter(
        Transaction.transaction_type == "TRANSFER",
        Transaction.sender_account_id.is_not(None),
        Transaction.status == "COMPLETED",
        Transaction.source.in_(selected_sources)
    ).options(
        joinedload(Transaction.sender_account).joinedload(Account.owner),
        joinedload(Transaction.receiver_account).joinedload(Account.owner)
    ).order_by(
        Transaction.created_at.desc(),
        Transaction.id.desc()
    ).limit(2000).all()

    pending = db.query(Transaction).filter(
        Transaction.transaction_type == "TRANSFER",
        Transaction.sender_account_id.is_not(None),
        Transaction.source.in_(selected_sources),
        Transaction.status.in_((
            "UNDER_REVIEW",
            "BLOCKED",
            "REJECTED",
            "DECLINED",
            "PROCESSING",
            "DECIDING"
        ))
    ).options(
        joinedload(Transaction.sender_account).joinedload(Account.owner),
        joinedload(Transaction.receiver_account).joinedload(Account.owner)
    ).order_by(
        Transaction.created_at.desc(),
        Transaction.id.desc()
    ).limit(500).all()

    def transaction_payload(item: Transaction) -> dict[str, object]:
        return {
            "transaction_id": item.id,
            "reference": item.reference,
            "source": item.source,
            "status": item.status,
            "risk_level": item.risk_level,
            "sender_account": item.sender_account.account_number,
            "sender_name": (
                item.sender_account.owner.display_name
                or item.sender_account.owner.username
            ),
            "receiver_account": item.receiver_account.account_number,
            "receiver_name": (
                item.receiver_account.owner.display_name
                or item.receiver_account.owner.username
            ),
            "amount": float(item.amount),
            "timestamp": item.created_at.isoformat()
        }

    records = [
        {
            "nameOrig": item.sender_account.account_number,
            "nameDest": item.receiver_account.account_number,
            "amount": float(item.amount),
            "step": index
        }
        for index, item in enumerate(reversed(transactions))
    ]
    analysis = run_graph_analysis(pd.DataFrame(records)) if records else None
    accounts_by_number = {
        account.account_number: account
        for account in db.query(Account).join(User).all()
    }
    if analysis is None:
        return {
            "generated_at": datetime.now(timezone.utc),
            "source": source,
            "nodes": [],
            "edges": [],
            "communities": [],
            "non_money_movement_transactions": [
                transaction_payload(item) for item in pending
            ]
        }
    risk_scores = {
        str(row["account"]): {
            "risk_score": float(row["graph_risk_score"]),
            "risk_level": str(row["graph_risk_level"])
        }
        for _, row in analysis["risk_scores"].iterrows()
    }
    community_by_account: dict[str, int] = {}
    communities = []
    for _, row in analysis["communities"].iterrows():
        community_id = int(row["community_id"])
        accounts = [
            account.strip()
            for account in str(row["accounts"]).split(",")
            if account.strip()
        ]
        communities.append({
            "community_id": community_id,
            "account_count": int(row["account_count"]),
            "accounts": accounts
        })
        community_by_account.update(
            {account: community_id for account in accounts}
        )

    nodes = [
        {
            "account_number": str(account_number),
            "display_name": (
                accounts_by_number[str(account_number)].owner.display_name
                or accounts_by_number[str(account_number)].owner.username
            ) if str(account_number) in accounts_by_number else str(account_number),
            "upi_id": (
                accounts_by_number[str(account_number)].upi_id
            ) if str(account_number) in accounts_by_number else None,
            "balance": (
                str(accounts_by_number[str(account_number)].balance)
            ) if str(account_number) in accounts_by_number else None,
            "reserved_balance": (
                str(accounts_by_number[str(account_number)].reserved_balance)
            ) if str(account_number) in accounts_by_number else None,
            "account_status": (
                accounts_by_number[str(account_number)].status
            ) if str(account_number) in accounts_by_number else None,
            "behaviour_profile": (
                accounts_by_number[str(account_number)].behaviour_profile
            ) if str(account_number) in accounts_by_number else None,
            **risk_scores.get(
                str(account_number),
                {"risk_score": None, "risk_level": "UNKNOWN"}
            ),
            "risk_reasons": GraphRiskIntegration.summarize(
                analysis,
                str(account_number)
            ).risk_reasons,
            "community_id": community_by_account.get(str(account_number))
        }
        for account_number in analysis["graph"].nodes
    ]
    transactions_by_edge: dict[tuple[str, str], list[dict[str, object]]] = {}
    for item in transactions:
        edge_key = (
            item.sender_account.account_number,
            item.receiver_account.account_number
        )
        transactions_by_edge.setdefault(edge_key, []).append(
            transaction_payload(item)
        )
    edges = []
    for source_account, target_account, data in analysis["graph"].edges(data=True):
        edges.append({
            "source": str(source_account),
            "target": str(target_account),
            "amount": float(data["total_amount"]),
            "transaction_count": int(data["transaction_count"]),
            "transactions": transactions_by_edge.get(
                (str(source_account), str(target_account)),
                []
            )
        })
    return {
        "generated_at": datetime.now(timezone.utc),
        "source": source,
        "nodes": nodes,
        "edges": edges,
        "communities": communities,
        "non_money_movement_transactions": [
            transaction_payload(item) for item in pending
        ]
    }


@router.get("/admins", response_model=list[UserResponse])
def list_admins(
    _master: User = Depends(require_master_admin),
    db: Session = Depends(get_db)
):
    return db.query(User).filter(User.role == "ADMIN").order_by(User.created_at).all()


@router.post(
    "/admins",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
def create_admin(
    payload: RegisterRequest,
    master: User = Depends(require_master_admin),
    db: Session = Depends(get_db)
):
    admin = User(
        username=payload.username,
        email=str(payload.email).lower(),
        password_hash=hash_password(payload.password),
        role="ADMIN"
    )
    db.add(admin)
    try:
        db.flush()
        db.add(AuditLog(
            actor_user_id=master.id,
            action="ADMIN_CREATED",
            entity_type="User",
            entity_id=admin.id,
            details={"username": admin.username}
        ))
        db.commit()
        db.refresh(admin)
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email is already registered."
        ) from error
    return admin


@router.delete("/admins/{admin_id}", response_model=UserResponse)
def deactivate_admin(
    admin_id: str,
    master: User = Depends(require_master_admin),
    db: Session = Depends(get_db)
):
    admin = db.get(User, admin_id)
    if admin is None or admin.role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Administrator was not found."
        )
    if admin.id == master.id or admin.is_master_admin:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The master administrator cannot be deactivated."
        )
    admin.is_active = False
    db.add(AuditLog(
        actor_user_id=master.id,
        action="ADMIN_DEACTIVATED",
        entity_type="User",
        entity_id=admin.id,
        details={"username": admin.username}
    ))
    db.commit()
    db.refresh(admin)
    return admin
