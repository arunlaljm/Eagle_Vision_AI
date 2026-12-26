import time
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.dependencies import require_roles
from app.core.errors import ApplicationError
from app.database.database import get_db
from app.models.account import Account
from app.models.live_event import LiveEvent
from app.models.prediction import Prediction
from app.models.transaction import Transaction
from app.models.user import User
from app.services.transaction_service import create_transfer


router = APIRouter(
    prefix="/admin/demo",
    tags=["demo-scenarios"],
    dependencies=[Depends(require_roles("ADMIN", "INVESTIGATOR"))]
)

DemoScenario = Literal["NORMAL", "FAN_IN", "LAYERING", "AMOUNT_DEVIATION"]
DemoAmount = Annotated[
    Decimal,
    Field(gt=Decimal("0"), max_digits=18, decimal_places=2)
]

_PLANS: dict[str, tuple[tuple[str, str], ...]] = {
    "NORMAL": (
        ("sim_jijo_r_s", "sim_anish_t"),
        ("sim_anish_t", "sim_lawanya_b")
    ),
    "FAN_IN": (
        ("sim_jijo_r_s", "sim_amika_b_s"),
        ("sim_anish_t", "sim_amika_b_s"),
        ("sim_lawanya_b", "sim_amika_b_s")
    ),
    "LAYERING": (
        ("sim_amika_b_s", "sim_vinisha_v"),
        ("sim_vinisha_v", "sim_jino_s")
    ),
    "AMOUNT_DEVIATION": (
        ("sim_m_d_luffy", "sim_jino_s"),
    )
}
_DEFAULT_AMOUNTS = {
    "NORMAL": (Decimal("500.00"), Decimal("300.00")),
    "FAN_IN": (
        Decimal("700.00"),
        Decimal("900.00"),
        Decimal("800.00")
    ),
    "LAYERING": (Decimal("2100.00"), Decimal("1900.00")),
    "AMOUNT_DEVIATION": (Decimal("100000.00"),)
}
_CHAINED_SCENARIOS = {"NORMAL", "LAYERING"}
_SIMULATION_PROFILE = "SIMULATION_CUSTOMER"


class DemoScenarioRequest(BaseModel):
    scenario: DemoScenario
    run_id: UUID
    amounts: list[DemoAmount] | None = Field(
        default=None,
        min_length=1,
        max_length=3
    )
    delay_ms: int = Field(default=250, ge=0, le=5000)

    @model_validator(mode="after")
    def validate_amount_count(self):
        if self.amounts is not None and len(self.amounts) != len(
            _PLANS[self.scenario]
        ):
            raise ValueError(
                f"{self.scenario} requires {len(_PLANS[self.scenario])} amounts."
            )
        return self


def _demo_participants(db: Session, usernames: set[str]) -> dict[str, User]:
    users = db.query(User).options(
        joinedload(User.account)
    ).filter(User.username.in_(usernames)).all()
    participants = {user.username: user for user in users}
    for username in usernames:
        user = participants.get(username)
        if (
            user is None
            or user.role != "CUSTOMER"
            or user.account is None
            or user.account.behaviour_profile != _SIMULATION_PROFILE
            or user.account.status != "ACTIVE"
        ):
            raise ApplicationError(
                503,
                "DEMO_ACCOUNT_UNAVAILABLE",
                f"Required demo account {username} is unavailable."
            )
    return participants


def _transaction_result(
    db: Session,
    transaction: Transaction
) -> dict[str, object]:
    prediction = db.query(Prediction).filter(
        Prediction.transaction_id == transaction.id
    ).first()
    return {
        "status": transaction.status,
        "transaction_id": transaction.id,
        "reference": transaction.reference,
        "source": transaction.source,
        "synthetic_scenario": transaction.synthetic_scenario,
        "amount": str(transaction.amount),
        "risk_level": transaction.risk_level,
        "risk_reasons": transaction.risk_reasons,
        "sender_name": transaction.sender_display_name,
        "receiver_name": transaction.receiver_display_name,
        "created_at": transaction.created_at.isoformat(),
        "prediction": {
            "ml_result": prediction.ml_result,
            "dl_result": prediction.dl_result,
            "graph_result": prediction.graph_result,
            "decision_result": prediction.decision_result,
            "model_versions": prediction.model_versions
        } if prediction else None
    }


def _publish_progress(
    db: Session,
    run_id: UUID,
    scenario: str,
    step: int,
    total_steps: int,
    result: dict[str, object]
) -> None:
    event = LiveEvent(
        event_type="demo.scenario.progress",
        entity_type="DemoScenario",
        entity_id=str(run_id),
        customer_user_id=None,
        staff_visible=True,
        payload={
            "run_id": str(run_id),
            "scenario": scenario,
            "step": step,
            "total_steps": total_steps,
            "status": result["status"],
            "transaction_id": result.get("transaction_id"),
            "reference": result.get("reference"),
            "message": result.get("message")
        }
    )
    if step == 0:
        event.event_id = str(run_id)
    db.add(event)
    db.commit()


@router.post("/scenarios")
def run_demo_scenario(
    payload: DemoScenarioRequest,
    _staff: User = Depends(require_roles("ADMIN", "INVESTIGATOR")),
    db: Session = Depends(get_db)
):
    plan = _PLANS[payload.scenario]
    amounts = payload.amounts or list(_DEFAULT_AMOUNTS[payload.scenario])
    participants = _demo_participants(
        db,
        {username for pair in plan for username in pair}
    )
    total_steps = len(plan)
    results: list[dict[str, object]] = []
    previous_status = None

    if db.query(LiveEvent.id).filter(
        LiveEvent.event_id == str(payload.run_id)
    ).first():
        raise ApplicationError(
            409,
            "DEMO_RUN_ID_REUSED",
            "This demo run ID has already been used. Start a new run."
        )
    try:
        _publish_progress(
            db,
            payload.run_id,
            payload.scenario,
            0,
            total_steps,
            {"status": "STARTED"}
        )
    except IntegrityError as error:
        db.rollback()
        if db.query(LiveEvent.id).filter(
            LiveEvent.event_id == str(payload.run_id)
        ).first():
            raise ApplicationError(
                409,
                "DEMO_RUN_ID_REUSED",
                "This demo run ID has already been used. Start a new run."
            ) from error
        raise

    for index, (sender_name, receiver_name) in enumerate(plan):
        step = index + 1
        if (
            payload.scenario in _CHAINED_SCENARIOS
            and index > 0
            and previous_status != "COMPLETED"
        ):
            result = {
                "status": "SKIPPED",
                "message": (
                    "The preceding transfer did not complete; no follow-up "
                    "transfer was sent."
                )
            }
        else:
            sender = participants[sender_name]
            receiver = participants[receiver_name]
            try:
                transaction = create_transfer(
                    db=db,
                    sender=sender,
                    receiver_account_number=receiver.account.account_number,
                    amount=amounts[index],
                    idempotency_key=f"demo:{payload.run_id}:{step}",
                    source="SIMULATED_DEMO",
                    synthetic_scenario=payload.scenario
                )
                result = _transaction_result(db, transaction)
                previous_status = transaction.status
            except ApplicationError as error:
                db.rollback()
                result = {
                    "status": "FAILED",
                    "error_code": error.code,
                    "message": error.message
                }
                previous_status = "FAILED"

        result["step"] = step
        result["sender_name"] = result.get("sender_name", sender_name)
        result["receiver_name"] = result.get("receiver_name", receiver_name)
        results.append(result)
        _publish_progress(
            db,
            payload.run_id,
            payload.scenario,
            step,
            total_steps,
            result
        )
        if step < total_steps and payload.delay_ms:
            time.sleep(payload.delay_ms / 1000)

    processed_steps = sum(
        result["status"] not in {"FAILED", "SKIPPED"}
        for result in results
    )
    completed_steps = sum(
        result["status"] == "COMPLETED"
        for result in results
    )
    status = "PARTIAL" if processed_steps < total_steps else "COMPLETED"
    return {
        "run_id": str(payload.run_id),
        "scenario": payload.scenario,
        "status": status,
        "completed_steps": completed_steps,
        "processed_steps": processed_steps,
        "total_steps": total_steps,
        "results": results
    }
