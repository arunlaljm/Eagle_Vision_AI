import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import logging
import math

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.errors import ApplicationError
from app.models.account import Account
from app.models.audit_log import AuditLog
from app.models.investigation import Investigation
from app.models.notification import Notification
from app.models.prediction import Prediction
from app.models.transaction import Transaction
from app.models.user import User
from app.models.ledger_entry import LedgerEntry
from app.models.live_event import LiveEvent
from app.services.transaction_ai_service import assess_transaction
from app.core.security import verify_password


_DEMO_SOURCES = ("SIMULATION", "SIMULATED_DEMO", "DEMO_BOOTSTRAP")
logger = logging.getLogger("eagle_vision.transactions")


def _source_family(source: str) -> tuple[str, ...]:
    if source in _DEMO_SOURCES:
        return _DEMO_SOURCES
    if source == "PRODUCTION":
        return ("PRODUCTION",)
    return (source,)


def _reference() -> str:
    return "EVTX-" + secrets.token_hex(16).upper()


def _finite_number(value, minimum: float, maximum: float | None = None) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
        and value >= minimum
        and (maximum is None or value <= maximum)
    )


def _valid_model_result(name: str, result) -> bool:
    if result is None:
        return True
    if not isinstance(result, dict):
        return False
    if name == "ml":
        prediction = result.get("prediction")
        return (
            _finite_number(result.get("fraud_probability"), 0, 1)
            and isinstance(prediction, int)
            and not isinstance(prediction, bool)
            and prediction in (0, 1)
        )
    if name == "dl":
        return (
            _finite_number(result.get("anomaly_score"), 0)
            and _finite_number(result.get("threshold"), 0)
            and isinstance(result.get("is_anomaly"), bool)
        )
    score = result.get("graph_risk_score")
    return (
        _finite_number(score, 0, 100)
        and result.get("risk_level") in ("LOW", "MEDIUM", "HIGH")
        and isinstance(result.get("risk_reasons"), list)
        and all(
            isinstance(reason, str) and reason.strip()
            for reason in result["risk_reasons"]
        )
    )


def _assessment_is_valid(assessment) -> bool:
    if not isinstance(assessment, dict):
        return False
    decision = assessment.get("decision_result")
    model_versions = assessment.get("model_versions")
    if not isinstance(decision, dict) or not isinstance(model_versions, dict):
        return False
    risk_level = decision.get("final_risk_level")
    complete = decision.get("assessment_complete")
    decision_status = decision.get("decision_status")
    assessment_path = decision.get("assessment_path")
    human_review_status = decision.get("human_review_status")
    reasons = decision.get("risk_reasons")
    missing_signals = decision.get("missing_signals")
    if (
        risk_level not in ("LOW", "MEDIUM", "HIGH", "INCOMPLETE")
        or type(complete) is not bool
        or decision_status not in (
            "COMPLETE",
            "FALLBACK",
            "INSUFFICIENT_EVIDENCE"
        )
        or assessment_path not in ("ENSEMBLE", "FALLBACK")
        or human_review_status not in ("REQUIRED", "PENDING", "NOT_REQUIRED")
        or not isinstance(reasons, list)
        or not all(isinstance(reason, str) and reason.strip() for reason in reasons)
        or not isinstance(missing_signals, list)
        or not all(
            isinstance(signal, str) and signal.strip()
            for signal in missing_signals
        )
        or not all(
            _valid_model_result(name, assessment.get(f"{name}_result"))
            for name in ("ml", "dl", "graph")
        )
    ):
        return False
    if complete:
        return (
            decision_status == "COMPLETE"
            and assessment_path == "ENSEMBLE"
            and all(assessment.get(f"{name}_result") is not None
                    for name in ("ml", "dl", "graph"))
        )
    if decision_status == "COMPLETE" or assessment_path != "FALLBACK":
        return False
    if decision_status == "INSUFFICIENT_EVIDENCE":
        return risk_level == "INCOMPLETE"
    if risk_level == "LOW":
        return (
            decision_status == "FALLBACK"
            and human_review_status == "NOT_REQUIRED"
            and missing_signals
            and assessment.get("ml_result") is not None
            and assessment.get("graph_result") is not None
        )
    return decision_status == "FALLBACK" and human_review_status != "NOT_REQUIRED"


def _invalid_assessment(transaction_id: str) -> dict:
    return {
        "ml_result": None,
        "dl_result": None,
        "graph_result": None,
        "decision_result": {
            "transaction_id": transaction_id,
            "final_risk_level": "INCOMPLETE",
            "risk_reasons": [
                "Fraud assessment returned an invalid result; human review is required."
            ],
            "human_review_status": "REQUIRED",
            "assessment_complete": False,
            "decision_status": "INSUFFICIENT_EVIDENCE",
            "assessment_path": "FALLBACK",
            "missing_signals": ["valid fraud assessment"]
        },
        "model_versions": {
            "signal_status": {
                "ml": "INVALID",
                "dl": "INVALID",
                "graph": "INVALID"
            }
        }
    }


def _post_transfer_ledger(
    db: Session,
    transaction: Transaction,
    sender_account: Account,
    receiver_account: Account
) -> None:
    existing = db.query(LedgerEntry).filter(
        LedgerEntry.transaction_id == transaction.id,
        LedgerEntry.entry_type == "POSTING"
    ).count()
    if existing:
        return
    debit = LedgerEntry(
        transaction_id=transaction.id,
        account_id=sender_account.id,
        side="DEBIT",
        amount=transaction.amount,
        balance_after=sender_account.balance,
        entry_type="POSTING",
        reference=transaction.reference
    )
    credit = LedgerEntry(
        transaction_id=transaction.id,
        account_id=receiver_account.id,
        side="CREDIT",
        amount=transaction.amount,
        balance_after=receiver_account.balance,
        entry_type="POSTING",
        reference=transaction.reference
    )
    db.add_all((debit, credit))


def _notify_transfer_customers(
    db: Session,
    transaction: Transaction,
    sender_account: Account,
    receiver_account: Account
) -> None:
    sender_name = receiver_account.owner.display_name or receiver_account.owner.username
    receiver_name = sender_account.owner.display_name or sender_account.owner.username
    if transaction.status == "COMPLETED":
        sender_message = (
            f"Your transfer of ₹{transaction.amount} to {sender_name} was successful. "
            f"Reference: {transaction.reference}."
        )
        receiver_message = (
            f"You received ₹{transaction.amount} from {receiver_name}. "
            f"Reference: {transaction.reference}."
        )
        recipients = (
            (sender_account.owner, sender_message),
            (receiver_account.owner, receiver_message)
        )
    elif transaction.status == "UNDER_REVIEW":
        recipients = ((
            sender_account.owner,
            f"Your transfer is temporarily pending verification. The amount is held "
            f"temporarily. Reference: {transaction.reference}. Status updates will "
            "appear in Vice Banks."
        ),)
    else:
        recipients = ((
            sender_account.owner,
            f"Your transfer was not completed. "
            f"Reference: {transaction.reference}. Contact Vice Banks support if you "
            "need help."
        ),)

    for recipient, message in recipients:
        db.add(Notification(
            user_id=recipient.id,
            title=(
                "Transfer successful" if transaction.status == "COMPLETED"
                else "Transfer pending verification" if transaction.status == "UNDER_REVIEW"
                else "Transfer not completed"
            ),
            message=message,
            payload={
                "transaction_id": transaction.id,
                "reference": transaction.reference,
                "status": transaction.status
            }
        ))


def _publish_transfer_event(
    db: Session,
    transaction: Transaction,
    sender_account: Account,
    receiver_account: Account,
    event_type: str
) -> None:
    payload = {
        "transaction_id": transaction.id,
        "reference": transaction.reference,
        "source": transaction.source,
        "status": transaction.status,
        "amount": str(transaction.amount),
        "sender_customer_name": sender_account.owner.display_name or sender_account.owner.username,
        "sender_account_number": sender_account.account_number,
        "receiver_customer_name": receiver_account.owner.display_name or receiver_account.owner.username,
        "receiver_account_number": receiver_account.account_number
    }
    db.add(LiveEvent(
        event_type=event_type,
        entity_type="Transaction",
        entity_id=transaction.id,
        customer_user_id=sender_account.user_id,
        staff_visible=True,
        payload=payload
    ))
    if (
        transaction.status == "COMPLETED"
        and receiver_account.user_id != sender_account.user_id
    ):
        db.add(LiveEvent(
            event_type=event_type,
            entity_type="Transaction",
            entity_id=transaction.id,
            customer_user_id=receiver_account.user_id,
            staff_visible=False,
            payload=payload
        ))


def create_transfer(
    db: Session,
    sender: User,
    receiver_account_number: str,
    amount: Decimal,
    idempotency_key: str,
    transaction_pin: str | None = None,
    source: str = "PRODUCTION",
    synthetic_scenario: str | None = None,
    bootstrap: bool = False,
    historical_created_at: datetime | None = None,
    historical_step: int | None = None
) -> Transaction:
    if not idempotency_key or not idempotency_key.strip():
        raise ApplicationError(
            400,
            "IDEMPOTENCY_KEY_REQUIRED",
            "An idempotency key is required for every transfer."
        )

    if idempotency_key:
        existing = db.query(Transaction).filter(
            Transaction.sender_user_id == sender.id,
            Transaction.idempotency_key == idempotency_key
        ).first()
        if existing:
            if (
                existing.transaction_type != "TRANSFER"
                or existing.source != source
                or existing.sender_account_id is None
                or existing.receiver_account.account_number != receiver_account_number
                or existing.amount != amount
            ):
                raise ApplicationError(
                    409,
                    "IDEMPOTENCY_KEY_REUSED",
                    "The idempotency key was already used for a different transfer."
                )
            return existing

    sender_account = db.query(Account).filter(
        Account.user_id == sender.id
    ).with_for_update().first()
    if sender_account is None:
        raise ApplicationError(404, "ACCOUNT_NOT_FOUND", "Sender account was not found.")
    if (
        sender_account.behaviour_profile == "SIMULATION_CUSTOMER"
        and source not in _DEMO_SOURCES
    ):
        raise ApplicationError(403, "ACCOUNT_UNAVAILABLE", "This account is unavailable.")
    locked_sender = db.query(Account).filter(
        Account.id == sender_account.id,
        Account.status == "ACTIVE"
    ).update(
        {Account.balance: Account.balance},
        synchronize_session=False
    )
    if locked_sender != 1:
        raise ApplicationError(
            409,
            "ACCOUNT_RESTRICTED",
            "Your account is restricted. New transfers are unavailable. Please contact Vice Banks support."
        )
    db.refresh(sender_account)
    if (
        not bootstrap
        and sender.transaction_pin_hash
        and sender_account.behaviour_profile != "SIMULATION_CUSTOMER"
    ):
        if not transaction_pin:
            raise ApplicationError(400, "TRANSACTION_PIN_REQUIRED", "Enter your virtual transaction PIN.")
        if not verify_password(transaction_pin, sender.transaction_pin_hash):
            raise ApplicationError(401, "INVALID_TRANSACTION_PIN", "The virtual transaction PIN is incorrect.")
    if idempotency_key:
        existing = db.query(Transaction).filter(
            Transaction.sender_user_id == sender.id,
            Transaction.idempotency_key == idempotency_key
        ).first()
        if existing:
            if (
                existing.transaction_type != "TRANSFER"
                or existing.source != source
                or existing.sender_account_id is None
                or existing.receiver_account.account_number != receiver_account_number
                or existing.amount != amount
            ):
                raise ApplicationError(
                    409,
                    "IDEMPOTENCY_KEY_REUSED",
                    "The idempotency key was already used for a different transfer."
                )
            return existing
    if sender_account.status != "ACTIVE":
        raise ApplicationError(
            409,
            "ACCOUNT_RESTRICTED",
            "Your account is restricted. New transfers are unavailable. Please contact Vice Banks support."
        )
    if receiver_account_number == sender_account.account_number:
        raise ApplicationError(400, "SELF_TRANSFER", "You cannot transfer to your own account.")

    receiver_account = db.query(Account).filter(
        Account.account_number == receiver_account_number
    ).with_for_update().first()
    if receiver_account is None:
        raise ApplicationError(404, "RECEIVER_NOT_FOUND", "Receiver account was not found.")
    if (
        receiver_account.behaviour_profile == "SIMULATION_CUSTOMER"
        and source not in _DEMO_SOURCES
    ):
        raise ApplicationError(404, "RECEIVER_NOT_FOUND", "Receiver account was not found.")
    locked_receiver = db.query(Account).filter(
        Account.id == receiver_account.id,
        Account.status == "ACTIVE"
    ).update(
        {Account.balance: Account.balance},
        synchronize_session=False
    )
    if locked_receiver != 1:
        raise ApplicationError(409, "RECEIVER_INACTIVE", "The recipient account is unavailable.")
    db.refresh(receiver_account)
    if receiver_account.status != "ACTIVE":
        raise ApplicationError(409, "RECEIVER_INACTIVE", "The recipient account is unavailable.")
    available_balance = sender_account.balance - sender_account.reserved_balance
    if amount > available_balance:
        raise ApplicationError(409, "INSUFFICIENT_BALANCE", "Insufficient available balance.")

    since = datetime.now(timezone.utc) - timedelta(hours=24)
    source_family = _source_family(source)
    transferred_today = db.query(Transaction).filter(
        Transaction.sender_account_id == sender_account.id,
        Transaction.source.in_(source_family),
        Transaction.transaction_type == "TRANSFER",
        Transaction.status == "COMPLETED",
        Transaction.created_at >= since
    ).with_entities(func.coalesce(func.sum(Transaction.amount), 0))
    transferred_total = Decimal(str(transferred_today.scalar() or 0))
    if transferred_total + amount > sender_account.daily_transfer_limit:
        raise ApplicationError(
            409,
            "DAILY_LIMIT_EXCEEDED",
            "Transfer would exceed the account daily transfer limit."
        )

    previous_transactions = db.query(Transaction).filter(
        Transaction.sender_account_id == sender_account.id,
        Transaction.source.in_(source_family),
        Transaction.transaction_type == "TRANSFER"
    ).options(
        joinedload(Transaction.sender_account),
        joinedload(Transaction.receiver_account)
    ).order_by(
        Transaction.created_at.desc(),
        Transaction.id.desc()
    ).limit(50).all()
    graph_history = db.query(Transaction).filter(
        Transaction.source.in_(source_family),
        Transaction.transaction_type == "TRANSFER",
        Transaction.sender_account_id.is_not(None),
        Transaction.status == "COMPLETED"
    ).options(
        joinedload(Transaction.sender_account),
        joinedload(Transaction.receiver_account)
    ).order_by(
        Transaction.created_at.desc(),
        Transaction.id.desc()
    ).limit(1000).all()
    step = (
        historical_step
        if bootstrap and historical_step is not None
        else max((item.step for item in previous_transactions), default=0) + 1
    )
    sender_before = sender_account.balance
    receiver_before = receiver_account.balance
    transaction = Transaction(
        reference=_reference(),
        idempotency_key=idempotency_key,
        sender_user_id=sender.id,
        sender_account_id=sender_account.id,
        receiver_account_id=receiver_account.id,
        amount=amount,
        transaction_type="TRANSFER",
        source=source,
        synthetic_scenario=synthetic_scenario,
        status="PROCESSING",
        risk_level="INCOMPLETE",
        risk_reasons=[],
        step=step,
        sender_balance_before=sender_before,
        receiver_balance_before=receiver_before,
        created_at=historical_created_at or datetime.now(timezone.utc)
    )
    db.add(transaction)
    db.flush()

    if bootstrap:
        assessment = None
        decision = {
            "final_risk_level": "INCOMPLETE",
            "risk_reasons": [
                "Controlled historical bootstrap record; no live fraud assessment was run."
            ],
            "human_review_status": "REQUIRED",
            "assessment_complete": False,
            "decision_status": "HISTORICAL_BOOTSTRAP",
            "assessment_path": "BOOTSTRAP",
            "missing_signals": [
                "live fraud assessment intentionally not run"
            ]
        }
        transaction.risk_level = "INCOMPLETE"
        transaction.risk_reasons = decision["risk_reasons"]
        transaction.status = "COMPLETED"
    else:
        assessment = assess_transaction(
            transaction,
            sender_account,
            receiver_account,
            list(reversed(previous_transactions)),
            list(reversed(graph_history))
        )
    if bootstrap:
        transaction.status = "COMPLETED"
        changed_sender = db.query(Account).filter(
            Account.id == sender_account.id,
            Account.status == "ACTIVE",
            Account.balance >= amount
        ).update(
            {Account.balance: Account.balance - amount},
            synchronize_session=False
        )
        if changed_sender != 1:
            db.rollback()
            raise ApplicationError(
                409,
                "INSUFFICIENT_BALANCE",
                "The sender balance changed before the transfer could complete."
            )
        changed_receiver = db.query(Account).filter(
            Account.id == receiver_account.id,
            Account.status == "ACTIVE"
        ).update(
            {Account.balance: Account.balance + amount},
            synchronize_session=False
        )
        if changed_receiver != 1:
            db.rollback()
            raise ApplicationError(
                409,
                "RECEIVER_INACTIVE",
                "The receiver account changed before the transfer could complete."
            )
        db.refresh(sender_account)
        db.refresh(receiver_account)
        _post_transfer_ledger(
            db,
            transaction,
            sender_account,
            receiver_account
        )
    else:
        if not _assessment_is_valid(assessment):
            logger.error(
                "Fraud assessment returned an invalid result for transaction %s; "
                "requiring review.",
                transaction.id
            )
            assessment = _invalid_assessment(transaction.id)
        decision = assessment["decision_result"]
        transaction.risk_level = decision["final_risk_level"]
        transaction.risk_reasons = decision["risk_reasons"]
        if decision["final_risk_level"] == "HIGH":
            transaction.status = "BLOCKED"
        elif (
            decision["final_risk_level"] == "LOW"
            and decision["human_review_status"] == "NOT_REQUIRED"
            and decision["decision_status"] in ("COMPLETE", "FALLBACK")
        ):
            transaction.status = "COMPLETED"
            changed_sender = db.query(Account).filter(
                Account.id == sender_account.id,
                Account.status == "ACTIVE",
                Account.balance >= amount
            ).update(
                {Account.balance: Account.balance - amount},
                synchronize_session=False
            )
            if changed_sender != 1:
                db.rollback()
                raise ApplicationError(
                    409,
                    "INSUFFICIENT_BALANCE",
                    "The sender balance changed before the transfer could complete."
                )
            changed_receiver = db.query(Account).filter(
                Account.id == receiver_account.id,
                Account.status == "ACTIVE"
            ).update(
                {Account.balance: Account.balance + amount},
                synchronize_session=False
            )
            if changed_receiver != 1:
                db.rollback()
                raise ApplicationError(
                    409,
                    "RECEIVER_INACTIVE",
                    "The receiver account changed before the transfer could complete."
                )
            db.refresh(sender_account)
            db.refresh(receiver_account)
            _post_transfer_ledger(
                db,
                transaction,
                sender_account,
                receiver_account
            )
        else:
            transaction.status = "UNDER_REVIEW"
            changed_reservation = db.query(Account).filter(
                Account.id == sender_account.id,
                Account.status == "ACTIVE",
                Account.reserved_balance + amount <= Account.balance
            ).update(
                {Account.reserved_balance: Account.reserved_balance + amount},
                synchronize_session=False
            )
            if changed_reservation != 1:
                db.rollback()
                raise ApplicationError(
                    409,
                    "INSUFFICIENT_BALANCE",
                    "The sender balance changed before funds could be reserved."
                )

    if not bootstrap:
        db.add(Prediction(
            transaction_id=transaction.id,
            ml_result=assessment["ml_result"],
            dl_result=assessment["dl_result"],
            graph_result=assessment["graph_result"],
            model_versions=assessment["model_versions"],
            decision_result=decision
        ))
    if not bootstrap and transaction.status in {"UNDER_REVIEW", "BLOCKED"}:
        db.add(Investigation(
            transaction_id=transaction.id,
            status="OPEN",
            evidence={
                "decision": decision,
                "model_versions": assessment["model_versions"],
                "priority": (
                    "HIGH"
                    if decision["final_risk_level"] == "HIGH"
                    else "MEDIUM"
                )
            }
        ))
    db.add(AuditLog(
        actor_user_id=sender.id,
        action=(
            "TRANSACTION_COMPLETED_DEMO_BOOTSTRAP"
            if bootstrap
            else f"TRANSACTION_{transaction.status}"
        ),
        entity_type="Transaction",
        entity_id=transaction.id,
        details={
            "reference": transaction.reference,
            "amount": str(amount),
            "sender_account_id": sender_account.id,
            "receiver_account_id": receiver_account.id,
            "risk_level": transaction.risk_level,
            "source": transaction.source,
            "synthetic": source in _DEMO_SOURCES,
            "synthetic_scenario": transaction.synthetic_scenario,
            "live_fraud_assessment": not bootstrap
        }
    ))
    if not bootstrap:
        _notify_transfer_customers(
            db,
            transaction,
            sender_account,
            receiver_account
        )
        event_type = (
            "transaction.completed" if transaction.status == "COMPLETED"
            else "transaction.under_review" if transaction.status == "UNDER_REVIEW"
            else "transaction.high_risk"
        )
        _publish_transfer_event(
            db,
            transaction,
            sender_account,
            receiver_account,
            event_type
        )
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if idempotency_key:
            existing = db.query(Transaction).filter(
                Transaction.sender_user_id == sender.id,
                Transaction.idempotency_key == idempotency_key
            ).first()
            if existing:
                if (
                    existing.transaction_type != "TRANSFER"
                    or existing.source != source
                    or existing.sender_account_id is None
                    or existing.receiver_account.account_number != receiver_account_number
                    or existing.amount != amount
                ):
                    raise ApplicationError(
                        409,
                        "IDEMPOTENCY_KEY_REUSED",
                        "The idempotency key was already used for a different transfer."
                    ) from error
                return existing
        raise ApplicationError(409, "TRANSFER_CONFLICT", "Transfer could not be completed.") from error
    db.refresh(transaction)
    return transaction


def decide_transaction(
    db: Session,
    transaction_id: str,
    investigator: User,
    decision: str,
    reason: str
) -> Transaction:
    if decision not in {"APPROVE", "REJECT"}:
        raise ApplicationError(400, "INVALID_DECISION", "Decision must be APPROVE or REJECT.")
    transaction = db.query(Transaction).filter(
        Transaction.id == transaction_id
    ).with_for_update().first()
    if transaction is None:
        raise ApplicationError(404, "TRANSACTION_NOT_FOUND", "Transaction was not found.")
    if transaction.source not in {"PRODUCTION", "SIMULATED_DEMO"}:
        raise ApplicationError(404, "TRANSACTION_NOT_FOUND", "Transaction was not found.")
    original_status = transaction.status
    if original_status not in {"UNDER_REVIEW", "BLOCKED"}:
        raise ApplicationError(
            409,
            "TRANSACTION_NOT_PENDING",
            "Only transactions under review or blocked transactions can be decided."
        )
    if original_status == "BLOCKED" and transaction.risk_level != "HIGH":
        raise ApplicationError(
            409,
            "TRANSACTION_NOT_PENDING",
            "Only high-risk blocked transfers can be released or rejected."
        )
    investigation = db.query(Investigation).filter(
        Investigation.transaction_id == transaction.id
    ).first()
    if (
        investigator.role == "INVESTIGATOR"
        and investigation is not None
        and investigation.assigned_to_user_id not in (None, investigator.id)
    ):
        raise ApplicationError(
            403,
            "CASE_NOT_ASSIGNED",
            "This transaction is assigned to another investigator."
        )
    claimed = db.query(Transaction).filter(
        Transaction.id == transaction_id,
        Transaction.status == original_status
    ).update(
        {Transaction.status: "DECIDING"},
        synchronize_session=False
    )
    if claimed != 1:
        raise ApplicationError(
            409,
            "TRANSACTION_NOT_PENDING",
            "Only transactions under review can be decided."
        )
    db.refresh(transaction)

    sender_account = db.query(Account).filter(
        Account.id == transaction.sender_account_id
    ).with_for_update().first()
    receiver_account = db.query(Account).filter(
        Account.id == transaction.receiver_account_id
    ).with_for_update().first()
    if sender_account is None or receiver_account is None:
        db.rollback()
        raise ApplicationError(
            409,
            "ACCOUNT_NOT_FOUND",
            "A transfer account is no longer available."
        )
    locked_sender = db.query(Account).filter(
        Account.id == sender_account.id,
        Account.status == "ACTIVE"
    ).update(
        {Account.balance: Account.balance},
        synchronize_session=False
    )
    if locked_sender != 1 and decision == "APPROVE":
        db.rollback()
        raise ApplicationError(
            409,
            "ACCOUNT_INACTIVE",
            "The sender account is inactive."
        )
    db.refresh(sender_account)

    if decision == "APPROVE":
        if sender_account.status != "ACTIVE" or receiver_account.status != "ACTIVE":
            db.rollback()
            raise ApplicationError(
                409,
                "ACCOUNT_INACTIVE",
                "Both accounts must be active to approve the transfer."
            )
        has_reservation = original_status == "UNDER_REVIEW"
        if has_reservation and (
            sender_account.balance < transaction.amount
            or sender_account.reserved_balance < transaction.amount
        ):
            db.rollback()
            raise ApplicationError(
                409,
                "INSUFFICIENT_BALANCE",
                "The sender no longer has sufficient balance."
            )
        if not has_reservation and (
            sender_account.balance - sender_account.reserved_balance
            < transaction.amount
        ):
            db.rollback()
            raise ApplicationError(
                409,
                "INSUFFICIENT_BALANCE",
                "The sender no longer has sufficient available balance."
            )
        since = datetime.now(timezone.utc) - timedelta(hours=24)
        transferred = db.query(Transaction.amount).filter(
            Transaction.sender_account_id == sender_account.id,
            Transaction.source.in_(_source_family(transaction.source)),
            Transaction.transaction_type == "TRANSFER",
            Transaction.status == "COMPLETED",
            Transaction.created_at >= since
        ).all()
        transferred_total = sum(
            (Decimal(str(row.amount)) for row in transferred),
            Decimal("0")
        )
        if transferred_total + transaction.amount > sender_account.daily_transfer_limit:
            db.rollback()
            raise ApplicationError(
                409,
                "DAILY_LIMIT_EXCEEDED",
                "Approving this transfer would exceed the account daily limit."
            )

        transaction.sender_balance_before = sender_account.balance
        transaction.receiver_balance_before = receiver_account.balance
        sender_update = db.query(Account).filter(
            Account.id == sender_account.id,
            Account.status == "ACTIVE",
            Account.balance >= transaction.amount
        )
        sender_values = {
            Account.balance: Account.balance - transaction.amount
        }
        if has_reservation:
            sender_update = sender_update.filter(
                Account.reserved_balance >= transaction.amount
            )
            sender_values[Account.reserved_balance] = (
                Account.reserved_balance - transaction.amount
            )
        else:
            sender_update = sender_update.filter(
                Account.balance - Account.reserved_balance
                >= transaction.amount
            )
        changed_sender = sender_update.update(
            sender_values,
            synchronize_session=False
        )
        if changed_sender != 1:
            db.rollback()
            raise ApplicationError(
                409,
                "INSUFFICIENT_BALANCE",
                "The sender balance changed before approval."
            )
        changed_receiver = db.query(Account).filter(
            Account.id == receiver_account.id,
            Account.status == "ACTIVE"
        ).update(
            {Account.balance: Account.balance + transaction.amount},
            synchronize_session=False
        )
        if changed_receiver != 1:
            db.rollback()
            raise ApplicationError(
                409,
                "RECEIVER_INACTIVE",
                "The receiver account changed before approval."
            )
        db.refresh(sender_account)
        db.refresh(receiver_account)
        _post_transfer_ledger(
            db,
            transaction,
            sender_account,
            receiver_account
        )
        transaction.status = "COMPLETED"
        action = (
            "TRANSACTION_RELEASED_BY_ADMIN"
            if original_status == "BLOCKED" and investigator.role == "ADMIN"
            else "TRANSACTION_RELEASED_BY_INVESTIGATOR"
            if original_status == "BLOCKED"
            else "TRANSACTION_APPROVED_BY_ADMIN"
            if investigator.role == "ADMIN"
            else "TRANSACTION_APPROVED_BY_INVESTIGATOR"
        )
    else:
        if original_status == "UNDER_REVIEW":
            released = db.query(Account).filter(
                Account.id == sender_account.id,
                Account.reserved_balance >= transaction.amount
            ).update(
                {Account.reserved_balance: Account.reserved_balance - transaction.amount},
                synchronize_session=False
            )
            if released != 1:
                db.rollback()
                raise ApplicationError(
                    409,
                    "RESERVATION_NOT_FOUND",
                    "The pending funds reservation could not be released."
                )
        transaction.status = "REJECTED"
        action = (
            "TRANSACTION_REJECTED_BY_ADMIN"
            if investigator.role == "ADMIN"
            else "TRANSACTION_REJECTED_BY_INVESTIGATOR"
        )

    transaction.decided_at = datetime.now(timezone.utc)
    transaction.decided_by_user_id = investigator.id
    if investigation:
        investigation.status = "CLOSED"
        investigation.outcome = decision
        if reason.strip():
            timestamp = datetime.now(timezone.utc).isoformat()
            entry = f"[{timestamp}] {investigator.username}: {reason.strip()}"
            investigation.notes = (
                f"{investigation.notes}\n{entry}".strip()
                if investigation.notes
                else entry
            )
    db.add(AuditLog(
        actor_user_id=investigator.id,
        action=action,
        entity_type="Transaction",
        entity_id=transaction.id,
        details={
            "reference": transaction.reference,
            "previous_status": original_status,
            "status": transaction.status,
            "reason": reason.strip()
        }
    ))
    _notify_transfer_customers(
        db,
        transaction,
        sender_account,
        receiver_account
    )
    _publish_transfer_event(
        db,
        transaction,
        sender_account,
        receiver_account,
        "transaction.approved"
        if transaction.status == "COMPLETED"
        else "transaction.rejected"
    )
    db.commit()
    db.refresh(transaction)
    return transaction
