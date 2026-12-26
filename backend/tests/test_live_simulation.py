import asyncio
from decimal import Decimal
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.account import Account
from app.models.ledger_entry import LedgerEntry
from app.models.transaction import Transaction
from app.models.simulation_run import SimulationRun
from app.models.user import User
from app.database.base import Base
from app.services.live_simulation import _simulated_transfer
from app.services.transaction_service import create_transfer


class LiveSimulationPatternTests(unittest.TestCase):
    def setUp(self):
        self.participants = [
            {
                "user_id": f"user-{index}",
                "account_id": index,
                "account_number": f"EV{index:016d}"
            }
            for index in range(5)
        ]
        self.account = SimpleNamespace(
            balance=Decimal("10000.00"),
            available_balance=Decimal("10000.00"),
            daily_transfer_limit=Decimal("10000.00")
        )
        self.db = Mock()
        self.db.get.side_effect = lambda model, key: (
            self.account if model is Account else SimpleNamespace(id=key)
        )
        self.transfer = Mock(return_value=SimpleNamespace(id="transaction-1"))

    def run_pattern(self, scenario, transaction_index=0):
        with patch(
            "app.services.live_simulation.SessionLocal",
            return_value=self.db
        ), patch(
            "app.services.live_simulation.create_transfer",
            self.transfer
        ), patch(
            "app.services.live_simulation._random.randrange",
            return_value=1
        ):
            result = _simulated_transfer(
                self.participants,
                "run-1",
                transaction_index,
                scenario,
                [(1, 2), (2, 3)]
            )
        self.assertEqual(result, "transaction-1")
        self.db.close.assert_called()
        return self.transfer.call_args.kwargs

    def test_scenario_labels_and_transfer_source_are_persisted(self):
        cases = (
            ("NORMAL", 0, "NORMAL"),
            ("FAN_IN", 0, "FAN_IN"),
            ("FAN_OUT", 0, "FAN_OUT"),
            ("LAYERING", 0, "LAYERING"),
            ("CIRCULAR", 0, "CIRCULAR"),
            ("RAPID_SUCCESSION", 0, "RAPID_SUCCESSION"),
            ("AMOUNT_DEVIATION", 0, "AMOUNT_DEVIATION"),
            ("MIXED", 6, "AMOUNT_DEVIATION")
        )
        for scenario, index, expected_label in cases:
            with self.subTest(scenario=scenario, index=index):
                kwargs = self.run_pattern(scenario, index)
                self.assertEqual(kwargs["source"], "SIMULATED_DEMO")
                self.assertEqual(kwargs["synthetic_scenario"], expected_label)
                self.assertGreater(kwargs["amount"], Decimal("0"))

    def test_fan_in_and_fan_out_use_the_expected_hub(self):
        fan_in = self.run_pattern("FAN_IN")
        self.assertEqual(
            fan_in["receiver_account_number"],
            self.participants[0]["account_number"]
        )

        fan_out = self.run_pattern("FAN_OUT")
        self.assertEqual(
            fan_out["sender"].id,
            self.participants[0]["user_id"]
        )

    def test_layering_circular_and_rapid_patterns_use_distinct_paths(self):
        first_layer = self.run_pattern("LAYERING", 0)
        second_layer = self.run_pattern("LAYERING", 1)
        self.assertEqual(first_layer["sender"].id, "user-0")
        self.assertEqual(
            first_layer["receiver_account_number"],
            self.participants[1]["account_number"]
        )
        self.assertEqual(second_layer["sender"].id, "user-1")
        self.assertEqual(
            second_layer["receiver_account_number"],
            self.participants[2]["account_number"]
        )

        circular = self.run_pattern("CIRCULAR", 4)
        self.assertEqual(circular["sender"].id, "user-4")
        self.assertEqual(
            circular["receiver_account_number"],
            self.participants[0]["account_number"]
        )

        rapid = self.run_pattern("RAPID_SUCCESSION", 4)
        self.assertEqual(rapid["sender"].id, "user-1")
        self.assertEqual(
            rapid["receiver_account_number"],
            self.participants[2]["account_number"]
        )

    def test_amount_deviation_does_not_create_zero_value_transfers(self):
        from app.core.errors import ApplicationError

        self.account.available_balance = Decimal("0.00")
        with patch(
            "app.services.live_simulation.SessionLocal",
            return_value=self.db
        ), patch(
            "app.services.live_simulation.create_transfer",
            self.transfer
        ):
            with self.assertRaises(ApplicationError) as raised:
                _simulated_transfer(
                    self.participants,
                    "run-1",
                    0,
                    "AMOUNT_DEVIATION",
                    [(1, 2)]
                )
        self.assertEqual(raised.exception.code, "INSUFFICIENT_BALANCE")
        self.transfer.assert_not_called()
        self.db.close.assert_called()

    def test_live_simulation_requires_participants_and_controls_lifecycle(self):
        from app.services.live_simulation import LiveSimulationManager
        from app.core.errors import ApplicationError

        manager = LiveSimulationManager()
        with self.assertRaises(ApplicationError):
            manager.start([], 1, "NORMAL", 0, 0)

        async def exercise_controls():
            with tempfile.TemporaryDirectory(prefix="eagle-run-state-") as folder:
                engine = create_engine(
                    f"sqlite:///{(Path(folder) / 'runs.sqlite').as_posix()}",
                    connect_args={"check_same_thread": False}
                )
                Base.metadata.create_all(bind=engine)
                session_factory = sessionmaker(bind=engine)
                with patch(
                    "app.services.live_simulation.SessionLocal",
                    side_effect=session_factory
                ):
                    state = manager.start(
                        self.participants,
                        100,
                        "NORMAL",
                        0,
                        0
                    )
                    self.assertEqual(state["status"], "RUNNING")
                    self.assertEqual(manager.pause()["status"], "PAUSED")
                    self.assertEqual(manager.resume()["status"], "RUNNING")
                    self.assertEqual(manager.stop()["status"], "STOPPING")
                    await manager._task
                    self.assertEqual(manager.snapshot()["status"], "STOPPED")
                engine.dispose()

        asyncio.run(exercise_controls())

    def test_interrupted_run_resumes_from_persisted_checkpoint(self):
        from app.services.live_simulation import LiveSimulationManager

        with tempfile.TemporaryDirectory(prefix="eagle-run-resume-") as folder:
            engine = create_engine(
                f"sqlite:///{(Path(folder) / 'runs.sqlite').as_posix()}",
                connect_args={"check_same_thread": False}
            )
            Base.metadata.create_all(bind=engine)
            session_factory = sessionmaker(
                bind=engine,
                expire_on_commit=False
            )
            participants = self.participants[:2]
            with session_factory() as db:
                db.add(SimulationRun(
                    id="persisted-run",
                    scenario="NORMAL",
                    status="RUNNING",
                    transaction_count=2,
                    processed_transactions=1,
                    failed_transactions=0,
                    account_count=2,
                    accounts_created=0,
                    interval_ms=0,
                    participants=participants,
                    active_slot=1
                ))
                db.commit()

            manager = LiveSimulationManager()

            async def resume_run():
                with patch(
                    "app.services.live_simulation.SessionLocal",
                    side_effect=session_factory
                ), patch(
                    "app.services.live_simulation._simulated_transfer",
                    return_value="transaction-resumed"
                ):
                    state = manager.restore()
                    self.assertEqual(state["status"], "INTERRUPTED")
                    self.assertEqual(state["processed_transactions"], 1)
                    self.assertEqual(manager.resume()["status"], "RUNNING")
                    await manager._task
                    self.assertEqual(manager.snapshot()["status"], "COMPLETED")

            asyncio.run(resume_run())
            with session_factory() as db:
                stored = db.get(SimulationRun, "persisted-run")
                self.assertEqual(stored.status, "COMPLETED")
                self.assertEqual(stored.processed_transactions, 2)
                self.assertIsNone(stored.active_slot)
                self.assertEqual(
                    stored.last_transaction_id,
                    "transaction-resumed"
                )
            engine.dispose()

    def test_audited_synthetic_transaction_survives_database_reopen(self):
        with tempfile.TemporaryDirectory(prefix="eagle-synthetic-db-") as folder:
            database_path = Path(folder) / "demo.sqlite"
            engine = create_engine(
                f"sqlite:///{database_path.as_posix()}",
                connect_args={"check_same_thread": False}
            )
            Base.metadata.create_all(bind=engine)
            session_factory = sessionmaker(
                bind=engine,
                expire_on_commit=False
            )
            with session_factory() as db:
                sender = User(
                    username="synthetic-persistence-sender",
                    display_name="Aven Marlowe",
                    email="sender@vicebanks.demo",
                    password_hash="test-hash",
                    role="CUSTOMER"
                )
                receiver = User(
                    username="synthetic-persistence-receiver",
                    display_name="Bryn Solari",
                    email="receiver@vicebanks.demo",
                    password_hash="test-hash",
                    role="CUSTOMER"
                )
                db.add_all((sender, receiver))
                db.flush()
                sender_account = Account(
                    user_id=sender.id,
                    account_number="EV0000000000000001",
                    upi_id="aven.marlowe@vicebanks",
                    balance=Decimal("1000.00"),
                    reserved_balance=Decimal("0.00"),
                    daily_transfer_limit=Decimal("10000.00"),
                    behaviour_profile="SIMULATION_CUSTOMER",
                    status="ACTIVE",
                    balance_is_synthetic=True
                )
                receiver_account = Account(
                    user_id=receiver.id,
                    account_number="EV0000000000000002",
                    upi_id="bryn.solari@vicebanks",
                    balance=Decimal("1000.00"),
                    reserved_balance=Decimal("0.00"),
                    daily_transfer_limit=Decimal("10000.00"),
                    behaviour_profile="SIMULATION_CUSTOMER",
                    status="ACTIVE",
                    balance_is_synthetic=True
                )
                db.add_all((sender_account, receiver_account))
                db.commit()
                transaction = create_transfer(
                    db=db,
                    sender=sender,
                    receiver_account_number=receiver_account.account_number,
                    amount=Decimal("25.00"),
                    idempotency_key="bootstrap-persistence-test",
                    source="DEMO_BOOTSTRAP",
                    synthetic_scenario="NORMAL",
                    bootstrap=True
                )
                transaction_id = transaction.id

            engine.dispose()
            reopened = create_engine(
                f"sqlite:///{database_path.as_posix()}",
                connect_args={"check_same_thread": False}
            )
            ReopenedSession = sessionmaker(bind=reopened)
            with ReopenedSession() as db:
                stored = db.get(Transaction, transaction_id)
                self.assertIsNotNone(stored)
                self.assertEqual(stored.source, "DEMO_BOOTSTRAP")
                self.assertEqual(stored.synthetic_scenario, "NORMAL")
                self.assertIsNone(stored.synthetic_ground_truth)
                self.assertEqual(stored.risk_level, "INCOMPLETE")
                self.assertIn(
                    "no live fraud assessment was run",
                    stored.risk_reasons[0]
                )
                self.assertEqual(
                    db.query(LedgerEntry).filter(
                        LedgerEntry.transaction_id == transaction_id
                    ).count(),
                    2
                )
            reopened.dispose()


if __name__ == "__main__":
    unittest.main()
