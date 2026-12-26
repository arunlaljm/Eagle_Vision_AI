from __future__ import annotations

from dataclasses import asdict
from datetime import timedelta, timezone
from decimal import Decimal
from functools import lru_cache
import logging
import threading
from typing import TYPE_CHECKING

from app.models.account import Account
from app.models.transaction import Transaction
from app.services.behavioral_risk_service import assess_amount_deviation

if TYPE_CHECKING:
    from ai_engine.decision_engine.schemas import TransactionInput


logger = logging.getLogger("eagle_vision.ai")
_model_initialization_lock = threading.Lock()
_assessment_gate = threading.BoundedSemaphore(2)


@lru_cache(maxsize=1)
def _cached_ml_dl_integration():
    from ai_engine.decision_engine.ml_dl_integration import MLDLIntegration

    return MLDLIntegration()


def _ml_dl_integration():
    with _model_initialization_lock:
        return _cached_ml_dl_integration()


def preload_transaction_models():
    try:
        _ml_dl_integration()
    except (
        EOFError,
        FileNotFoundError,
        ImportError,
        KeyError,
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
    ):
        logger.exception(
            "Fraud models could not be preloaded; transactions will remain "
            "incomplete and require review until model availability is restored."
        )


def _transaction_input(
    transaction: Transaction,
    sender: Account,
    receiver: Account
) -> TransactionInput:
    from ai_engine.decision_engine.schemas import TransactionInput

    amount = float(transaction.amount)
    sender_before = float(transaction.sender_balance_before)
    receiver_before = float(transaction.receiver_balance_before)
    return TransactionInput(
        transaction_id=transaction.id,
        sender_account=sender.account_number,
        receiver_account=receiver.account_number,
        amount=amount,
        transaction_type=transaction.transaction_type,
        sender_old_balance=sender_before,
        sender_new_balance=max(0.0, sender_before - amount),
        receiver_old_balance=receiver_before,
        receiver_new_balance=receiver_before + amount,
        step=transaction.step,
        timestamp=transaction.created_at
    )


def _incomplete_assessment(
    transaction,
    sender,
    receiver,
    history,
    graph_history,
    behavioral_result,
    velocity_result
):
    from ai_engine.decision_engine.hybrid_engine import HybridDecisionEngine

    current = _transaction_input(transaction, sender, receiver)
    decision = HybridDecisionEngine().assess(
        current,
        None,
        None,
        None,
        behavioral_result=behavioral_result,
        velocity_result=velocity_result
    )
    decision.risk_reasons.append(
        "Fraud assessment capacity is busy; human review is required."
    )
    return {
        "ml_result": None,
        "dl_result": None,
        "graph_result": None,
        "decision_result": asdict(decision),
        "model_versions": {
            "ml": "xgboost_pipeline.pkl",
            "dl": "lstm_autoencoder_real.pth",
            "graph": "NetworkX graph risk heuristics",
            "signal_status": {
                "ml": "BUSY",
                "dl": "BUSY",
                "graph": "BUSY"
            },
            "signal_reasons": {
                "ml": "Fraud assessment capacity is busy.",
                "dl": "Fraud assessment capacity is busy.",
                "graph": "Fraud assessment capacity is busy."
            },
            "history_context": _history_context(history, graph_history)
        }
    }


def _history_context(
    history: list[Transaction],
    graph_history: list[Transaction]
) -> dict[str, int | bool]:
    from ai_engine.decision_engine.ml_dl_integration import SEQUENCE_LENGTH

    completed_sender_history = sum(
        item.status == "COMPLETED"
        for item in history
    )
    prior_required = SEQUENCE_LENGTH - 1
    return {
        "sender_completed_transactions": completed_sender_history,
        "lstm_prior_transactions_required": prior_required,
        "lstm_warmed_up": completed_sender_history >= prior_required,
        "graph_history_completed_transactions": len(graph_history)
    }


def assess_transaction(
    transaction: Transaction,
    sender: Account,
    receiver: Account,
    history: list[Transaction],
    graph_history: list[Transaction]
) -> dict:
    behavioral_result = assess_amount_deviation(
        transaction.amount,
        [item.amount for item in history]
    )
    velocity_result = _transaction_velocity(
        transaction,
        receiver,
        history,
        graph_history
    )
    if not _assessment_gate.acquire(blocking=False):
        return _incomplete_assessment(
            transaction,
            sender,
            receiver,
            history,
            graph_history,
            behavioral_result,
            velocity_result
        )
    try:
        return _assess_transaction(
            transaction,
            sender,
            receiver,
            history,
            graph_history,
            behavioral_result,
            velocity_result
        )
    finally:
        _assessment_gate.release()


def _assess_transaction(
    transaction: Transaction,
    sender: Account,
    receiver: Account,
    history: list[Transaction],
    graph_history: list[Transaction],
    behavioral_result,
    velocity_result
) -> dict:
    import pandas as pd

    from ai_engine.decision_engine.graph_integration import GraphRiskIntegration
    from ai_engine.decision_engine.hybrid_engine import HybridDecisionEngine
    from ai_engine.graph.graph_analysis import run_graph_analysis

    current = _transaction_input(transaction, sender, receiver)
    history_inputs = [
        _transaction_input(
            item,
            item.sender_account,
            item.receiver_account
        )
        for item in history
        if item.status == "COMPLETED"
        and item.sender_account is not None
        and item.receiver_account is not None
    ]

    ml_result = None
    dl_result = None
    dl_status = "UNAVAILABLE"
    dl_status_reason = None
    ml_status = "UNAVAILABLE"
    ml_status_reason = None
    ml_version = "xgboost_pipeline.pkl"

    try:
        model_results = _ml_dl_integration().predict(current, history_inputs)
        ml_result = model_results["ml_result"]
        ml_version = model_results["ml_version"]
        dl_result = model_results["dl_result"]
        ml_status = model_results["ml_status"]
        ml_status_reason = model_results["ml_status_reason"]
        dl_status = model_results["dl_status"]
        dl_status_reason = model_results["dl_status_reason"]
    except (
        EOFError,
        FileNotFoundError,
        ImportError,
        KeyError,
        OSError,
        RuntimeError,
        TypeError,
        ValueError
    ) as error:
        logger.exception("ML/DL assessment failed for transaction %s", transaction.id)
        ml_status = "FAILED"
        dl_status = "FAILED"
        dl_status_reason = f"Model inference failed ({type(error).__name__})."

    graph_result = None
    sender_graph_result = None
    receiver_graph_result = None
    graph_status = "FAILED"
    graph_status_reason = None
    graph_records = [
        {
            "nameOrig": item.sender_account.account_number,
            "nameDest": item.receiver_account.account_number,
            "amount": float(item.amount),
            "step": index
        }
        for index, item in enumerate(reversed(graph_history))
        if item.sender_account is not None
    ]
    graph_records.append({
        "nameOrig": sender.account_number,
        "nameDest": receiver.account_number,
        "amount": float(transaction.amount),
        "step": len(graph_records)
    })
    graph_frame = pd.DataFrame(graph_records)
    try:
        graph_analysis = run_graph_analysis(graph_frame)
        sender_graph_result = GraphRiskIntegration.summarize(
            graph_analysis,
            sender.account_number
        )
        receiver_graph_result = GraphRiskIntegration.summarize(
            graph_analysis,
            receiver.account_number
        )
        graph_result = _combine_graph_results(
            sender_graph_result,
            receiver_graph_result
        )
        graph_status = (
            "READY"
            if graph_result.graph_risk_score is not None
            else "INCOMPLETE"
        )
    except (KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
        logger.exception("Graph assessment failed for transaction %s", transaction.id)
        graph_status_reason = (
            f"Graph analysis failed ({type(error).__name__})."
        )

    decision = HybridDecisionEngine().assess(
        current,
        ml_result,
        dl_result,
        graph_result,
        behavioral_result=behavioral_result,
        velocity_result=velocity_result
    )
    additional_reasons = [
        reason
        for reason in (
            ml_status_reason,
            dl_status_reason,
            graph_status_reason
        )
        if reason
    ]
    decision.risk_reasons.extend(additional_reasons)

    return {
        "ml_result": asdict(ml_result) if ml_result is not None else None,
        "dl_result": asdict(dl_result) if dl_result is not None else None,
        "graph_result": (
            {
                **asdict(graph_result),
                "sender_account": (
                    asdict(sender_graph_result)
                    if sender_graph_result is not None else None
                ),
                "receiver_account": (
                    asdict(receiver_graph_result)
                    if receiver_graph_result is not None else None
                )
            }
            if graph_result is not None else None
        ),
        "decision_result": asdict(decision),
        "model_versions": {
            "ml": ml_version,
            "dl": "lstm_autoencoder_real.pth",
            "graph": "NetworkX graph risk heuristics",
            "signal_status": {
                "ml": ml_status,
                "dl": dl_status,
                "graph": graph_status
            },
            "signal_reasons": {
                "ml": ml_status_reason,
                "dl": dl_status_reason,
                "graph": graph_status_reason
            },
            "history_context": _history_context(history, graph_history)
        }
    }


def _combine_graph_results(sender_result, receiver_result):
    from ai_engine.decision_engine.schemas import GraphRiskResult

    if (
        sender_result is None
        or receiver_result is None
        or sender_result.graph_risk_score is None
        or receiver_result.graph_risk_score is None
    ):
        return GraphRiskResult(
            graph_risk_score=None,
            risk_level="UNKNOWN",
            risk_reasons=[
                "Sender and receiver graph risk must both be available."
            ]
        )

    risk_rank = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
    risk_level = max(
        (sender_result.risk_level, receiver_result.risk_level),
        key=risk_rank.__getitem__
    )
    reasons = [
        f"Sender account graph: {reason}"
        for reason in sender_result.risk_reasons
    ] + [
        f"Receiver account graph: {reason}"
        for reason in receiver_result.risk_reasons
    ]
    return GraphRiskResult(
        graph_risk_score=max(
            sender_result.graph_risk_score,
            receiver_result.graph_risk_score
        ),
        risk_level=risk_level,
        risk_reasons=reasons
    )


def _utc_naive(value):
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _transaction_velocity(
    transaction: Transaction,
    receiver: Account,
    history: list[Transaction],
    graph_history: list[Transaction]
):
    from ai_engine.decision_engine.schemas import TransactionVelocityResult

    window_hours = 24
    current_time = _utc_naive(transaction.created_at)
    window_start = current_time - timedelta(hours=window_hours)
    sender_attempts = [
        item
        for item in history
        if item.transaction_type == "TRANSFER"
        and item.created_at is not None
        and window_start <= _utc_naive(item.created_at) <= current_time
    ]
    receiver_attempts = [
        item
        for item in graph_history
        if item.transaction_type == "TRANSFER"
        and item.sender_account_id == receiver.id
        and item.created_at is not None
        and window_start <= _utc_naive(item.created_at) <= current_time
    ]
    previous_sender_times = [
        _utc_naive(item.created_at)
        for item in sender_attempts
    ]
    seconds_since_previous = (
        (current_time - max(previous_sender_times)).total_seconds()
        if previous_sender_times
        else None
    )
    return TransactionVelocityResult(
        window_hours=window_hours,
        prior_sender_attempts=len(sender_attempts),
        prior_sender_amount=float(sum(
            (Decimal(str(item.amount)) for item in sender_attempts),
            Decimal("0")
        )),
        prior_same_receiver_attempts=sum(
            item.receiver_account_id == receiver.id
            for item in sender_attempts
        ),
        prior_receiver_outgoing_attempts=len(receiver_attempts),
        seconds_since_previous_sender_attempt=seconds_since_previous
    )
