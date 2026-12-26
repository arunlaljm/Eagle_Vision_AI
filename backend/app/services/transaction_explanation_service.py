from decimal import Decimal

from app.models.ledger_entry import LedgerEntry
from app.models.prediction import Prediction
from app.models.transaction import Transaction
from app.models.user import User


def _money(value) -> str:
    return f"₹{Decimal(str(value)).quantize(Decimal('0.01')):,.2f}"


def _movement_summary(
    transaction: Transaction,
    ledger_entries: list[LedgerEntry]
) -> tuple[str, bool]:
    postings = [
        entry for entry in ledger_entries
        if entry.entry_type == "POSTING"
    ]
    debit_entries = [entry for entry in postings if entry.side == "DEBIT"]
    credit_entries = [entry for entry in postings if entry.side == "CREDIT"]
    balanced = (
        len(postings) == 2
        and len(debit_entries) == 1
        and len(credit_entries) == 1
        and debit_entries[0].amount == transaction.amount
        and credit_entries[0].amount == transaction.amount
        and debit_entries[0].account_id == transaction.sender_account_id
        and credit_entries[0].account_id == transaction.receiver_account_id
    )
    if transaction.status == "COMPLETED":
        if balanced:
            return "Completed with balanced debit and credit ledger postings.", True
        return (
            "Status is completed, but the expected ledger postings were not "
            "found; verify the ledger before relying on this status.",
            False
        )
    if transaction.status == "UNDER_REVIEW":
        return (
            "Funds are reserved while review is pending; no posting has "
            "completed.",
            False
        )
    if transaction.status == "BLOCKED":
        return "Transfer was blocked; money was not moved.", False
    if transaction.status == "REJECTED":
        return "Transfer was rejected; money was not moved.", False
    return (
        f"Transaction status is {transaction.status}; no completed ledger "
        "movement is established.",
        False
    )


def build_transaction_explanation(
    transaction: Transaction,
    prediction: Prediction,
    ledger_entries: list[LedgerEntry],
    decision_actor: User | None
) -> dict[str, object]:
    decision = prediction.decision_result or {}
    model_versions = prediction.model_versions or {}
    signal_status = model_versions.get("signal_status") or {}
    signal_reasons = model_versions.get("signal_reasons") or {}
    history_context = model_versions.get("history_context")
    ml_result = prediction.ml_result or {}
    dl_result = prediction.dl_result or {}
    graph_result = prediction.graph_result or {}
    behavioral = decision.get("behavioral_result") or {}
    velocity = decision.get("velocity_result") or {}

    movement, money_moved = _movement_summary(
        transaction,
        ledger_entries
    )
    missing_signals = decision.get("missing_signals") or []
    risk_reasons = decision.get("risk_reasons") or transaction.risk_reasons or []

    technical = {
        "transaction": {
            "id": transaction.id,
            "reference": transaction.reference,
            "type": transaction.transaction_type,
            "amount": str(transaction.amount),
            "currency": "INR",
            "status": transaction.status,
            "source": transaction.source,
            "created_at": (
                transaction.created_at.isoformat()
                if transaction.created_at else None
            ),
            "sender": transaction.sender_display_name,
            "receiver": transaction.receiver_display_name
        },
        "historical_context": {
            "stored": history_context is not None,
            "sender_completed_transactions": (
                history_context.get("sender_completed_transactions")
                if isinstance(history_context, dict) else None
            ),
            "lstm_prior_transactions_required": (
                history_context.get("lstm_prior_transactions_required")
                if isinstance(history_context, dict) else None
            ),
            "lstm_warmed_up": (
                history_context.get("lstm_warmed_up")
                if isinstance(history_context, dict) else None
            ),
            "amount_deviation_prior_outgoing_attempts": (
                behavioral.get("baseline_sample_size")
            ),
            "graph_history_completed_transactions": (
                history_context.get("graph_history_completed_transactions")
                if isinstance(history_context, dict) else None
            )
        },
        "signals": {
            "xgboost": {
                "status": signal_status.get("ml", "UNAVAILABLE"),
                "reason": signal_reasons.get("ml"),
                "model_version": model_versions.get("ml"),
                "fraud_probability": ml_result.get("fraud_probability"),
                "prediction": ml_result.get("prediction")
            },
            "lstm": {
                "status": signal_status.get("dl", "UNAVAILABLE"),
                "reason": signal_reasons.get("dl"),
                "model_version": model_versions.get("dl"),
                "reconstruction_error": dl_result.get("anomaly_score"),
                "threshold": dl_result.get("threshold"),
                "is_anomaly": dl_result.get("is_anomaly")
            },
            "graph": {
                "status": signal_status.get("graph", "UNAVAILABLE"),
                "reason": signal_reasons.get("graph"),
                "model_version": model_versions.get("graph"),
                "risk_score": graph_result.get("graph_risk_score"),
                "risk_level": graph_result.get("risk_level"),
                "risk_reasons": graph_result.get("risk_reasons") or []
            },
            "amount_deviation": behavioral,
            "velocity": velocity
        },
        "hybrid_decision": {
            "risk_level": decision.get(
                "final_risk_level",
                transaction.risk_level
            ),
            "decision_status": decision.get("decision_status"),
            "assessment_path": decision.get("assessment_path"),
            "assessment_complete": decision.get("assessment_complete"),
            "human_review_status": decision.get("human_review_status"),
            "missing_signals": missing_signals,
            "reasons": risk_reasons
        },
        "money_movement": {
            "status": transaction.status,
            "completed": money_moved,
            "posting_ledger_entries": sum(
                entry.entry_type == "POSTING"
                for entry in ledger_entries
            ),
            "summary": movement
        },
        "administrative_action": {
            "decided_at": (
                transaction.decided_at.isoformat()
                if transaction.decided_at else None
            ),
            "actor": (
                {
                    "username": decision_actor.username,
                    "role": decision_actor.role
                }
                if decision_actor else None
            )
        }
    }

    probability = ml_result.get("fraud_probability")
    xgboost_text = (
        f"XGBoost estimated a fraud probability of {probability:.10g} "
        f"({probability * 100:.8g}%)."
        if isinstance(probability, (int, float))
        else (
            "XGBoost output is unavailable"
            + (
                f" ({signal_status.get('ml')})."
                if signal_status.get("ml") else "."
            )
        )
    )
    anomaly_score = dl_result.get("anomaly_score")
    lstm_text = (
        f"LSTM reconstruction error was {anomaly_score:.8g} against a "
        f"threshold of {dl_result['threshold']:.8g}; "
        f"anomaly={str(dl_result['is_anomaly']).lower()}."
        if isinstance(anomaly_score, (int, float))
        and isinstance(dl_result.get("threshold"), (int, float))
        and isinstance(dl_result.get("is_anomaly"), bool)
        else (
            "LSTM output is unavailable"
            + (
                f" ({signal_status.get('dl')})."
                if signal_status.get("dl") else "."
            )
        )
    )
    graph_score = graph_result.get("graph_risk_score")
    graph_text = (
        f"Graph analysis returned {graph_score}/100 "
        f"({graph_result.get('risk_level', 'UNKNOWN')})."
        if isinstance(graph_score, (int, float))
        else (
            "Graph score is unavailable"
            + (
                f" ({signal_status.get('graph')})."
                if signal_status.get("graph") else "."
            )
        )
    )
    simple = {
        "transaction": (
            f"{transaction.transaction_type.title()} of "
            f"{_money(transaction.amount)} from "
            f"{transaction.sender_display_name} to "
            f"{transaction.receiver_display_name}; reference "
            f"{transaction.reference}."
        ),
        "information_collected": (
            "The system assessed the recorded amount, account balances, "
            "available sender history, and eligible completed account "
            "relationships."
        ),
        "xgboost": xgboost_text,
        "lstm": lstm_text,
        "graph": graph_text,
        "behaviour": (
            "Amount-deviation result: "
            + (
                "; ".join(behavioral.get("risk_reasons") or [])
                if behavioral else "not recorded."
            )
        ),
        "unavailable_signals": (
            "Unavailable: " + ", ".join(missing_signals) + "."
            if missing_signals
            else "No missing model signals were recorded."
        ),
        "final_decision": (
            f"The hybrid engine recorded "
            f"{technical['hybrid_decision']['risk_level']} risk "
            f"({decision.get('decision_status', 'status unavailable')}). "
            + (
                "Reasons: " + " ".join(risk_reasons)
                if risk_reasons else "No decision reasons were stored."
            )
        ),
        "money_action": movement,
        "next_step": (
            "An authorized investigator should review this transfer."
            if transaction.status == "UNDER_REVIEW"
            else "Review the high-risk investigation before any release."
            if transaction.status == "BLOCKED"
            else "The recorded transfer is complete; retain the audit trail."
            if transaction.status == "COMPLETED"
            else "The transfer was rejected; check the audit trail if follow-up is needed."
        )
    }
    return {"simple": simple, "technical": technical}
