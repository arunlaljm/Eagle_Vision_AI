import asyncio
import logging
import random
import secrets
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApplicationError
from app.database.database import SessionLocal
from app.models.account import Account
from app.models.simulation_run import SimulationRun
from app.models.user import User
from app.services.customer_ecosystem_service import ensure_simulated_customers
from app.services.transaction_service import create_transfer


logger = logging.getLogger("eagle_vision.simulation")
_random = random.SystemRandom()


def _simulated_transfer(
    participants: list[dict[str, str | int]],
    run_id: str,
    transaction_index: int,
    scenario: str,
    repeated_pairs: list[tuple[int, int]]
) -> str:
    if len(participants) < 2:
        raise RuntimeError("At least two synthetic customer accounts are required.")

    pattern = scenario
    if scenario == "MIXED":
        pattern = (
            "NORMAL"
            if transaction_index < 6
            else (
                "AMOUNT_DEVIATION",
                "FAN_IN",
                "FAN_OUT",
                "LAYERING",
                "CIRCULAR",
                "RAPID_SUCCESSION"
            )[(transaction_index - 6) % 6]
        )

    if pattern == "FAN_IN":
        receiver_index = 0
        sender_index = _random.randrange(1, len(participants))
    elif pattern == "FAN_OUT":
        sender_index = 0
        receiver_index = _random.randrange(1, len(participants))
    elif pattern == "LAYERING":
        hops = min(3, len(participants) - 1)
        base_count = max(len(participants) - hops, 1)
        base_index = (transaction_index // hops) % base_count
        sender_index = base_index + (transaction_index % hops)
        receiver_index = sender_index + 1
    elif pattern == "CIRCULAR":
        sender_index = transaction_index % len(participants)
        receiver_index = (sender_index + 1) % len(participants)
    elif pattern == "RAPID_SUCCESSION":
        sender_index, receiver_index = repeated_pairs[0]
    elif scenario == "MIXED" and transaction_index % 5 == 0:
        sender_index, receiver_index = repeated_pairs[
            _random.randrange(len(repeated_pairs))
        ]
    else:
        sender_index = _random.randrange(len(participants))
        receiver_index = _random.randrange(len(participants) - 1)
        if receiver_index >= sender_index:
            receiver_index += 1

    sender = participants[sender_index]
    receiver = participants[receiver_index]
    db = SessionLocal()
    try:
        sender_user = db.get(User, str(sender["user_id"]))
        sender_account = db.get(Account, int(sender["account_id"]))
        if sender_user is None or sender_account is None:
            raise RuntimeError("A simulation participant account is unavailable.")

        if pattern == "AMOUNT_DEVIATION":
            amount = min(
                sender_account.available_balance * Decimal("0.45"),
                sender_account.daily_transfer_limit * Decimal("0.35")
            ).quantize(Decimal("0.01"))
            if amount <= 0:
                raise ApplicationError(
                    409,
                    "INSUFFICIENT_BALANCE",
                    "The synthetic sender has no available balance."
                )
        else:
            amount = Decimal(str(_random.choice(
                (75, 120, 200, 350, 500, 800, 1200, 1800)
            ))).quantize(Decimal("0.01"))

        transaction = create_transfer(
            db=db,
            sender=sender_user,
            receiver_account_number=str(receiver["account_number"]),
            amount=amount,
            idempotency_key=f"sim:{run_id}:{scenario}:{transaction_index}",
            source="SIMULATED_DEMO",
            synthetic_scenario=pattern
        )
        return transaction.id
    finally:
        db.close()


class LiveSimulationManager:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._resume_event: asyncio.Event | None = None
        self._stop_requested = False
        self._restored = False
        self._participants: list[dict[str, str | int]] = []
        self._state: dict[str, object] = {
            "status": "IDLE",
            "run_id": None,
            "total_transactions": 0,
            "processed_transactions": 0,
            "failed_transactions": 0,
            "account_count": 0,
            "accounts_created": 0,
            "scenario": None,
            "interval_ms": 0,
            "last_error": None,
            "last_transaction_id": None
        }

    def restore(self, db: Session | None = None) -> dict[str, object]:
        if self._restored:
            return self.snapshot()
        owns_session = db is None
        if owns_session:
            db = SessionLocal()
        try:
            run = db.query(SimulationRun).filter(
                SimulationRun.active_slot == 1
            ).first()
            if run is None:
                run = db.query(SimulationRun).order_by(
                    SimulationRun.updated_at.desc(),
                    SimulationRun.created_at.desc()
                ).first()
            if run is None:
                self._restored = True
                return self.snapshot()

            self._participants = list(run.participants)
            if run.active_slot == 1:
                run.status = "INTERRUPTED"
                run.last_error = (
                    "Process restarted; resume is available from the last "
                    "persisted transaction checkpoint."
                )
                db.commit()
            self._state = {
                "status": run.status,
                "run_id": run.id,
                "total_transactions": run.transaction_count,
                "processed_transactions": run.processed_transactions,
                "failed_transactions": run.failed_transactions,
                "account_count": run.account_count,
                "accounts_created": run.accounts_created,
                "scenario": run.scenario,
                "interval_ms": run.interval_ms,
                "last_error": run.last_error,
                "last_transaction_id": run.last_transaction_id
            }
            self._task = None
            self._resume_event = None
            self._stop_requested = False
            self._restored = True
            return self.snapshot()
        finally:
            if owns_session:
                db.close()

    def _persist_state(self) -> None:
        run_id = self._state.get("run_id")
        if not run_id:
            return
        db = SessionLocal()
        try:
            run = db.get(SimulationRun, str(run_id))
            if run is None:
                raise RuntimeError(
                    f"Persisted simulation run {run_id} was not found."
                )
            run.status = str(self._state["status"])
            run.processed_transactions = int(
                self._state["processed_transactions"]
            )
            run.failed_transactions = int(
                self._state["failed_transactions"]
            )
            run.last_error = (
                str(self._state["last_error"])
                if self._state["last_error"] else None
            )
            run.last_transaction_id = (
                str(self._state["last_transaction_id"])
                if self._state["last_transaction_id"] else None
            )
            run.active_slot = (
                1
                if run.status in {
                    "RUNNING",
                    "PAUSED",
                    "STOPPING",
                    "INTERRUPTED"
                }
                else None
            )
            db.commit()
        finally:
            db.close()

    def start(
        self,
        participants: list[dict[str, str | int]],
        transaction_count: int,
        scenario: str,
        interval_ms: int,
        accounts_created: int,
        created_by_user_id: str | None = None
    ) -> dict[str, object]:
        self.ensure_startable()
        if len(participants) < 2:
            raise ApplicationError(
                409,
                "SIMULATION_ACCOUNTS_UNAVAILABLE",
                "At least two synthetic customer accounts are required."
            )
        run_id = secrets.token_hex(8)
        self._participants = [dict(item) for item in participants]
        self._resume_event = asyncio.Event()
        self._resume_event.set()
        self._stop_requested = False
        db = SessionLocal()
        try:
            db.add(SimulationRun(
                id=run_id,
                created_by_user_id=created_by_user_id,
                scenario=scenario,
                status="RUNNING",
                transaction_count=transaction_count,
                processed_transactions=0,
                failed_transactions=0,
                account_count=len(participants),
                accounts_created=accounts_created,
                interval_ms=interval_ms,
                participants=self._participants,
                active_slot=1
            ))
            db.commit()
        except IntegrityError as error:
            db.rollback()
            raise ApplicationError(
                409,
                "SIMULATION_ALREADY_ACTIVE",
                "A persisted generator run is already active."
            ) from error
        finally:
            db.close()
        self._state = {
            "status": "RUNNING",
            "run_id": run_id,
            "total_transactions": transaction_count,
            "processed_transactions": 0,
            "failed_transactions": 0,
            "account_count": len(participants),
            "accounts_created": accounts_created,
            "scenario": scenario,
            "interval_ms": interval_ms,
            "last_error": None,
            "last_transaction_id": None
        }
        repeated_pairs = [
            (index, (index + 1) % len(participants))
            for index in range(min(3, len(participants)))
        ]
        self._task = asyncio.create_task(self._run(
            participants,
            run_id,
            transaction_count,
            scenario,
            interval_ms,
            repeated_pairs,
            0
        ))
        return self.snapshot()

    def ensure_startable(self) -> None:
        if (
            self._task is not None and not self._task.done()
        ) or self._state["status"] in {
            "RUNNING",
            "PAUSED",
            "STOPPING",
            "INTERRUPTED"
        }:
            raise ApplicationError(
                409,
                "SIMULATION_ALREADY_ACTIVE",
                "A transaction simulation is already active."
            )

    def pause(self) -> dict[str, object]:
        if self._state["status"] != "RUNNING" or self._resume_event is None:
            raise ApplicationError(409, "SIMULATION_NOT_RUNNING", "No active simulation can be paused.")
        self._resume_event.clear()
        self._state["status"] = "PAUSED"
        self._persist_state()
        return self.snapshot()

    def resume(self) -> dict[str, object]:
        if (
            self._state["status"] == "INTERRUPTED"
            and self._task is None
            and self._participants
        ):
            self._resume_event = asyncio.Event()
            self._resume_event.set()
            self._stop_requested = False
            self._state["status"] = "RUNNING"
            self._persist_state()
            transaction_count = int(self._state["total_transactions"])
            scenario = str(self._state["scenario"])
            repeated_pairs = [
                (index, (index + 1) % len(self._participants))
                for index in range(min(3, len(self._participants)))
            ]
            self._task = asyncio.create_task(self._run(
                self._participants,
                str(self._state["run_id"]),
                transaction_count,
                scenario,
                int(self._state["interval_ms"]),
                repeated_pairs,
                int(self._state["processed_transactions"])
            ))
            return self.snapshot()
        if self._state["status"] != "PAUSED" or self._resume_event is None:
            raise ApplicationError(409, "SIMULATION_NOT_PAUSED", "No paused simulation can be resumed.")
        self._state["status"] = "RUNNING"
        self._resume_event.set()
        self._persist_state()
        return self.snapshot()

    def stop(self) -> dict[str, object]:
        if self._state["status"] == "INTERRUPTED":
            self._stop_requested = True
            self._state["status"] = "STOPPED"
            self._persist_state()
            return self.snapshot()
        if self._state["status"] not in {"RUNNING", "PAUSED"}:
            raise ApplicationError(409, "SIMULATION_NOT_ACTIVE", "No active simulation can be stopped.")
        self._stop_requested = True
        self._state["status"] = "STOPPING"
        if self._resume_event is not None:
            self._resume_event.set()
        self._persist_state()
        return self.snapshot()

    def snapshot(self) -> dict[str, object]:
        return dict(self._state)

    async def _run(
        self,
        participants: list[dict[str, str | int]],
        run_id: str,
        transaction_count: int,
        scenario: str,
        interval_ms: int,
        repeated_pairs: list[tuple[int, int]],
        start_index: int
    ) -> None:
        try:
            for index in range(start_index, transaction_count):
                if self._stop_requested:
                    break
                if self._resume_event is None:
                    raise RuntimeError("Simulation resume control was not initialized.")
                await self._resume_event.wait()
                if self._stop_requested:
                    break
                try:
                    transaction_id = await asyncio.to_thread(
                        _simulated_transfer,
                        participants,
                        run_id,
                        index,
                        scenario,
                        repeated_pairs
                    )
                    self._state["last_transaction_id"] = transaction_id
                    self._state["last_error"] = None
                except ApplicationError as error:
                    self._state["failed_transactions"] = (
                        int(self._state["failed_transactions"]) + 1
                    )
                    self._state["last_error"] = error.message
                    logger.warning(
                        "Simulation transfer %s failed: %s",
                        index + 1,
                        error.message
                    )
                except Exception as error:
                    self._state["failed_transactions"] = (
                        int(self._state["failed_transactions"]) + 1
                    )
                    self._state["last_error"] = type(error).__name__
                    logger.exception("Simulation transfer %s failed.", index + 1)
                self._state["processed_transactions"] = (
                    int(self._state["processed_transactions"]) + 1
                )
                self._persist_state()
                if index + 1 < transaction_count and interval_ms:
                    await asyncio.sleep(interval_ms / 1000)
        except asyncio.CancelledError:
            self._state["status"] = "INTERRUPTED"
            self._state["last_error"] = (
                "Generator task was interrupted; resume is available from "
                "the last persisted transaction checkpoint."
            )
            self._persist_state()
            raise
        finally:
            if self._state["status"] != "INTERRUPTED":
                self._state["status"] = (
                    "STOPPED" if self._stop_requested else "COMPLETED"
                )
                self._persist_state()


live_simulation = LiveSimulationManager()
