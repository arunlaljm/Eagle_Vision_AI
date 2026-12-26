import os
from concurrent.futures import ThreadPoolExecutor
import tempfile
from decimal import Decimal
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


class BackendApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["JWT_SECRET_KEY"] = "test-secret-key-with-at-least-32-chars"

        from app.core.config import get_settings
        from app.database.base import Base
        from app.database.database import get_db
        from app.main import app, settings

        get_settings.cache_clear()
        settings.auto_create_schema = False

        cls.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool
        )
        Base.metadata.create_all(bind=cls.engine)
        TestingSession = sessionmaker(
            bind=cls.engine,
            autoflush=False,
            expire_on_commit=False
        )
        cls.TestingSession = TestingSession

        def override_get_db():
            db = TestingSession()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        cls.app = app
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.app.dependency_overrides.clear()
        cls.engine.dispose()
        os.environ.pop("JWT_SECRET_KEY", None)
        from app.core.config import get_settings
        get_settings.cache_clear()

    def test_static_html_compression_and_private_api_cache_headers(self):
        page = self.client.get(
            "/vice_banks_animated_3d_landing_page/code.html",
            headers={"Accept-Encoding": "gzip"}
        )
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.headers.get("content-encoding"), "gzip")

        private_api = self.client.get("/api/v1/admin/dashboard")
        self.assertEqual(private_api.status_code, 401)
        self.assertEqual(
            private_api.headers.get("cache-control"),
            "private, no-store"
        )

    def test_exact_eagle_dashboard_url_redirects_to_static_frontend(self):
        response = self.client.get("/eagle", follow_redirects=False)
        self.assertEqual(response.status_code, 307)
        self.assertEqual(response.headers.get("location"), "/eagle/")

        dashboard = self.client.get("/eagle")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn("text/html", dashboard.headers.get("content-type", ""))

    def test_customer_registration_login_and_account_isolation(self):
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)

        for password in (
            "abcdefghijkl",
            "Password1234",
            "123456789@!!",
            "Password!!!!"
        ):
            invalid_password = self.client.post(
                "/api/v1/auth/register",
                json={
                    "username": f"invalid-{len(password)}",
                    "email": f"invalid-{len(password)}@example.com",
                    "password": password
                }
            )
            self.assertEqual(invalid_password.status_code, 422)

        registered = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "customer-one",
                "email": "customer.one@example.com",
                "password": "Secure-test-password-2026"
            }
        )
        self.assertEqual(registered.status_code, 201, registered.text)
        response_data = registered.json()
        self.assertEqual(response_data["user"]["role"], "CUSTOMER")
        self.assertEqual(response_data["account"]["balance"], "0.00")
        self.assertFalse(response_data["account"]["balance_is_synthetic"])

        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "customer-one",
                "password": "Secure-test-password-2026"
            }
        )
        self.assertEqual(login.status_code, 200, login.text)
        headers = {
            "Authorization": f"Bearer {login.json()['access_token']}"
        }

        profile = self.client.get("/api/v1/auth/me", headers=headers)
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.json()["username"], "customer-one")

        account = self.client.get("/api/v1/accounts/me", headers=headers)
        self.assertEqual(account.status_code, 200)
        self.assertEqual(
            account.json()["account_number"],
            response_data["account"]["account_number"]
        )

        forbidden = self.client.get("/api/v1/accounts", headers=headers)
        self.assertEqual(forbidden.status_code, 403)

        invalid_login = self.client.post(
            "/api/v1/auth/login",
            json={"username": "customer-one", "password": "incorrect"}
        )
        self.assertEqual(invalid_login.status_code, 401)

    def test_new_account_cannot_transfer_without_funds(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "zero-balance-sender",
                "email": "zero.balance.sender@example.com",
                "password": "Secure-zero-balance-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "zero-balance-receiver",
                "email": "zero.balance.receiver@example.com",
                "password": "Secure-zero-balance-receiver-2026"
            }
        )
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "zero-balance-sender",
                "password": "Secure-zero-balance-sender-2026"
            }
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        transfer = self.client.post(
            "/api/v1/transactions",
            json={
                "receiver_account_number": receiver.json()["account"]["account_number"],
                "amount": "0.01",
                "idempotency_key": "zero-balance-transfer"
            },
            headers=headers
        )
        self.assertEqual(transfer.status_code, 409)
        self.assertEqual(transfer.json()["error"]["code"], "INSUFFICIENT_BALANCE")
        account = self.client.get("/api/v1/accounts/me", headers=headers)
        self.assertEqual(account.json()["balance"], "0.00")

    def test_customer_can_transfer_up_to_five_lakh_per_day(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "five-lakh-sender",
                "email": "five.lakh.sender@example.com",
                "password": "Secure-five-lakh-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "five-lakh-receiver",
                "email": "five.lakh.receiver@example.com",
                "password": "Secure-five-lakh-receiver-2026"
            }
        )
        self.assertEqual(sender.status_code, 201, sender.text)
        self.assertEqual(receiver.status_code, 201, receiver.text)
        self.assertEqual(
            Decimal(sender.json()["account"]["daily_transfer_limit"]),
            Decimal("500000.00")
        )
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "five-lakh-sender",
                "password": "Secure-five-lakh-sender-2026"
            }
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        self._deposit(headers, "600000.00", "five-lakh-virtual-funding")

        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("LOW")
        ):
            transfer = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "500000.00",
                    "idempotency_key": "five-lakh-transfer"
                },
                headers=headers
            )
        self.assertEqual(transfer.status_code, 201, transfer.text)

        over_limit = self.client.post(
            "/api/v1/transactions",
            json={
                "receiver_account_number": receiver.json()["account"]["account_number"],
                "amount": "0.01",
                "idempotency_key": "five-lakh-over-limit"
            },
            headers=headers
        )
        self.assertEqual(over_limit.status_code, 409, over_limit.text)
        self.assertEqual(over_limit.json()["error"]["code"], "DAILY_LIMIT_EXCEEDED")

    def test_virtual_deposit_is_idempotent_live_and_ledger_balanced(self):
        customer = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "deposit-customer",
                "email": "deposit.customer@example.com",
                "password": "Secure-deposit-customer-2026"
            }
        )
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "deposit-customer",
                "password": "Secure-deposit-customer-2026"
            }
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        staff_headers = self._create_staff("deposit-live-investigator", "INVESTIGATOR")
        dashboard_before = self.client.get(
            "/api/v1/admin/dashboard",
            headers=staff_headers
        ).json()
        invalid_amounts = ("0", "-1.00", "1.001")
        for index, amount in enumerate(invalid_amounts):
            rejected = self.client.post(
                "/api/v1/banking/deposits",
                json={
                    "amount": amount,
                    "idempotency_key": f"invalid-deposit-{index}"
                },
                headers=headers
            )
            self.assertEqual(rejected.status_code, 422)
        malformed = self.client.post(
            "/api/v1/banking/deposits",
            json={"amount": "10.00", "idempotency_key": ""},
            headers=headers
        )
        self.assertEqual(malformed.status_code, 422)

        payload = {"amount": "325.75", "idempotency_key": "deposit-success-001"}
        with patch("app.services.transaction_service.assess_transaction") as assess:
            first = self.client.post(
                "/api/v1/banking/deposits",
                json=payload,
                headers=headers
            )
        assess.assert_not_called()
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(first.json()["status"], "COMPLETED")
        self.assertEqual(first.json()["source"], "SIMULATED_DEMO")
        self.assertEqual(first.json()["balance"], "325.75")
        self.assertEqual(first.json()["available_balance"], "325.75")
        retry = self.client.post(
            "/api/v1/banking/deposits",
            json=payload,
            headers=headers
        )
        self.assertEqual(retry.status_code, 201, retry.text)
        self.assertEqual(retry.json()["reference"], first.json()["reference"])
        changed_retry = self.client.post(
            "/api/v1/banking/deposits",
            json={"amount": "325.76", "idempotency_key": "deposit-success-001"},
            headers=headers
        )
        self.assertEqual(changed_retry.status_code, 409)

        history = self.client.get("/api/v1/banking/deposits", headers=headers)
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.json()), 1)
        self.assertEqual(history.json()[0]["reference"], first.json()["reference"])
        transactions = self.client.get("/api/v1/transactions/me", headers=headers)
        self.assertEqual(len(transactions.json()), 1)
        self.assertEqual(transactions.json()[0]["transaction_type"], "DEPOSIT")
        self.assertEqual(transactions.json()[0]["source"], "SIMULATED_DEMO")
        self.assertIsNone(transactions.json()[0]["sender_account_number"])
        statement = self.client.get("/api/v1/accounts/me/statement", headers=headers)
        self.assertEqual(len(statement.json()["entries"]), 1)
        self.assertEqual(statement.json()["total_credits"], "325.75")
        summary = self.client.get("/api/v1/accounts/me/summary", headers=headers)
        self.assertEqual(summary.json()["deposit_total"], "325.75")
        self.assertEqual(
            summary.json()["recent_transactions"][0]["reference"],
            first.json()["reference"]
        )
        recent_events = self.client.get(
            "/api/v1/events/recent?since_id=0",
            headers=headers
        )
        self.assertEqual(recent_events.status_code, 200, recent_events.text)
        self.assertTrue(any(
            item["event_type"] == "deposit.completed"
            for item in recent_events.json()
        ))
        demo_records = self.client.get(
            "/api/v1/transactions",
            params={"source": "DEMO", "query": "deposit-customer"},
            headers=staff_headers
        )
        self.assertEqual(demo_records.status_code, 200, demo_records.text)
        self.assertEqual(len(demo_records.json()), 1)
        self.assertEqual(demo_records.json()[0]["id"], first.json()["transaction_id"])
        production_records = self.client.get(
            "/api/v1/transactions?query=deposit-customer",
            headers=staff_headers
        )
        self.assertEqual(production_records.status_code, 200)
        self.assertEqual(production_records.json(), [])
        dashboard = self.client.get("/api/v1/admin/dashboard", headers=staff_headers)
        self.assertEqual(
            dashboard.json()["totals"]["transactions"],
            dashboard_before["totals"]["transactions"]
        )
        self.assertEqual(
            dashboard.json()["totals"]["demo_transactions"],
            dashboard_before["totals"]["demo_transactions"] + 1
        )
        staff_events = self.client.get(
            "/api/v1/events/recent?since_id=0",
            headers=staff_headers
        )
        self.assertEqual(staff_events.status_code, 200, staff_events.text)
        self.assertFalse(any(
            item["entity_id"] == first.json()["transaction_id"]
            for item in staff_events.json()
        ))
        query_token_auth = self.client.get(
            "/api/v1/events/recent",
            params={"token": login.json()["access_token"]}
        )
        self.assertEqual(query_token_auth.status_code, 401)

        from app.models.audit_log import AuditLog
        from app.models.ledger_entry import LedgerEntry
        from app.models.live_event import LiveEvent
        from app.models.notification import Notification

        with self.TestingSession() as db:
            entries = db.query(LedgerEntry).filter(
                LedgerEntry.reference == first.json()["reference"],
                LedgerEntry.entry_type == "POSTING"
            ).all()
            self.assertEqual(len(entries), 2)
            self.assertEqual({entry.side for entry in entries}, {"DEBIT", "CREDIT"})
            self.assertEqual({entry.amount for entry in entries}, {Decimal("325.75")})
            self.assertEqual(
                sum(
                    (entry.amount if entry.side == "CREDIT" else -entry.amount for entry in entries),
                    Decimal("0.00")
                ),
                Decimal("0.00")
            )
            self.assertEqual(
                db.query(AuditLog).filter(
                    AuditLog.entity_id == first.json()["transaction_id"]
                ).count(),
                1
            )
            self.assertEqual(
                db.query(Notification).filter(
                    Notification.user_id == customer.json()["user"]["id"]
                ).count(),
                1
            )
            notification = db.query(Notification).filter(
                Notification.user_id == customer.json()["user"]["id"]
            ).one()
            self.assertIn("No external payment was processed.", notification.message)
            event = db.query(LiveEvent).filter(
                LiveEvent.entity_id == first.json()["transaction_id"],
                LiveEvent.event_type == "deposit.completed"
            ).one()
            self.assertEqual(event.payload["source"], "SIMULATED_DEMO")
            from app.models.prediction import Prediction
            self.assertEqual(
                db.query(Prediction).filter(
                    Prediction.transaction_id == first.json()["transaction_id"]
                ).count(),
                0
            )
            account = self.client.get("/api/v1/accounts/me", headers=headers)
            self.assertEqual(account.json()["balance"], "325.75")

    def test_concurrent_duplicate_deposit_records_once(self):
        from app.database.database import get_db

        with tempfile.TemporaryDirectory() as temp_dir:
            from app.database.base import Base
            from sqlalchemy.pool import QueuePool

            engine = create_engine(
                f"sqlite:///{(Path(temp_dir) / 'concurrent.db').as_posix()}",
                connect_args={"check_same_thread": False, "timeout": 30},
                poolclass=QueuePool
            )
            Base.metadata.create_all(bind=engine)
            session_factory = sessionmaker(
                bind=engine,
                autoflush=False,
                expire_on_commit=False
            )

            def override_get_db():
                db = session_factory()
                try:
                    yield db
                finally:
                    db.close()

            original_override = self.app.dependency_overrides[get_db]
            self.app.dependency_overrides[get_db] = override_get_db
            try:
                self.client.post(
                    "/api/v1/auth/register",
                    json={
                        "username": "concurrent-depositor",
                        "email": "concurrent.depositor@example.com",
                        "password": "Secure-concurrent-depositor-2026"
                    }
                )
                login = self.client.post(
                    "/api/v1/auth/login",
                    json={
                        "username": "concurrent-depositor",
                        "password": "Secure-concurrent-depositor-2026"
                    }
                )
                headers = {
                    "Authorization": f"Bearer {login.json()['access_token']}"
                }
                payload = {
                    "amount": "90.00",
                    "idempotency_key": "parallel-deposit-001"
                }
                with ThreadPoolExecutor(max_workers=2) as pool:
                    responses = list(pool.map(
                        lambda _: self.client.post(
                            "/api/v1/banking/deposits",
                            json=payload,
                            headers=headers
                        ),
                        range(2)
                    ))
                self.assertEqual(
                    [response.status_code for response in responses],
                    [201, 201],
                    [response.text for response in responses]
                )
                self.assertEqual(
                    responses[0].json()["reference"],
                    responses[1].json()["reference"]
                )
                account = self.client.get("/api/v1/accounts/me", headers=headers)
                self.assertEqual(account.json()["balance"], "90.00")
                with ThreadPoolExecutor(max_workers=2) as pool:
                    separate_responses = list(pool.map(
                        lambda index: self.client.post(
                            "/api/v1/banking/deposits",
                            json={
                                "amount": "50.00",
                                "idempotency_key": f"parallel-deposit-{index}"
                            },
                            headers=headers
                        ),
                        range(2)
                    ))
                self.assertEqual(
                    [response.status_code for response in separate_responses],
                    [201, 201],
                    [response.text for response in separate_responses]
                )
                account = self.client.get("/api/v1/accounts/me", headers=headers)
                self.assertEqual(account.json()["balance"], "190.00")
                history = self.client.get(
                    "/api/v1/banking/deposits",
                    headers=headers
                )
                self.assertEqual(len(history.json()), 3)
            finally:
                self.app.dependency_overrides[get_db] = original_override
                engine.dispose()

    def test_concurrent_transfers_cannot_overdraw_sender(self):
        from app.database.database import get_db
        from app.database.base import Base
        from sqlalchemy.pool import QueuePool

        with tempfile.TemporaryDirectory() as temp_dir:
            engine = create_engine(
                f"sqlite:///{(Path(temp_dir) / 'concurrent-transfers.db').as_posix()}",
                connect_args={"check_same_thread": False, "timeout": 30},
                poolclass=QueuePool
            )
            Base.metadata.create_all(bind=engine)
            session_factory = sessionmaker(
                bind=engine,
                autoflush=False,
                expire_on_commit=False
            )

            def override_get_db():
                db = session_factory()
                try:
                    yield db
                finally:
                    db.close()

            original_override = self.app.dependency_overrides[get_db]
            self.app.dependency_overrides[get_db] = override_get_db
            try:
                sender = self.client.post(
                    "/api/v1/auth/register",
                    json={
                        "username": "concurrent-transfer-sender",
                        "email": "concurrent.transfer.sender@example.com",
                        "password": "Secure-concurrent-transfer-sender-2026"
                    }
                )
                receiver_one = self.client.post(
                    "/api/v1/auth/register",
                    json={
                        "username": "concurrent-transfer-receiver-one",
                        "email": "concurrent.transfer.receiver.one@example.com",
                        "password": "Secure-concurrent-transfer-receiver-one-2026"
                    }
                )
                receiver_two = self.client.post(
                    "/api/v1/auth/register",
                    json={
                        "username": "concurrent-transfer-receiver-two",
                        "email": "concurrent.transfer.receiver.two@example.com",
                        "password": "Secure-concurrent-transfer-receiver-two-2026"
                    }
                )
                self.assertEqual(sender.status_code, 201, sender.text)
                self.assertEqual(receiver_one.status_code, 201, receiver_one.text)
                self.assertEqual(receiver_two.status_code, 201, receiver_two.text)
                login = self.client.post(
                    "/api/v1/auth/login",
                    json={
                        "username": "concurrent-transfer-sender",
                        "password": "Secure-concurrent-transfer-sender-2026"
                    }
                )
                headers = {
                    "Authorization": f"Bearer {login.json()['access_token']}"
                }
                self._deposit(headers, "100.00", "concurrent-transfer-funding")
                payloads = (
                    {
                        "receiver_account_number": receiver_one.json()["account"]["account_number"],
                        "amount": "80.00",
                        "idempotency_key": "concurrent-transfer-one"
                    },
                    {
                        "receiver_account_number": receiver_two.json()["account"]["account_number"],
                        "amount": "80.00",
                        "idempotency_key": "concurrent-transfer-two"
                    }
                )
                with patch(
                    "app.services.transaction_service.assess_transaction",
                    return_value=self._assessment("LOW")
                ):
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        responses = list(pool.map(
                            lambda payload: self.client.post(
                                "/api/v1/transactions",
                                json=payload,
                                headers=headers
                            ),
                            payloads
                        ))
                self.assertEqual(
                    sorted(response.status_code for response in responses),
                    [201, 409],
                    [response.text for response in responses]
                )

                sender_account = self.client.get(
                    "/api/v1/accounts/me",
                    headers=headers
                ).json()
                self.assertEqual(sender_account["balance"], "20.00")
                receiver_balances = []
                for customer in (receiver_one, receiver_two):
                    receiver_login = self.client.post(
                        "/api/v1/auth/login",
                        json={
                            "username": customer.json()["user"]["username"],
                            "password": (
                                "Secure-concurrent-transfer-receiver-one-2026"
                                if customer is receiver_one
                                else "Secure-concurrent-transfer-receiver-two-2026"
                            )
                        }
                    )
                    receiver_balances.append(self.client.get(
                        "/api/v1/accounts/me",
                        headers={
                            "Authorization": f"Bearer {receiver_login.json()['access_token']}"
                        }
                    ).json()["balance"])
                self.assertEqual(sorted(receiver_balances), ["0.00", "80.00"])

                with patch(
                    "app.services.transaction_service.assess_transaction",
                    return_value=self._assessment("HIGH")
                ):
                    blocked = self.client.post(
                        "/api/v1/transactions",
                        json={
                            "receiver_account_number": receiver_one.json()["account"]["account_number"],
                            "amount": "5.00",
                            "idempotency_key": "concurrent-high-risk-transfer"
                        },
                        headers=headers
                    )
                self.assertEqual(blocked.status_code, 201, blocked.text)
                self.assertEqual(blocked.json()["status"], "BLOCKED")
                from app.core.security import create_access_token, hash_password
                from app.models.user import User
                with session_factory() as db:
                    admin = User(
                        username="concurrent-transfer-admin",
                        email="concurrent-transfer-admin@example.com",
                        password_hash=hash_password("Secure-admin-password-2026"),
                        role="ADMIN"
                    )
                    db.add(admin)
                    db.commit()
                    db.refresh(admin)
                    admin_token = create_access_token(admin.id, admin.role)
                admin_headers = {"Authorization": f"Bearer {admin_token}"}
                decision_payload = {
                    "decision": "APPROVE",
                    "reason": "Concurrent release regression check.",
                    "confirmed": True
                }
                with ThreadPoolExecutor(max_workers=2) as pool:
                    decisions = list(pool.map(
                        lambda _: self.client.post(
                            f"/api/v1/transactions/{blocked.json()['id']}/decision",
                            json=decision_payload,
                            headers=admin_headers
                        ),
                        range(2)
                    ))
                self.assertEqual(
                    sorted(response.status_code for response in decisions),
                    [200, 409],
                    [response.text for response in decisions]
                )
                with session_factory() as db:
                    from app.models.ledger_entry import LedgerEntry
                    from app.models.transaction import Transaction

                    released = db.query(Transaction).filter(
                        Transaction.id == blocked.json()["id"]
                    ).one()
                    postings = db.query(LedgerEntry).filter(
                        LedgerEntry.transaction_id == blocked.json()["id"],
                        LedgerEntry.entry_type == "POSTING"
                    ).count()
                self.assertEqual(released.status, "COMPLETED")
                self.assertEqual(postings, 2)

                final_sender = self.client.get(
                    "/api/v1/accounts/me",
                    headers=headers
                ).json()
                self.assertEqual(final_sender["balance"], "15.00")
                final_receiver_balances = []
                for customer, password in (
                    (receiver_one, "Secure-concurrent-transfer-receiver-one-2026"),
                    (receiver_two, "Secure-concurrent-transfer-receiver-two-2026")
                ):
                    receiver_login = self.client.post(
                        "/api/v1/auth/login",
                        json={
                            "username": customer.json()["user"]["username"],
                            "password": password
                        }
                    )
                    final_receiver_balances.append(Decimal(self.client.get(
                        "/api/v1/accounts/me",
                        headers={
                            "Authorization": f"Bearer {receiver_login.json()['access_token']}"
                        }
                    ).json()["balance"]))
                self.assertEqual(sum(final_receiver_balances), Decimal("85.00"))
            finally:
                self.app.dependency_overrides[get_db] = original_override
                engine.dispose()

    def test_restricted_accounts_cannot_receive_virtual_funds(self):
        investigator = self._create_staff("deposit-restrictions", "INVESTIGATOR")
        for username, action, status in (
            ("deposit-blocked", "BLOCK", "BLOCKED"),
            ("deposit-frozen", "FREEZE", "FROZEN")
        ):
            customer = self.client.post(
                "/api/v1/auth/register",
                json={
                    "username": username,
                    "email": f"{username}@example.com",
                    "password": f"Secure-{username}-password-2026"
                }
            )
            account_number = customer.json()["account"]["account_number"]
            action_response = self.client.post(
                f"/api/v1/accounts/{account_number}/actions",
                json={
                    "action": action,
                    "reason": "Restrict account for deposit validation.",
                    "confirmed": True
                },
                headers=investigator
            )
            self.assertEqual(action_response.status_code, 200, action_response.text)
            self.assertEqual(action_response.json()["status"], status)
            login = self.client.post(
                "/api/v1/auth/login",
                json={
                    "username": username,
                    "password": f"Secure-{username}-password-2026"
                }
            )
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            result = self.client.post(
                "/api/v1/banking/deposits",
                json={
                    "amount": "20.00",
                    "idempotency_key": f"{username}-deposit"
                },
                headers=headers
            )
            self.assertEqual(result.status_code, 409)
            account = self.client.get("/api/v1/accounts/me", headers=headers)
            self.assertEqual(account.json()["balance"], "0.00")
            deposits = self.client.get("/api/v1/banking/deposits", headers=headers)
            self.assertEqual(deposits.json(), [])

    def test_vice_banks_is_served_by_the_backend(self):
        landing = self.client.get("/")
        self.assertEqual(landing.status_code, 200)
        self.assertIn("VICE_BANKS_API_BASE_URL", landing.text)

        sign_in = self.client.get("/vice_banks_sign_in_sign_up/code.html")
        self.assertEqual(sign_in.status_code, 200)
        self.assertIn("submitAuth", sign_in.text)

    def test_virtual_card_lifecycle_is_persisted_without_returning_card_token(self):
        registration = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "virtual-card-customer",
                "email": "virtual.card.customer@example.com",
                "password": "Secure-virtual-card-customer-2026"
            }
        )
        self.assertEqual(registration.status_code, 201, registration.text)
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "virtual-card-customer",
                "password": "Secure-virtual-card-customer-2026"
            }
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        created = self.client.post(
            "/api/v1/banking/cards",
            json={"daily_limit": "500.00", "online_enabled": True},
            headers=headers
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertNotIn("token", created.json())
        self.assertIn("masked_number", created.json())
        card_id = created.json()["id"]
        frozen = self.client.post(
            f"/api/v1/banking/cards/{card_id}/freeze",
            headers=headers
        )
        self.assertEqual(frozen.status_code, 200, frozen.text)
        self.assertEqual(frozen.json()["status"], "FROZEN")
        unfrozen = self.client.post(
            f"/api/v1/banking/cards/{card_id}/unfreeze",
            headers=headers
        )
        self.assertEqual(unfrozen.status_code, 200, unfrozen.text)
        self.assertEqual(unfrozen.json()["status"], "ACTIVE")
        listed = self.client.get("/api/v1/banking/cards", headers=headers)
        self.assertEqual(len(listed.json()), 1)
        self.assertNotIn("token", listed.json()[0])
        account = self.client.get("/api/v1/accounts/me", headers=headers)
        self.assertEqual(account.json()["status"], "ACTIVE")

    def test_atomic_transfer_idempotency_and_history(self):
        registered_sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "sender-one",
                "email": "sender.one@example.com",
                "password": "Secure-sender-password-2026"
            }
        )
        registered_receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "receiver-one",
                "email": "receiver.one@example.com",
                "password": "Secure-receiver-password-2026"
            }
        )
        self.assertEqual(registered_sender.status_code, 201)
        self.assertEqual(registered_receiver.status_code, 201)

        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "sender-one",
                "password": "Secure-sender-password-2026"
            }
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        sender_account_number = registered_sender.json()["account"]["account_number"]
        receiver_account_number = registered_receiver.json()["account"]["account_number"]
        self._deposit(headers, "1250.00", "atomic-transfer-funding")
        deposit_key_transfer = self.client.post(
            "/api/v1/transactions",
            json={
                "receiver_account_number": sender_account_number,
                "amount": "1250.00",
                "idempotency_key": "atomic-transfer-funding"
            },
            headers=headers
        )
        self.assertEqual(deposit_key_transfer.status_code, 409)
        self.assertEqual(
            deposit_key_transfer.json()["error"]["code"],
            "IDEMPOTENCY_KEY_REUSED"
        )
        recipient = self.client.get(
            f"/api/v1/accounts/recipients/{receiver_account_number}",
            headers=headers
        )
        self.assertEqual(recipient.status_code, 200, recipient.text)
        self.assertEqual(recipient.json()["owner_username"], "receiver-one")
        self.assertNotIn("balance", recipient.json())

        transfer_payload = {
            "receiver_account_number": receiver_account_number,
            "amount": "250.00",
            "idempotency_key": "test-transfer-001"
        }
        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("LOW")
        ):
            first = self.client.post(
                "/api/v1/transactions",
                json=transfer_payload,
                headers=headers
            )
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(first.json()["source"], "PRODUCTION")
        staff_headers = self._create_staff("tx-list-investigator", "INVESTIGATOR")
        filtered_transactions = self.client.get(
            "/api/v1/transactions",
            params={
                "status": "COMPLETED",
                "query": "sender-one",
                "sort_by": "amount",
                "sort_order": "asc",
                "limit": 10,
                "offset": 0
            },
            headers=staff_headers
        )
        self.assertEqual(filtered_transactions.status_code, 200, filtered_transactions.text)
        self.assertEqual(len(filtered_transactions.json()), 1)
        self.assertIn(first.json()["id"], {item["id"] for item in filtered_transactions.json()})
        self.assertEqual(filtered_transactions.headers.get("x-total-count"), "1")
        self.assertEqual(
            first.json()["sender_account_number"],
            sender_account_number
        )
        self.assertEqual(
            first.json()["receiver_account_number"],
            receiver_account_number
        )
        second = self.client.post(
            "/api/v1/transactions",
            json=transfer_payload,
            headers=headers
        )
        self.assertEqual(second.status_code, 201, second.text)
        self.assertEqual(first.json()["id"], second.json()["id"])
        changed_payload = dict(transfer_payload, amount="251.00")
        reused_key = self.client.post(
            "/api/v1/transactions",
            json=changed_payload,
            headers=headers
        )
        self.assertEqual(reused_key.status_code, 409)
        self.assertEqual(
            reused_key.json()["error"]["code"],
            "IDEMPOTENCY_KEY_REUSED"
        )

        sender_account = self.client.get(
            "/api/v1/accounts/me",
            headers=headers
        )
        receiver_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "receiver-one",
                "password": "Secure-receiver-password-2026"
            }
        )
        receiver_headers = {
            "Authorization": f"Bearer {receiver_login.json()['access_token']}"
        }
        receiver_events = self.client.get(
            "/api/v1/events/recent?since_id=0",
            headers=receiver_headers
        )
        self.assertEqual(receiver_events.status_code, 200, receiver_events.text)
        self.assertTrue(any(
            event["entity_id"] == first.json()["id"]
            and event["event_type"] == "transaction.completed"
            for event in receiver_events.json()
        ))
        receiver_account = self.client.get(
            "/api/v1/accounts/me",
            headers=receiver_headers
        )
        self.assertEqual(sender_account.json()["balance"], "1000.00")
        self.assertEqual(receiver_account.json()["balance"], "250.00")
        self.assertNotEqual(sender_account_number, receiver_account_number)

        history = self.client.get(
            "/api/v1/transactions/me",
            headers=headers
        )
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.json()), 2)
        receiver_history = self.client.get(
            "/api/v1/transactions/me",
            headers=receiver_headers
        )
        self.assertEqual(len(receiver_history.json()), 1)

        from app.models.ledger_entry import LedgerEntry
        with self.TestingSession() as db:
            transfer = db.query(LedgerEntry).filter(
                LedgerEntry.reference == first.json()["reference"],
                LedgerEntry.entry_type == "POSTING"
            ).all()
            self.assertEqual(len(transfer), 2)
            self.assertEqual(
                {entry.side for entry in transfer},
                {"DEBIT", "CREDIT"}
            )

        insufficient = self.client.post(
            "/api/v1/transactions",
            json={
                "receiver_account_number": receiver_account_number,
                "amount": "1001.00",
                "idempotency_key": "test-transfer-002"
            },
            headers=headers
        )
        self.assertEqual(insufficient.status_code, 409)
        self.assertEqual(
            insufficient.json()["error"]["code"],
            "INSUFFICIENT_BALANCE"
        )
        missing_idempotency_key = self.client.post(
            "/api/v1/transactions",
            json={
                "receiver_account_number": receiver_account_number,
                "amount": "1.00"
            },
            headers=headers
        )
        self.assertEqual(missing_idempotency_key.status_code, 422)

        from app.models.live_event import LiveEvent
        from app.models.user import User
        from app.models.prediction import Prediction
        from app.services.transaction_service import create_transfer
        db = self.TestingSession()
        try:
            sender_user = db.query(User).filter(
                User.username == "sender-one"
            ).one()
            with patch(
                "app.services.transaction_service.assess_transaction",
                return_value=self._assessment("LOW")
            ):
                simulated = create_transfer(
                    db,
                    sender_user,
                    receiver_account_number,
                    Decimal("1.00"),
                    "sim:test-source-isolation",
                    source="SIMULATION"
                )
            db.add(LiveEvent(
                event_type="transaction.completed",
                entity_type="Transaction",
                entity_id=simulated.id,
                customer_user_id=sender_user.id,
                staff_visible=True,
                payload={"transaction_id": simulated.id}
            ))
            db.commit()
        finally:
            db.close()
        staff_events = self.client.get(
            "/api/v1/events/recent?since_id=0",
            headers=staff_headers
        )
        self.assertEqual(staff_events.status_code, 200, staff_events.text)
        self.assertNotIn(
            simulated.id,
            {event["entity_id"] for event in staff_events.json()}
        )
        self.assertEqual(
            sum(
                event["entity_id"] == first.json()["id"]
                and event["event_type"] == "transaction.completed"
                for event in staff_events.json()
            ),
            1
        )
        simulation_records = self.client.get(
            "/api/v1/transactions",
            params={
                "status": "COMPLETED",
                "query": "sender-one",
                "source": "SIMULATION"
            },
            headers=staff_headers
        )
        self.assertEqual(simulation_records.status_code, 200, simulation_records.text)
        self.assertEqual(len(simulation_records.json()), 1)
        self.assertEqual(simulation_records.json()[0]["id"], simulated.id)
        production_records = self.client.get(
            "/api/v1/transactions",
            params={
                "status": "COMPLETED",
                "query": "sender-one",
                "source": "PRODUCTION"
            },
            headers=staff_headers
        )
        self.assertEqual(len(production_records.json()), 1)
        self.assertIn(first.json()["id"], {item["id"] for item in production_records.json()})

    def test_transfer_limits_and_ai_history_exclude_deposits_and_simulations(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "history-filter-sender",
                "email": "history.filter.sender@example.com",
                "password": "Secure-history-filter-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "history-filter-receiver",
                "email": "history.filter.receiver@example.com",
                "password": "Secure-history-filter-receiver-2026"
            }
        )
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "history-filter-sender",
                "password": "Secure-history-filter-sender-2026"
            }
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        deposit = self._deposit(headers, "100.00", "history-filter-deposit")
        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("LOW")
        ):
            first = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "1.00",
                    "idempotency_key": "history-filter-first-transfer"
                },
                headers=headers
            )
        self.assertEqual(first.status_code, 201, first.text)

        from app.models.account import Account
        from app.models.live_event import LiveEvent
        from app.models.user import User
        from app.services.transaction_service import create_transfer

        db = self.TestingSession()
        try:
            sender_user = db.query(User).filter(
                User.username == "history-filter-sender"
            ).one()
            with patch(
                "app.services.transaction_service.assess_transaction",
                return_value=self._assessment("LOW")
            ):
                simulated = create_transfer(
                    db,
                    sender_user,
                    receiver.json()["account"]["account_number"],
                    Decimal("1.00"),
                    "history-filter-simulation",
                    source="SIMULATION"
                )
            account = db.query(Account).filter(
                Account.user_id == sender_user.id
            ).one()
            account.daily_transfer_limit = Decimal("2.00")
            db.commit()
        finally:
            db.close()

        captured = {}

        def capture_assessment(transaction, sender_account, receiver_account, history, graph_history):
            captured["history"] = list(history)
            captured["graph_history"] = list(graph_history)
            return self._assessment("LOW")

        with patch(
            "app.services.transaction_service.assess_transaction",
            side_effect=capture_assessment
        ):
            second = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "1.00",
                    "idempotency_key": "history-filter-second-transfer"
                },
                headers=headers
            )
        self.assertEqual(second.status_code, 201, second.text)
        self.assertEqual(
            {item.reference for item in captured["history"]},
            {first.json()["reference"]}
        )
        self.assertTrue(all(
            item.transaction_type == "TRANSFER" and item.source == "PRODUCTION"
            for item in captured["history"] + captured["graph_history"]
        ))
        self.assertNotIn(
            deposit["reference"],
            {item.reference for item in captured["history"] + captured["graph_history"]}
        )
        self.assertNotIn(
            simulated.reference,
            {item.reference for item in captured["history"] + captured["graph_history"]}
        )

    def test_transaction_explanation_returns_real_feature_contributions(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "shap-explanation-sender",
                "email": "shap.explanation.sender@example.com",
                "password": "Secure-shap-explanation-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "shap-explanation-receiver",
                "email": "shap.explanation.receiver@example.com",
                "password": "Secure-shap-explanation-receiver-2026"
            }
        )
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "shap-explanation-sender",
                "password": "Secure-shap-explanation-sender-2026"
            }
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        self._deposit(headers, "100.00", "shap-explanation-funding")
        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("LOW")
        ):
            transfer = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "10.00",
                    "idempotency_key": "shap-explanation-transfer"
                },
                headers=headers
            )
        self.assertEqual(transfer.status_code, 201, transfer.text)
        staff_headers = self._create_staff("shap-explanation-investigator", "INVESTIGATOR")

        explanation = self.client.get(
            f"/api/v1/transactions/{transfer.json()['id']}/explanation",
            headers=staff_headers
        )
        self.assertEqual(explanation.status_code, 200, explanation.text)
        result = explanation.json()
        self.assertEqual(result["status"], "READY", result)
        self.assertTrue(result["feature_contributions"])
        self.assertIn("explanation", result)
        self.assertIn("simple", result["explanation"])
        self.assertIn("technical", result["explanation"])
        self.assertEqual(
            result["explanation"]["technical"]["money_movement"]["completed"],
            True
        )
        self.assertEqual(
            result["explanation"]["technical"]["money_movement"]["posting_ledger_entries"],
            2
        )
        self.assertTrue(all(
            isinstance(item["feature"], str)
            and isinstance(item["importance"], (int, float))
            for item in result["feature_contributions"]
        ))

    def test_dashboard_kpi_counts_match_production_transaction_filters(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "kpi-count-sender",
                "email": "kpi.count.sender@example.com",
                "password": "Secure-kpi-count-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "kpi-count-receiver",
                "email": "kpi.count.receiver@example.com",
                "password": "Secure-kpi-count-receiver-2026"
            }
        )
        self.assertEqual(sender.status_code, 201)
        self.assertEqual(receiver.status_code, 201)
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "kpi-count-sender",
                "password": "Secure-kpi-count-sender-2026"
            }
        )
        customer_headers = {
            "Authorization": f"Bearer {login.json()['access_token']}"
        }
        self._deposit(customer_headers, "200.00", "kpi-count-funding")
        recipient = receiver.json()["account"]["account_number"]
        scenarios = (
            ("LOW", "COMPLETED", "kpi-count-low", "10.00"),
            ("MEDIUM", "UNDER_REVIEW", "kpi-count-medium", "20.00"),
            ("HIGH", "BLOCKED", "kpi-count-high", "30.00"),
            ("INCOMPLETE", "UNDER_REVIEW", "kpi-count-incomplete", "40.00")
        )
        for risk, expected_status, key, amount in scenarios:
            with patch(
                "app.services.transaction_service.assess_transaction",
                return_value=self._assessment(
                    risk,
                    complete=(risk != "INCOMPLETE")
                )
            ):
                created = self.client.post(
                    "/api/v1/transactions",
                    json={
                        "receiver_account_number": recipient,
                        "amount": amount,
                        "idempotency_key": key
                    },
                    headers=customer_headers
                )
            self.assertEqual(created.status_code, 201, created.text)
            self.assertEqual(created.json()["status"], expected_status)

        staff_headers = self._create_staff("kpi-count-investigator", "INVESTIGATOR")
        pending = self.client.get(
            "/api/v1/transactions",
            params={
                "source": "PRODUCTION",
                "status": "UNDER_REVIEW",
                "query": "kpi-count-sender",
                "limit": 50
            },
            headers=staff_headers
        )
        self.assertEqual(pending.status_code, 200, pending.text)
        incomplete_pending = next(
            item for item in pending.json()
            if item["amount"] == "40.00"
        )
        rejected = self.client.post(
            f"/api/v1/transactions/{incomplete_pending['id']}/decision",
            json={
                "decision": "REJECT",
                "reason": "The transfer could not be verified.",
                "confirmed": True
            },
            headers=staff_headers
        )
        self.assertEqual(rejected.status_code, 200, rejected.text)
        self.assertEqual(rejected.json()["status"], "REJECTED")

        dashboard = self.client.get("/api/v1/admin/dashboard", headers=staff_headers)
        self.assertEqual(dashboard.status_code, 200, dashboard.text)
        totals = dashboard.json()["totals"]
        statuses = dashboard.json()["transactions_by_status"]

        def filtered_count(status_filter=None):
            params = {"source": "PRODUCTION", "limit": 1}
            if status_filter:
                params["status"] = status_filter
            result = self.client.get(
                "/api/v1/transactions",
                params=params,
                headers=staff_headers
            )
            self.assertEqual(result.status_code, 200, result.text)
            return int(result.headers["x-total-count"])

        self.assertEqual(totals["transactions"], filtered_count())
        for transaction_status, count in statuses.items():
            self.assertEqual(count, filtered_count(transaction_status))
        self.assertEqual(statuses.get("BLOCKED", 0), filtered_count("BLOCKED"))
        self.assertEqual(statuses.get("REJECTED", 0), filtered_count("REJECTED"))
        self.assertGreaterEqual(statuses.get("DECLINED", 0), 0)

        from sqlalchemy import func
        from app.models.transaction import Transaction
        with self.TestingSession() as db:
            transfer_rows = db.query(
                Transaction.status,
                func.sum(Transaction.amount)
            ).filter(
                Transaction.source == "PRODUCTION",
                Transaction.transaction_type == "TRANSFER"
            ).group_by(Transaction.status).all()
            transfer_count = db.query(func.count(Transaction.id)).filter(
                Transaction.source == "PRODUCTION",
                Transaction.transaction_type == "TRANSFER"
            ).scalar()
        actual_transfer_values = {
            status: f"{Decimal(str(value)).quantize(Decimal('0.01')):.2f}"
            for status, value in transfer_rows
        }
        transaction_value = dashboard.json()["transaction_value"]
        self.assertEqual(
            transaction_value["transfers_by_status"],
            actual_transfer_values
        )
        self.assertEqual(
            transaction_value["completed_transfers"],
            actual_transfer_values.get("COMPLETED", "0.00")
        )
        self.assertEqual(
            dashboard.json()["transactions_by_type"]["TRANSFER"],
            transfer_count
        )
        self.assertNotIn("DEPOSIT", dashboard.json()["transactions_by_type"])

        report = self.client.get(
            "/api/v1/admin/reports/summary",
            headers=staff_headers
        )
        self.assertEqual(report.status_code, 200, report.text)
        self.assertEqual(report.json()["blocked"], statuses.get("BLOCKED", 0))
        self.assertEqual(report.json()["rejected"], statuses.get("REJECTED", 0))
        self.assertEqual(
            report.json()["transaction_value"]["completed_transfers"],
            transaction_value["completed_transfers"]
        )

    def test_paysim_transfer_sample_route_is_not_available(self):
        response = self.client.get("/api/v1/transactions/simulation-sample")
        self.assertEqual(response.status_code, 404)

    def test_live_simulation_api_is_admin_only_and_reports_database_statistics(self):
        response = self.client.get("/api/v1/admin/simulation/status")
        self.assertEqual(response.status_code, 401)
        anonymous_preview = self.client.post(
            "/api/v1/admin/simulation/preview",
            json={"transaction_count": 2, "scenario": "NORMAL"}
        )
        self.assertEqual(anonymous_preview.status_code, 401)

        investigator_headers = self._create_staff(
            "simulation-status-investigator",
            "INVESTIGATOR"
        )
        forbidden = self.client.get(
            "/api/v1/admin/simulation/status",
            headers=investigator_headers
        )
        self.assertEqual(forbidden.status_code, 403)
        investigator_preview = self.client.post(
            "/api/v1/admin/simulation/preview",
            json={"transaction_count": 2, "scenario": "NORMAL"},
            headers=investigator_headers
        )
        self.assertEqual(investigator_preview.status_code, 403)

        admin_headers = self._create_staff(
            "simulation-status-admin",
            "ADMIN"
        )
        status_response = self.client.get(
            "/api/v1/admin/simulation/status",
            headers=admin_headers
        )
        self.assertEqual(status_response.status_code, 200, status_response.text)
        self.assertIn("statistics", status_response.json())
        preview = self.client.post(
            "/api/v1/admin/simulation/preview",
            json={
                "transaction_count": 2,
                "scenario": "NORMAL",
                "interval_ms": 250
            },
            headers=admin_headers
        )
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertTrue(preview.json()["dry_run"])
        self.assertEqual(preview.json()["transaction_count"], 2)
        self.assertEqual(
            preview.json()["estimated_interval_duration_seconds"],
            0.25
        )

        invalid_start = self.client.post(
            "/api/v1/admin/simulation/start",
            json={
                "transaction_count": 501,
                "scenario": "MIXED",
                "interval_ms": 250
            },
            headers=admin_headers
        )
        self.assertEqual(invalid_start.status_code, 422)

    def test_synthetic_ground_truth_is_explicit_admin_review_with_provenance(self):
        from app.models.account import Account
        from app.models.audit_log import AuditLog
        from app.models.transaction import Transaction
        from app.models.user import User
        from app.services.transaction_service import create_transfer

        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "label-synthetic-sender",
                "email": "label.synthetic.sender@example.com",
                "password": "Secure-label-synthetic-sender-2026!"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "label-synthetic-receiver",
                "email": "label.synthetic.receiver@example.com",
                "password": "Secure-label-synthetic-receiver-2026!"
            }
        )
        self.assertEqual(sender.status_code, 201, sender.text)
        self.assertEqual(receiver.status_code, 201, receiver.text)

        db = self.TestingSession()
        try:
            sender_user = db.query(User).filter(
                User.username == "label-synthetic-sender"
            ).one()
            receiver_user = db.query(User).filter(
                User.username == "label-synthetic-receiver"
            ).one()
            sender_account = db.query(Account).filter(
                Account.user_id == sender_user.id
            ).one()
            receiver_account = db.query(Account).filter(
                Account.user_id == receiver_user.id
            ).one()
            sender_account.behaviour_profile = "SIMULATION_CUSTOMER"
            sender_account.balance = Decimal("1000.00")
            receiver_account.behaviour_profile = "SIMULATION_CUSTOMER"
            receiver_account.balance = Decimal("1000.00")
            db.commit()
            transaction = create_transfer(
                db=db,
                sender=sender_user,
                receiver_account_number=receiver_account.account_number,
                amount=Decimal("10.00"),
                idempotency_key="label-ground-truth-transaction",
                source="DEMO_BOOTSTRAP",
                synthetic_scenario="NORMAL",
                bootstrap=True
            )
            transaction_id = transaction.id
        finally:
            db.close()

        denied = self.client.post(
            f"/api/v1/admin/simulation/transactions/{transaction_id}/label",
            json={"label": "CONFIRMED_FRAUD", "reason": "Reviewed evidence"}
        )
        self.assertEqual(denied.status_code, 401)
        investigator_headers = self._create_staff(
            "label-synthetic-investigator",
            "INVESTIGATOR"
        )
        forbidden = self.client.post(
            f"/api/v1/admin/simulation/transactions/{transaction_id}/label",
            json={"label": "CONFIRMED_FRAUD", "reason": "Reviewed evidence"},
            headers=investigator_headers
        )
        self.assertEqual(forbidden.status_code, 403)

        admin_headers = self._create_staff("label-synthetic-admin", "ADMIN")
        labeled = self.client.post(
            f"/api/v1/admin/simulation/transactions/{transaction_id}/label",
            json={
                "label": "CONFIRMED_LEGITIMATE",
                "reason": "Administrator verified this controlled benign transfer."
            },
            headers=admin_headers
        )
        self.assertEqual(labeled.status_code, 200, labeled.text)
        self.assertEqual(labeled.json()["label"], "CONFIRMED_LEGITIMATE")
        db = self.TestingSession()
        try:
            stored = db.get(Transaction, transaction_id)
            self.assertFalse(stored.synthetic_ground_truth)
            self.assertEqual(stored.synthetic_label_source, "ADMIN_REVIEW")
            self.assertEqual(
                db.query(AuditLog).filter(
                    AuditLog.action == "SYNTHETIC_GROUND_TRUTH_ASSIGNED",
                    AuditLog.entity_id == transaction_id
                ).count(),
                1
            )
        finally:
            db.close()

    def test_model_lifecycle_api_is_admin_only_and_requires_labeled_data(self):
        anonymous = self.client.get(
            "/api/v1/admin/model-lifecycle/status"
        )
        self.assertEqual(anonymous.status_code, 401)

        investigator_headers = self._create_staff(
            "model-lifecycle-investigator",
            "INVESTIGATOR"
        )
        forbidden = self.client.get(
            "/api/v1/admin/model-lifecycle/status",
            headers=investigator_headers
        )
        self.assertEqual(forbidden.status_code, 403)

        admin_headers = self._create_staff(
            "model-lifecycle-admin",
            "ADMIN"
        )
        status_response = self.client.get(
            "/api/v1/admin/model-lifecycle/status",
            headers=admin_headers
        )
        self.assertEqual(
            status_response.status_code,
            200,
            status_response.text
        )
        self.assertIn("deployed_xgboost_version", status_response.json())

        no_labels = self.client.post(
            "/api/v1/admin/model-lifecycle/datasets/prepare",
            headers=admin_headers
        )
        self.assertEqual(no_labels.status_code, 409, no_labels.text)
        self.assertEqual(
            no_labels.json()["error"]["code"],
            "NO_CONFIRMED_LABELS"
        )

    def test_admin_generator_creates_unique_synthetic_customer_accounts(self):
        admin_headers = self._create_staff(
            "synthetic-cohort-admin",
            "ADMIN"
        )
        with patch(
            "app.services.customer_ecosystem_service._read_credentials",
            return_value={}
        ), patch(
            "app.services.customer_ecosystem_service._write_credentials"
        ):
            response = self.client.post(
                "/api/v1/admin/simulation/customers",
                headers=admin_headers
            )
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertTrue(result["synthetic"])
        self.assertEqual(result["total"], 24)
        accounts = result["customers"]
        self.assertEqual(len({item["display_name"] for item in accounts}), 24)
        self.assertEqual(len({item["account_number"] for item in accounts}), 24)
        self.assertEqual(len({item["upi_id"] for item in accounts}), 24)
        with patch(
            "app.services.customer_ecosystem_service._read_credentials",
            return_value={}
        ), patch(
            "app.services.customer_ecosystem_service._write_credentials"
        ):
            repeated = self.client.post(
                "/api/v1/admin/simulation/customers",
                headers=admin_headers
            )
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()["created"], 0)
        self.assertEqual(
            {item["account_number"] for item in repeated.json()["customers"]},
            {item["account_number"] for item in accounts}
        )

        status_response = self.client.get(
            "/api/v1/admin/simulation/status",
            headers=admin_headers
        )
        self.assertEqual(status_response.status_code, 200, status_response.text)
        self.assertEqual(
            status_response.json()["statistics"]["customers"],
            24
        )
        with patch(
            "app.services.customer_ecosystem_service._read_credentials",
            return_value={}
        ), patch(
            "app.services.customer_ecosystem_service._write_credentials"
        ), patch(
            "app.api.simulation.live_simulation.start",
            return_value={
                "status": "RUNNING",
                "run_id": "test-run",
                "total_transactions": 5,
                "processed_transactions": 0
            }
        ) as start:
            started = self.client.post(
                "/api/v1/admin/simulation/start",
                json={
                    "transaction_count": 5,
                    "scenario": "FAN_IN",
                    "interval_ms": 100
                },
                headers=admin_headers
            )
        self.assertEqual(started.status_code, 200, started.text)
        self.assertEqual(started.json()["status"], "RUNNING")
        self.assertEqual(start.call_args.args[2], "FAN_IN")

    def test_pending_transfer_does_not_move_money_until_investigator_approval(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "review-sender",
                "email": "review.sender@example.com",
                "password": "Secure-review-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "review-receiver",
                "email": "review.receiver@example.com",
                "password": "Secure-review-receiver-2026"
            }
        )
        self.assertEqual(sender.status_code, 201)
        self.assertEqual(receiver.status_code, 201)
        sender_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "review-sender",
                "password": "Secure-review-sender-2026"
            }
        )
        sender_headers = {
            "Authorization": f"Bearer {sender_login.json()['access_token']}"
        }
        self._deposit(sender_headers, "1250.00", "review-transfer-funding")
        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("INCOMPLETE", complete=False)
        ):
            pending = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "250.00",
                    "idempotency_key": "review-transfer-001"
                },
                headers=sender_headers
            )
        self.assertEqual(pending.status_code, 201, pending.text)
        self.assertEqual(pending.json()["status"], "UNDER_REVIEW")

        sender_account = self.client.get(
            "/api/v1/accounts/me",
            headers=sender_headers
        )
        receiver_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "review-receiver",
                "password": "Secure-review-receiver-2026"
            }
        )
        receiver_headers = {
            "Authorization": f"Bearer {receiver_login.json()['access_token']}"
        }
        receiver_account = self.client.get(
            "/api/v1/accounts/me",
            headers=receiver_headers
        )
        self.assertEqual(sender_account.json()["balance"], "1250.00")
        self.assertEqual(receiver_account.json()["balance"], "0.00")
        notifications = self.client.get(
            "/api/v1/notifications/me",
            headers=sender_headers
        )
        self.assertEqual(notifications.status_code, 200)
        self.assertTrue(notifications.json())
        notification_id = notifications.json()[0]["id"]
        read_notification = self.client.post(
            f"/api/v1/notifications/{notification_id}/read",
            headers=sender_headers
        )
        self.assertEqual(read_notification.status_code, 200)
        self.assertTrue(read_notification.json()["is_read"])
        customer_decision = self.client.post(
            f"/api/v1/transactions/{pending.json()['id']}/decision",
            json={
                "decision": "APPROVE",
                "reason": "Customer cannot decide.",
                "confirmed": True
            },
            headers=sender_headers
        )
        self.assertEqual(customer_decision.status_code, 403)

        staff = self._create_staff("investigator-review", "INVESTIGATOR")
        open_cases = self.client.get(
            "/api/v1/investigations?status=OPEN",
            headers=staff
        )
        self.assertEqual(open_cases.status_code, 200, open_cases.text)
        case = next(
            item for item in open_cases.json()
            if item["transaction_id"] == pending.json()["id"]
        )
        assigned = self.client.post(
            f"/api/v1/investigations/{case['id']}/assignment",
            json={},
            headers=staff
        )
        self.assertEqual(assigned.status_code, 200, assigned.text)
        noted = self.client.post(
            f"/api/v1/investigations/{case['id']}/notes",
            json={"note": "Checked account activity."},
            headers=staff
        )
        self.assertIn("Checked account activity.", noted.json()["notes"])
        timeline = self.client.get(
            f"/api/v1/investigations/{case['id']}/timeline",
            headers=staff
        )
        self.assertTrue(any(event["action"] == "INVESTIGATION_NOTE_ADDED" for event in timeline.json()))
        approved = self.client.post(
            f"/api/v1/transactions/{pending.json()['id']}/decision",
            json={
                "decision": "APPROVE",
                "reason": "Evidence reviewed.",
                "confirmed": True
            },
            headers=staff
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["status"], "COMPLETED")
        updated_sender = self.client.get(
            "/api/v1/accounts/me",
            headers=sender_headers
        )
        updated_receiver = self.client.get(
            "/api/v1/accounts/me",
            headers=receiver_headers
        )
        self.assertEqual(updated_sender.json()["balance"], "1000.00")
        self.assertEqual(updated_receiver.json()["balance"], "250.00")

        duplicate_decision = self.client.post(
            f"/api/v1/transactions/{pending.json()['id']}/decision",
            json={
                "decision": "APPROVE",
                "reason": "Duplicate action.",
                "confirmed": True
            },
            headers=staff
        )
        self.assertEqual(duplicate_decision.status_code, 409)

    def test_high_risk_transfer_is_blocked_without_customer_risk_fields(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "blocked-sender",
                "email": "blocked.sender@example.com",
                "password": "Secure-blocked-sender-2026"
            }
        )
        self.assertEqual(sender.status_code, 201)
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "blocked-receiver",
                "email": "blocked.receiver@example.com",
                "password": "Secure-blocked-receiver-2026"
            }
        )
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "blocked-sender",
                "password": "Secure-blocked-sender-2026"
            }
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        self._deposit(headers, "1250.00", "blocked-transfer-funding")
        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("HIGH", complete=False)
        ):
            blocked = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "250.00",
                    "idempotency_key": "blocked-transfer-001"
                },
                headers=headers
            )
        self.assertEqual(blocked.status_code, 201, blocked.text)
        self.assertEqual(blocked.json()["status"], "BLOCKED")
        self.assertNotIn("risk_level", blocked.json())
        self.assertNotIn("risk_reasons", blocked.json())
        sender_account = self.client.get("/api/v1/accounts/me", headers=headers)
        self.assertEqual(sender_account.json()["balance"], "1250.00")
        self.assertEqual(sender_account.json()["reserved_balance"], "0.00")

        receiver_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "blocked-receiver",
                "password": "Secure-blocked-receiver-2026"
            }
        )
        receiver_headers = {
            "Authorization": f"Bearer {receiver_login.json()['access_token']}"
        }
        receiver_account = self.client.get(
            "/api/v1/accounts/me",
            headers=receiver_headers
        )
        self.assertEqual(receiver_account.json()["balance"], "0.00")

        staff_headers = self._create_staff("blocked-review-investigator", "INVESTIGATOR")
        investigation = self.client.get(
            "/api/v1/investigations",
            params={"status": "OPEN"},
            headers=staff_headers
        )
        high_risk_case = next(
            item for item in investigation.json()
            if item["transaction_id"] == blocked.json()["id"]
        )
        self.assertEqual(high_risk_case["evidence"]["priority"], "HIGH")

    def test_medium_risk_transfer_waits_for_review_without_moving_balance(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "medium-risk-sender",
                "email": "medium.risk.sender@example.com",
                "password": "Secure-medium-risk-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "medium-risk-receiver",
                "email": "medium.risk.receiver@example.com",
                "password": "Secure-medium-risk-receiver-2026"
            }
        )
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "medium-risk-sender",
                "password": "Secure-medium-risk-sender-2026"
            }
        )
        sender_headers = {
            "Authorization": f"Bearer {login.json()['access_token']}"
        }
        self._deposit(sender_headers, "100.00", "medium-risk-funding")
        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("MEDIUM")
        ):
            pending = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "25.00",
                    "idempotency_key": "medium-risk-transfer"
                },
                headers=sender_headers
            )
        self.assertEqual(pending.status_code, 201, pending.text)
        self.assertEqual(pending.json()["status"], "UNDER_REVIEW")

        sender_account = self.client.get(
            "/api/v1/accounts/me",
            headers=sender_headers
        ).json()
        receiver_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "medium-risk-receiver",
                "password": "Secure-medium-risk-receiver-2026"
            }
        )
        receiver_account = self.client.get(
            "/api/v1/accounts/me",
            headers={
                "Authorization": f"Bearer {receiver_login.json()['access_token']}"
            }
        ).json()
        self.assertEqual(sender_account["balance"], "100.00")
        self.assertEqual(sender_account["reserved_balance"], "25.00")
        self.assertEqual(receiver_account["balance"], "0.00")

        staff_headers = self._create_staff("medium-risk-investigator", "INVESTIGATOR")
        investigations = self.client.get(
            "/api/v1/investigations",
            params={"status": "OPEN"},
            headers=staff_headers
        ).json()
        item = next(
            item for item in investigations
            if item["transaction_id"] == pending.json()["id"]
        )
        self.assertEqual(item["evidence"]["priority"], "MEDIUM")

    def test_admin_can_release_high_risk_block_once(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "high-release-sender",
                "email": "high.release.sender@example.com",
                "password": "Secure-high-release-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "high-release-receiver",
                "email": "high.release.receiver@example.com",
                "password": "Secure-high-release-receiver-2026"
            }
        )
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "high-release-sender",
                "password": "Secure-high-release-sender-2026"
            }
        )
        sender_headers = {
            "Authorization": f"Bearer {login.json()['access_token']}"
        }
        self._deposit(sender_headers, "100.00", "high-release-funding")
        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("HIGH")
        ):
            blocked = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "25.00",
                    "idempotency_key": "high-release-transfer"
                },
                headers=sender_headers
            )
        self.assertEqual(blocked.status_code, 201, blocked.text)
        self.assertEqual(blocked.json()["status"], "BLOCKED")

        admin_headers = self._create_staff("high-release-admin", "ADMIN")
        blank_reason = self.client.post(
            f"/api/v1/transactions/{blocked.json()['id']}/decision",
            json={
                "decision": "APPROVE",
                "reason": "   ",
                "confirmed": True
            },
            headers=admin_headers
        )
        self.assertEqual(blank_reason.status_code, 422)
        released = self.client.post(
            f"/api/v1/transactions/{blocked.json()['id']}/decision",
            json={
                "decision": "APPROVE",
                "reason": "Identity and beneficiary verified.",
                "confirmed": True
            },
            headers=admin_headers
        )
        self.assertEqual(released.status_code, 200, released.text)
        self.assertEqual(released.json()["status"], "COMPLETED")

        receiver_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "high-release-receiver",
                "password": "Secure-high-release-receiver-2026"
            }
        )
        receiver_headers = {
            "Authorization": f"Bearer {receiver_login.json()['access_token']}"
        }
        self.assertEqual(
            self.client.get("/api/v1/accounts/me", headers=sender_headers).json()["balance"],
            "75.00"
        )
        self.assertEqual(
            self.client.get("/api/v1/accounts/me", headers=receiver_headers).json()["balance"],
            "25.00"
        )
        duplicate = self.client.post(
            f"/api/v1/transactions/{blocked.json()['id']}/decision",
            json={
                "decision": "APPROVE",
                "reason": "Repeated approval attempt.",
                "confirmed": True
            },
            headers=admin_headers
        )
        self.assertEqual(duplicate.status_code, 409)

        from app.models.ledger_entry import LedgerEntry
        with self.TestingSession() as db:
            postings = db.query(LedgerEntry).filter(
                LedgerEntry.transaction_id == blocked.json()["id"],
                LedgerEntry.entry_type == "POSTING"
            ).count()
        self.assertEqual(postings, 2)

        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("HIGH")
        ):
            second_block = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "10.00",
                    "idempotency_key": "high-risk-rejection-transfer"
                },
                headers=sender_headers
            )
        self.assertEqual(second_block.status_code, 201, second_block.text)
        rejected = self.client.post(
            f"/api/v1/transactions/{second_block.json()['id']}/decision",
            json={
                "decision": "REJECT",
                "reason": "The high-risk pattern remains unexplained.",
                "confirmed": True
            },
            headers=admin_headers
        )
        self.assertEqual(rejected.status_code, 200, rejected.text)
        self.assertEqual(rejected.json()["status"], "REJECTED")
        self.assertEqual(
            self.client.get("/api/v1/accounts/me", headers=sender_headers).json()["balance"],
            "75.00"
        )
        self.assertEqual(
            self.client.get("/api/v1/accounts/me", headers=receiver_headers).json()["balance"],
            "25.00"
        )
        with self.TestingSession() as db:
            rejected_postings = db.query(LedgerEntry).filter(
                LedgerEntry.transaction_id == second_block.json()["id"],
                LedgerEntry.entry_type == "POSTING"
            ).count()
        self.assertEqual(rejected_postings, 0)

    def test_investigator_rejection_releases_reservation_and_notifies_customer(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "reject-sender",
                "email": "reject.sender@example.com",
                "password": "Secure-reject-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "reject-receiver",
                "email": "reject.receiver@example.com",
                "password": "Secure-reject-receiver-2026"
            }
        )
        sender_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "reject-sender",
                "password": "Secure-reject-sender-2026"
            }
        )
        sender_headers = {
            "Authorization": f"Bearer {sender_login.json()['access_token']}"
        }
        self._deposit(sender_headers, "1250.00", "reject-transfer-funding")
        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("INCOMPLETE", complete=False)
        ):
            pending = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "300.00",
                    "idempotency_key": "reject-transfer-001"
                },
                headers=sender_headers
            )
        self.assertEqual(pending.status_code, 201, pending.text)
        investigator = self._create_staff("reject-investigator", "INVESTIGATOR")
        rejected = self.client.post(
            f"/api/v1/transactions/{pending.json()['id']}/decision",
            json={
                "decision": "REJECT",
                "reason": "Recipient details could not be verified.",
                "confirmed": True
            },
            headers=investigator
        )
        self.assertEqual(rejected.status_code, 200, rejected.text)
        self.assertEqual(rejected.json()["status"], "REJECTED")
        sender_account = self.client.get("/api/v1/accounts/me", headers=sender_headers)
        self.assertEqual(sender_account.json()["balance"], "1250.00")
        self.assertEqual(sender_account.json()["reserved_balance"], "0.00")
        receiver_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "reject-receiver",
                "password": "Secure-reject-receiver-2026"
            }
        )
        receiver_headers = {
            "Authorization": f"Bearer {receiver_login.json()['access_token']}"
        }
        receiver_account = self.client.get(
            "/api/v1/accounts/me",
            headers=receiver_headers
        )
        self.assertEqual(receiver_account.json()["balance"], "0.00")
        customer_transactions = self.client.get(
            "/api/v1/transactions/me",
            headers=sender_headers
        )
        self.assertNotIn("risk_level", customer_transactions.json()[0])
        notifications = self.client.get(
            "/api/v1/notifications/me",
            headers=sender_headers
        ).json()
        self.assertIn("not completed", notifications[0]["message"].lower())
        self.assertNotIn("risk", notifications[0]["message"].lower())

    def test_account_blocking_is_authoritative_and_unblock_restores_eligibility(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "restriction-sender",
                "email": "restriction.sender@example.com",
                "password": "Secure-restriction-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "restriction-receiver",
                "email": "restriction.receiver@example.com",
                "password": "Secure-restriction-receiver-2026"
            }
        )
        sender_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "restriction-sender",
                "password": "Secure-restriction-sender-2026"
            }
        )
        sender_headers = {
            "Authorization": f"Bearer {sender_login.json()['access_token']}"
        }
        self._deposit(sender_headers, "1250.00", "restriction-transfer-funding")
        account_number = sender.json()["account"]["account_number"]
        investigator = self._create_staff("restriction-investigator", "INVESTIGATOR")
        self.assertEqual(
            self.client.get("/api/v1/accounts", headers=investigator).status_code,
            200
        )
        directory = self.client.get(
            "/api/v1/accounts",
            params={
                "query": "restriction-sender",
                "status": "ACTIVE",
                "account_type": "VIRTUAL",
                "limit": 20,
                "offset": 0
            },
            headers=investigator
        )
        self.assertEqual(directory.status_code, 200, directory.text)
        self.assertTrue(directory.json())
        self.assertEqual(directory.json()[0]["owner_display_name"], "restriction-sender")
        self.assertEqual(directory.json()[0]["account_type"], "VIRTUAL")
        self.assertEqual(directory.headers.get("x-total-count"), "1")
        customer_account = self.client.get(
            "/api/v1/accounts/me",
            headers=sender_headers
        ).json()
        upi_directory = self.client.get(
            "/api/v1/accounts",
            params={
                "query": customer_account["upi_id"],
                "limit": 1,
                "offset": 0
            },
            headers=investigator
        )
        self.assertEqual(upi_directory.status_code, 200, upi_directory.text)
        self.assertEqual(upi_directory.headers.get("x-total-count"), "1")
        self.assertEqual(upi_directory.json()[0]["upi_id"], customer_account["upi_id"])
        account_details = self.client.get(
            f"/api/v1/accounts/{account_number}",
            headers=investigator
        )
        self.assertEqual(account_details.status_code, 200, account_details.text)
        self.assertEqual(account_details.json()["user_id"], sender.json()["user"]["id"])
        self.assertEqual(account_details.json()["upi_id"], customer_account["upi_id"])
        customer_action = self.client.post(
            f"/api/v1/accounts/{account_number}/actions",
            json={"action": "BLOCK", "reason": "Block my account.", "confirmed": True},
            headers=sender_headers
        )
        self.assertEqual(customer_action.status_code, 403)
        blocked = self.client.post(
            f"/api/v1/accounts/{account_number}/actions",
            json={
                "action": "BLOCK",
                "reason": "Customer account requires restriction.",
                "confirmed": True
            },
            headers=investigator
        )
        self.assertEqual(blocked.status_code, 200, blocked.text)
        self.assertEqual(blocked.json()["status"], "BLOCKED")
        direct_transfer = self.client.post(
            "/api/v1/transactions",
            json={
                "receiver_account_number": receiver.json()["account"]["account_number"],
                "amount": "10.00",
                "idempotency_key": "blocked-direct-transfer"
            },
            headers=sender_headers
        )
        self.assertEqual(direct_transfer.status_code, 409)
        self.assertEqual(direct_transfer.json()["error"]["code"], "ACCOUNT_RESTRICTED")
        scheduled = self.client.post(
            "/api/v1/banking/scheduled",
            json={
                "receiver_account_number": receiver.json()["account"]["account_number"],
                "amount": "10.00",
                "frequency": "ONCE",
                "start_date": "2026-12-22"
            },
            headers=sender_headers
        )
        self.assertEqual(scheduled.status_code, 409)
        history = self.client.get(
            f"/api/v1/accounts/{account_number}/actions",
            headers=investigator
        )
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()[0]["details"]["previous_status"], "ACTIVE")
        self.assertEqual(
            history.json()[0]["details"]["reason"],
            "Customer account requires restriction."
        )
        notifications = self.client.get(
            "/api/v1/notifications/me",
            headers=sender_headers
        ).json()
        self.assertIn("restricted", notifications[0]["message"].lower())
        unblocked = self.client.post(
            f"/api/v1/accounts/{account_number}/actions",
            json={
                "action": "UNBLOCK",
                "reason": "Restriction review completed.",
                "confirmed": True
            },
            headers=investigator
        )
        self.assertEqual(unblocked.status_code, 200, unblocked.text)
        self.assertEqual(unblocked.json()["status"], "ACTIVE")
        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("LOW")
        ):
            transfer = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "10.00",
                    "idempotency_key": "unblocked-transfer"
                },
                headers=sender_headers
            )
        self.assertEqual(transfer.status_code, 201, transfer.text)
        self.assertEqual(transfer.json()["status"], "COMPLETED")
        frozen = self.client.post(
            f"/api/v1/accounts/{account_number}/actions",
            json={
                "action": "FREEZE",
                "reason": "Temporary freeze pending verification.",
                "confirmed": True
            },
            headers=investigator
        )
        self.assertEqual(frozen.status_code, 200, frozen.text)
        self.assertEqual(frozen.json()["status"], "FROZEN")
        frozen_transfer = self.client.post(
            "/api/v1/transactions",
            json={
                "receiver_account_number": receiver.json()["account"]["account_number"],
                "amount": "10.00",
                "idempotency_key": "frozen-transfer"
            },
            headers=sender_headers
        )
        self.assertEqual(frozen_transfer.status_code, 409)
        unfrozen = self.client.post(
            f"/api/v1/accounts/{account_number}/actions",
            json={
                "action": "UNFREEZE",
                "reason": "Freeze review completed.",
                "confirmed": True
            },
            headers=investigator
        )
        self.assertEqual(unfrozen.status_code, 200, unfrozen.text)
        self.assertEqual(unfrozen.json()["status"], "ACTIVE")
        receiver_number = receiver.json()["account"]["account_number"]
        receiver_blocked = self.client.post(
            f"/api/v1/accounts/{receiver_number}/actions",
            json={
                "action": "BLOCK",
                "reason": "Validate receiver-side transfer restrictions.",
                "confirmed": True
            },
            headers=investigator
        )
        self.assertEqual(receiver_blocked.status_code, 200)
        inactive_receiver_transfer = self.client.post(
            "/api/v1/transactions",
            json={
                "receiver_account_number": receiver_number,
                "amount": "1.00",
                "idempotency_key": "restricted-receiver-transfer"
            },
            headers=sender_headers
        )
        self.assertEqual(inactive_receiver_transfer.status_code, 409)
        blocked_recipient = self.client.get(
            f"/api/v1/accounts/recipients/{receiver_number}",
            headers=sender_headers
        )
        self.assertEqual(blocked_recipient.status_code, 409)
        self.assertEqual(
            blocked_recipient.json()["detail"],
            "Recipient account is blocked."
        )

    def test_real_ai_pipeline_approves_sufficient_low_risk_cold_start(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "ai-warmup-sender",
                "email": "ai.warmup.sender@example.com",
                "password": "Secure-ai-warmup-sender-2026"
            }
        )
        self.assertEqual(sender.status_code, 201)
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "ai-warmup-receiver",
                "email": "ai.warmup.receiver@example.com",
                "password": "Secure-ai-warmup-receiver-2026"
            }
        )
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "ai-warmup-sender",
                "password": "Secure-ai-warmup-sender-2026"
            }
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        self._deposit(headers, "1250.00", "ai-warmup-funding")

        result = self.client.post(
            "/api/v1/transactions",
            json={
                "receiver_account_number": receiver.json()["account"]["account_number"],
                "amount": "250.00",
                "idempotency_key": "ai-warmup-transfer-001"
            },
            headers=headers
        )
        self.assertEqual(result.status_code, 201, result.text)
        self.assertEqual(result.json()["status"], "COMPLETED")

        db = self.TestingSession()
        try:
            from app.models.prediction import Prediction
            from app.models.investigation import Investigation
            from app.models.ledger_entry import LedgerEntry

            prediction = db.query(Prediction).filter(
                Prediction.transaction_id == result.json()["id"]
            ).one()
            self.assertIsNotNone(prediction.ml_result)
            self.assertIsNone(prediction.dl_result)
            self.assertEqual(
                prediction.model_versions["signal_status"]["dl"],
                "WARMING_UP"
            )
            self.assertEqual(
                prediction.decision_result["final_risk_level"],
                "LOW"
            )
            self.assertEqual(
                prediction.decision_result["decision_status"],
                "FALLBACK"
            )
            self.assertEqual(
                prediction.decision_result["assessment_path"],
                "FALLBACK"
            )
            self.assertIn(
                "DL anomaly score",
                prediction.decision_result["missing_signals"]
            )
            self.assertEqual(
                db.query(Investigation).filter(
                    Investigation.transaction_id == result.json()["id"]
                ).count(),
                0
            )
            self.assertEqual(
                db.query(LedgerEntry).filter(
                    LedgerEntry.transaction_id == result.json()["id"],
                    LedgerEntry.entry_type == "POSTING"
                ).count(),
                2
            )
        finally:
            db.close()

        account = self.client.get("/api/v1/accounts/me", headers=headers)
        self.assertEqual(account.json()["balance"], "1000.00")
        receiver_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "ai-warmup-receiver",
                "password": "Secure-ai-warmup-receiver-2026"
            }
        )
        receiver_account = self.client.get(
            "/api/v1/accounts/me",
            headers={
                "Authorization": f"Bearer {receiver_login.json()['access_token']}"
            }
        )
        self.assertEqual(receiver_account.json()["balance"], "250.00")

        duplicate = self.client.post(
            "/api/v1/transactions",
            json={
                "receiver_account_number": receiver.json()["account"]["account_number"],
                "amount": "250.00",
                "idempotency_key": "ai-warmup-transfer-001"
            },
            headers=headers
        )
        self.assertEqual(duplicate.status_code, 201, duplicate.text)
        self.assertEqual(duplicate.json()["id"], result.json()["id"])

    def test_model_service_failure_retains_transfer_for_review(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "model-failure-sender",
                "email": "model.failure.sender@example.com",
                "password": "Secure-model-failure-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "model-failure-receiver",
                "email": "model.failure.receiver@example.com",
                "password": "Secure-model-failure-receiver-2026"
            }
        )
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "model-failure-sender",
                "password": "Secure-model-failure-sender-2026"
            }
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        self._deposit(headers, "100.00", "model-failure-funding")
        with patch(
            "app.services.transaction_ai_service._ml_dl_integration",
            side_effect=FileNotFoundError("model unavailable")
        ):
            pending = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "10.00",
                    "idempotency_key": "model-failure-transfer"
                },
                headers=headers
            )
        self.assertEqual(pending.status_code, 201, pending.text)
        self.assertEqual(pending.json()["status"], "UNDER_REVIEW")
        self.assertEqual(
            self.client.get("/api/v1/accounts/me", headers=headers).json()["balance"],
            "100.00"
        )
        with self.TestingSession() as db:
            from app.models.prediction import Prediction

            prediction = db.query(Prediction).filter(
                Prediction.transaction_id == pending.json()["id"]
            ).one()
            self.assertEqual(
                prediction.decision_result["decision_status"],
                "INSUFFICIENT_EVIDENCE"
            )
            self.assertEqual(
                prediction.model_versions["signal_status"]["ml"],
                "FAILED"
            )

    def test_cold_start_fallback_records_velocity_from_pending_attempts(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "velocity-sender",
                "email": "velocity.sender@example.com",
                "password": "Secure-velocity-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "velocity-receiver",
                "email": "velocity.receiver@example.com",
                "password": "Secure-velocity-receiver-2026"
            }
        )
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "velocity-sender",
                "password": "Secure-velocity-sender-2026"
            }
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        self._deposit(headers, "100.00", "velocity-funding")
        for key, amount in (
            ("velocity-pending-one", "10.00"),
            ("velocity-pending-two", "15.00")
        ):
            with patch(
                "app.services.transaction_ai_service._ml_dl_integration",
                side_effect=FileNotFoundError("model unavailable")
            ):
                pending = self.client.post(
                    "/api/v1/transactions",
                    json={
                        "receiver_account_number": receiver.json()["account"]["account_number"],
                        "amount": amount,
                        "idempotency_key": key
                    },
                    headers=headers
                )
            self.assertEqual(pending.status_code, 201, pending.text)
            self.assertEqual(pending.json()["status"], "UNDER_REVIEW")

        completed = self.client.post(
            "/api/v1/transactions",
            json={
                "receiver_account_number": receiver.json()["account"]["account_number"],
                "amount": "20.00",
                "idempotency_key": "velocity-third-transfer"
            },
            headers=headers
        )
        self.assertEqual(completed.status_code, 201, completed.text)
        self.assertEqual(completed.json()["status"], "COMPLETED")

        with self.TestingSession() as db:
            from app.models.prediction import Prediction

            prediction = db.query(Prediction).filter(
                Prediction.transaction_id == completed.json()["id"]
            ).one()
            velocity = prediction.decision_result["velocity_result"]
            self.assertEqual(velocity["prior_sender_attempts"], 2)
            self.assertEqual(velocity["prior_sender_amount"], 25.0)
            self.assertEqual(velocity["prior_same_receiver_attempts"], 2)
            self.assertGreaterEqual(
                velocity["seconds_since_previous_sender_attempt"],
                0
            )
            self.assertIn(
                "Observed transaction velocity",
                " ".join(prediction.decision_result["risk_reasons"])
            )
            self.assertEqual(
                prediction.model_versions["signal_status"]["dl"],
                "WARMING_UP"
            )

    def test_invalid_fraud_result_cannot_auto_approve(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "invalid-result-sender",
                "email": "invalid.result.sender@example.com",
                "password": "Secure-invalid-result-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "invalid-result-receiver",
                "email": "invalid.result.receiver@example.com",
                "password": "Secure-invalid-result-receiver-2026"
            }
        )
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "invalid-result-sender",
                "password": "Secure-invalid-result-sender-2026"
            }
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        self._deposit(headers, "100.00", "invalid-result-funding")
        invalid = self._assessment("LOW")
        invalid["decision_result"]["assessment_complete"] = "false"
        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=invalid
        ):
            pending = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "10.00",
                    "idempotency_key": "invalid-result-transfer"
                },
                headers=headers
            )
        self.assertEqual(pending.status_code, 201, pending.text)
        self.assertEqual(pending.json()["status"], "UNDER_REVIEW")
        self.assertEqual(
            self.client.get("/api/v1/accounts/me", headers=headers).json()["balance"],
            "100.00"
        )
        with self.TestingSession() as db:
            from app.models.prediction import Prediction

            prediction = db.query(Prediction).filter(
                Prediction.transaction_id == pending.json()["id"]
            ).one()
            self.assertEqual(
                prediction.decision_result["decision_status"],
                "INSUFFICIENT_EVIDENCE"
            )

    def test_pending_reservations_prevent_overspend_and_rag_health_is_honest(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "reserve-sender",
                "email": "reserve.sender@example.com",
                "password": "Secure-reserve-sender-2026"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "reserve-receiver",
                "email": "reserve.receiver@example.com",
                "password": "Secure-reserve-receiver-2026"
            }
        )
        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "reserve-sender",
                "password": "Secure-reserve-sender-2026"
            }
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        self._deposit(headers, "1250.00", "reservation-transfer-funding")
        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("INCOMPLETE", complete=False)
        ):
            first = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "1000.00",
                    "idempotency_key": "reserve-transfer-001"
                },
                headers=headers
            )
            second = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "251.00",
                    "idempotency_key": "reserve-transfer-002"
                },
                headers=headers
            )
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(second.status_code, 409, second.text)
        self.assertEqual(second.json()["error"]["code"], "INSUFFICIENT_BALANCE")

        staff = self._create_staff("rag-health-investigator", "INVESTIGATOR")
        rag_health = self.client.get(
            "/api/v1/admin/rag/health",
            headers=staff
        )
        self.assertEqual(rag_health.status_code, 200)
        self.assertIn(rag_health.json()["status"], {"READY", "UNAVAILABLE"})

        explanation = self.client.get(
            f"/api/v1/transactions/{first.json()['id']}/explanation",
            headers=staff
        )
        self.assertIn(explanation.status_code, {200, 404})
        if explanation.status_code == 200:
            self.assertIn(explanation.json()["status"], {"READY", "UNAVAILABLE"})

    def test_demo_account_seeder_is_configurable_and_idempotent(self):
        from app.services.demo_account_seeder import seed_demo_accounts

        passwords = {
            f"U00{index}": f"Secure-demo-password-{index}-2026"
            for index in range(1, 8)
        }
        with patch(
            "app.services.demo_account_seeder.generate_synthetic_balance",
            return_value=Decimal("2500.00")
        ):
            db = self.TestingSession()
            try:
                seeded = seed_demo_accounts(db, passwords)
                repeated = seed_demo_accounts(db, passwords)
            finally:
                db.close()
        self.assertEqual(len(seeded), 7)
        self.assertEqual(len(repeated), 7)
        self.assertEqual(len({account.account_number for account in seeded}), 7)
        self.assertTrue(all(account.balance_is_synthetic for account in seeded))
        self.assertEqual(
            [account.behaviour_profile for account in seeded],
            [
                "REGULAR_CUSTOMER",
                "SALARY_ACCOUNT",
                "BUSINESS_ACCOUNT",
                "HIGH_VALUE_CUSTOMER",
                "UNUSUAL_BEHAVIOUR",
                "RAPID_FORWARDING",
                "ANOMALY_TESTING"
            ]
        )

    def test_staff_seeder_and_admin_dashboard_authorization(self):
        from app.services.staff_seeder import seed_staff_accounts

        identities = {
            "ADMIN": {
                "username": "seeded-admin",
                "email": "seeded-admin@example.com",
                "password": "Secure-seeded-admin-2026"
            },
            "INVESTIGATOR": {
                "username": "seeded-investigator",
                "email": "seeded-investigator@example.com",
                "password": "Secure-seeded-investigator-2026"
            }
        }
        db = self.TestingSession()
        try:
            users = seed_staff_accounts(db, identities)
            self.assertEqual([user.role for user in users], ["ADMIN", "INVESTIGATOR"])
        finally:
            db.close()
        admin_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "seeded-admin",
                "password": "Secure-seeded-admin-2026"
            }
        )
        self.assertEqual(admin_login.status_code, 200)
        admin_headers = {
            "Authorization": f"Bearer {admin_login.json()['access_token']}"
        }
        customer = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "dashboard-customer",
                "email": "dashboard.customer@example.com",
                "password": "Secure-dashboard-customer-2026"
            }
        )
        self.assertEqual(customer.status_code, 201)
        customer_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "dashboard-customer",
                "password": "Secure-dashboard-customer-2026"
            }
        )
        customer_headers = {
            "Authorization": f"Bearer {customer_login.json()['access_token']}"
        }
        forbidden = self.client.get(
            "/api/v1/admin/dashboard",
            headers=customer_headers
        )
        self.assertEqual(forbidden.status_code, 403)
        summary = self.client.get(
            "/api/v1/admin/dashboard",
            headers=admin_headers
        )
        self.assertEqual(summary.status_code, 200, summary.text)
        self.assertGreaterEqual(summary.json()["totals"]["users"], 3)
        self.assertGreaterEqual(summary.json()["totals"]["accounts"], 1)

    def test_master_admin_bootstrap_and_admin_controls(self):
        from app.core.security import create_access_token, verify_password
        from app.models.user import User
        from app.services.master_admin_bootstrap import bootstrap_master_admin

        password = "Secure-master-admin#2026"
        db = self.TestingSession()
        try:
            master = bootstrap_master_admin(db, password)
            self.assertEqual(master.username, "admin#1")
            self.assertTrue(master.is_master_admin)
            self.assertTrue(verify_password(password, master.password_hash))
            self.assertNotEqual(master.password_hash, password)
            master.email = "master-admin@eagle-vision.invalid"
            db.commit()
            master = bootstrap_master_admin(db, password)
            self.assertEqual(
                master.email,
                "master-admin@eagle-vision.example.com"
            )
            rotated_password = "Secure-master-admin-rotated#2026"
            master = bootstrap_master_admin(db, rotated_password)
            self.assertTrue(verify_password(
                rotated_password,
                master.password_hash
            ))
            self.assertFalse(verify_password(password, master.password_hash))
            master_id = master.id
        finally:
            db.close()
        headers = {
            "Authorization": f"Bearer {create_access_token(master_id, 'ADMIN')}"
        }
        profile = self.client.get("/api/v1/auth/me", headers=headers)
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertTrue(profile.json()["is_master_admin"])
        created = self.client.post(
            "/api/v1/admin/admins",
            json={
                "username": "managed-admin",
                "email": "managed-admin@example.com",
                "password": "Secure-managed-admin#2026"
            },
            headers=headers
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertFalse(created.json()["is_master_admin"])
        deactivated = self.client.delete(
            f"/api/v1/admin/admins/{created.json()['id']}",
            headers=headers
        )
        self.assertEqual(deactivated.status_code, 200, deactivated.text)
        self.assertFalse(deactivated.json()["is_active"])
        cannot_deactivate_master = self.client.delete(
            f"/api/v1/admin/admins/{master_id}",
            headers=headers
        )
        self.assertEqual(cannot_deactivate_master.status_code, 409)
        db = self.TestingSession()
        try:
            deactivated_user = db.get(User, created.json()["id"])
            self.assertIsNotNone(deactivated_user)
            self.assertFalse(deactivated_user.is_active)
        finally:
            db.close()

    def test_simulation_customer_can_authenticate_and_transfer_in_demo_flow(self):
        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "demo-customer-sender",
                "email": "demo.customer.sender@example.com",
                "password": "Secure-demo-customer-sender-2026!"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "demo-customer-receiver",
                "email": "demo.customer.receiver@example.com",
                "password": "Secure-demo-customer-receiver-2026!"
            }
        )
        self.assertEqual(sender.status_code, 201, sender.text)
        self.assertEqual(receiver.status_code, 201, receiver.text)

        from app.models.account import Account
        from app.models.user import User

        db = self.TestingSession()
        try:
            for username in ("demo-customer-sender", "demo-customer-receiver"):
                user = db.query(User).filter(User.username == username).one()
                account = db.query(Account).filter(
                    Account.user_id == user.id
                ).one()
                account.behaviour_profile = "SIMULATION_CUSTOMER"
                account.balance = Decimal("2000.00")
                account.balance_is_synthetic = True
            db.commit()
        finally:
            db.close()

        login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "demo-customer-sender",
                "password": "Secure-demo-customer-sender-2026!"
            }
        )
        self.assertEqual(login.status_code, 200, login.text)
        headers = {
            "Authorization": f"Bearer {login.json()['access_token']}"
        }
        account = self.client.get("/api/v1/accounts/me", headers=headers)
        self.assertEqual(account.status_code, 200, account.text)

        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("LOW")
        ) as assessment:
            transfer = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "125.00",
                    "idempotency_key": "demo-customer-transfer"
                },
                headers=headers
            )
        self.assertEqual(transfer.status_code, 201, transfer.text)
        self.assertEqual(transfer.json()["source"], "SIMULATED_DEMO")
        self.assertEqual(transfer.json()["status"], "COMPLETED")
        assessment.assert_called_once()

        from app.models.prediction import Prediction
        from app.services.transaction_service import create_transfer
        db = self.TestingSession()
        try:
            sender_user = db.query(User).filter(
                User.username == "demo-customer-sender"
            ).one()
            historical = create_transfer(
                db=db,
                sender=sender_user,
                receiver_account_number=receiver.json()["account"]["account_number"],
                amount=Decimal("50.00"),
                idempotency_key="demo-customer-historical-bootstrap",
                source="DEMO_BOOTSTRAP",
                synthetic_scenario="NORMAL",
                bootstrap=True
            )
            historical_id = historical.id
            live = create_transfer(
                db=db,
                sender=sender_user,
                receiver_account_number=receiver.json()["account"]["account_number"],
                amount=Decimal("10.00"),
                idempotency_key="demo-customer-live-inference",
                source="SIMULATED_DEMO",
                synthetic_scenario="NORMAL"
            )
            live_id = live.id
            prediction = db.query(Prediction).filter(
                Prediction.transaction_id == live_id
            ).one()
            signal_status = prediction.model_versions["signal_status"]
            self.assertIsNotNone(prediction.ml_result)
            self.assertIn(signal_status["ml"], {"READY", "FAILED"})
            self.assertIn(signal_status["dl"], {
                "READY",
                "WARMING_UP",
                "FAILED",
                "UNAVAILABLE"
            })
            self.assertIn(signal_status["graph"], {
                "READY",
                "INCOMPLETE",
                "FAILED"
            })
            self.assertIsNone(live.synthetic_ground_truth)
        finally:
            db.close()

        history = self.client.get("/api/v1/transactions/me", headers=headers)
        self.assertEqual(history.status_code, 200, history.text)
        self.assertTrue(any(
            item["id"] == transfer.json()["id"]
            for item in history.json()
        ))
        self.assertTrue(any(
            item["id"] == historical_id
            and item["source"] == "DEMO_BOOTSTRAP"
            and item["synthetic_scenario"] == "NORMAL"
            and item["synthetic_ground_truth"] is None
            for item in history.json()
        ))
        self.assertTrue(any(
            item["id"] == live_id
            and item["synthetic_scenario"] == "NORMAL"
            and item["synthetic_ground_truth"] is None
            for item in history.json()
        ))

    def test_demo_scenarios_persist_real_transfers_and_expose_investigations(self):
        from app.models.account import Account
        from app.models.live_event import LiveEvent
        from app.models.user import User

        usernames = (
            "sim_jijo_r_s",
            "sim_anish_t",
            "sim_lawanya_b",
            "sim_amika_b_s",
            "sim_vinisha_v",
            "sim_jino_s",
            "sim_m_d_luffy"
        )
        db = self.TestingSession()
        try:
            existing_usernames = {
                username
                for (username,) in db.query(User.username).filter(
                    User.username.in_(usernames)
                ).all()
            }
        finally:
            db.close()
        for username in usernames:
            if username in existing_usernames:
                continue
            registered = self.client.post(
                "/api/v1/auth/register",
                json={
                    "username": username,
                    "email": f"{username}@demo.example.com",
                    "password": f"Secure-{username}-demo-2026!"
                }
            )
            self.assertEqual(registered.status_code, 201, registered.text)

        db = self.TestingSession()
        try:
            for username in usernames:
                user = db.query(User).filter(User.username == username).one()
                account = db.query(Account).filter(
                    Account.user_id == user.id
                ).one()
                account.behaviour_profile = "SIMULATION_CUSTOMER"
                account.balance = Decimal("10000.00")
                account.daily_transfer_limit = Decimal("1000000.00")
                account.balance_is_synthetic = True
            db.commit()
            last_event = db.query(LiveEvent.id).order_by(
                LiveEvent.id.desc()
            ).first()
            starting_event_id = last_event[0] if last_event else 0
            demo_account_number = db.query(Account.account_number).join(
                User
            ).filter(User.username == usernames[0]).scalar()
            account_numbers = dict(
                db.query(User.username, Account.account_number).join(
                    Account,
                    Account.user_id == User.id
                ).filter(User.username.in_(usernames)).all()
            )
        finally:
            db.close()

        staff_headers = self._create_staff(
            "demo-scenario-investigator",
            "INVESTIGATOR"
        )
        scenario_runs = (
            ("NORMAL", "500,300", "ca36a1fd-e084-480a-b832-723c178e08cb"),
            ("FAN_IN", "700,900,800", "e6768b78-34da-4c7f-8566-1988df941fdc"),
            ("LAYERING", "2100,1900", "7c0cadb2-cf11-43ab-802e-25911517a887")
        )
        first_transaction_id = None
        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("LOW")
        ) as assessment:
            for scenario, amounts, run_id in scenario_runs:
                response = self.client.post(
                    "/api/v1/admin/demo/scenarios",
                    json={
                        "scenario": scenario,
                        "run_id": run_id,
                        "amounts": amounts.split(","),
                        "delay_ms": 0
                    },
                    headers=staff_headers
                )
                self.assertEqual(response.status_code, 200, response.text)
                run = response.json()
                self.assertEqual(run["status"], "COMPLETED")
                self.assertEqual(run["completed_steps"], run["total_steps"])
                self.assertEqual(run["processed_steps"], run["total_steps"])
                self.assertTrue(all(
                    result["source"] == "SIMULATED_DEMO"
                    and result["synthetic_scenario"] == scenario
                    and result["status"] == "COMPLETED"
                    for result in run["results"]
                ))
                if first_transaction_id is None:
                    first_transaction_id = run["results"][0]["transaction_id"]
            self.assertEqual(assessment.call_count, 7)

        reused = self.client.post(
            "/api/v1/admin/demo/scenarios",
            json={
                "scenario": "NORMAL",
                "run_id": scenario_runs[0][2],
                "amounts": ["500", "300"],
                "delay_ms": 0
            },
            headers=staff_headers
        )
        self.assertEqual(reused.status_code, 409, reused.text)

        listed_demo_account = self.client.get(
            "/api/v1/accounts",
            params={
                "query": demo_account_number,
                "include_demo": "true"
            },
            headers=staff_headers
        )
        self.assertEqual(listed_demo_account.status_code, 200)
        self.assertEqual(len(listed_demo_account.json()), 1)
        self.assertEqual(
            listed_demo_account.json()[0]["account_number"],
            demo_account_number
        )
        hidden_demo_account = self.client.get(
            "/api/v1/accounts",
            params={"query": demo_account_number},
            headers=staff_headers
        )
        self.assertEqual(hidden_demo_account.status_code, 200)
        self.assertEqual(hidden_demo_account.json(), [])

        demo_events = self.client.get(
            f"/api/v1/events/recent?since_id={starting_event_id}&limit=500",
            headers=staff_headers
        )
        self.assertEqual(demo_events.status_code, 200, demo_events.text)
        self.assertTrue(any(
            item["entity_id"] == first_transaction_id
            for item in demo_events.json()
        ))

        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("MEDIUM")
        ):
            pending_run = self.client.post(
                "/api/v1/admin/demo/scenarios",
                json={
                    "scenario": "NORMAL",
                    "run_id": "718e6687-1713-496d-89ee-dc0197ec107f",
                    "amounts": ["500", "300"],
                    "delay_ms": 0
                },
                headers=staff_headers
            )
        self.assertEqual(pending_run.status_code, 200, pending_run.text)
        pending_data = pending_run.json()
        self.assertEqual(pending_data["status"], "PARTIAL")
        self.assertEqual(pending_data["completed_steps"], 0)
        self.assertEqual(pending_data["processed_steps"], 1)
        self.assertEqual(
            [result["status"] for result in pending_data["results"]],
            ["UNDER_REVIEW", "SKIPPED"]
        )

        investigation = self.client.post(
            "/api/v1/investigations",
            json={"transaction_id": first_transaction_id},
            headers=staff_headers
        )
        self.assertEqual(investigation.status_code, 200, investigation.text)
        demo_cases = self.client.get(
            "/api/v1/investigations?source=DEMO",
            headers=staff_headers
        )
        production_cases = self.client.get(
            "/api/v1/investigations?source=PRODUCTION",
            headers=staff_headers
        )
        self.assertTrue(any(
            case["id"] == investigation.json()["id"]
            for case in demo_cases.json()
        ))
        self.assertFalse(any(
            case["id"] == investigation.json()["id"]
            for case in production_cases.json()
        ))

        graph = self.client.get(
            "/api/v1/admin/network?source=DEMO",
            headers=staff_headers
        )
        self.assertEqual(graph.status_code, 200, graph.text)
        graph_data = graph.json()
        self.assertTrue(graph_data["edges"])
        expected_edges = (
            ("sim_jijo_r_s", "sim_amika_b_s"),
            ("sim_anish_t", "sim_amika_b_s"),
            ("sim_lawanya_b", "sim_amika_b_s"),
            ("sim_amika_b_s", "sim_vinisha_v"),
            ("sim_vinisha_v", "sim_jino_s")
        )
        for sender, receiver in expected_edges:
            self.assertTrue(any(
                edge["source"] == account_numbers[sender]
                and edge["target"] == account_numbers[receiver]
                for edge in graph_data["edges"]
            ), f"Missing completed graph edge {sender} -> {receiver}")
        self.assertTrue(any(
            item["status"] == "UNDER_REVIEW"
            for item in graph_data["non_money_movement_transactions"]
        ))

    def test_staff_network_endpoint_returns_completed_transfer_graph(self):
        from app.core.security import create_access_token, hash_password
        from app.models.user import User

        sender = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "graph-sender",
                "email": "graph.sender@example.com",
                "password": "Secure-graph-sender-2026!"
            }
        )
        receiver = self.client.post(
            "/api/v1/auth/register",
            json={
                "username": "graph-receiver",
                "email": "graph.receiver@example.com",
                "password": "Secure-graph-receiver-2026!"
            }
        )
        self.assertEqual(sender.status_code, 201, sender.text)
        self.assertEqual(receiver.status_code, 201, receiver.text)

        sender_login = self.client.post(
            "/api/v1/auth/login",
            json={
                "username": "graph-sender",
                "password": "Secure-graph-sender-2026!"
            }
        )
        sender_headers = {
            "Authorization": f"Bearer {sender_login.json()['access_token']}"
        }
        self._deposit(sender_headers, "1250.00", "graph-transfer-funding")
        with patch(
            "app.services.transaction_service.assess_transaction",
            return_value=self._assessment("LOW")
        ):
            transfer = self.client.post(
                "/api/v1/transactions",
                json={
                    "receiver_account_number": receiver.json()["account"]["account_number"],
                    "amount": "25.00",
                    "idempotency_key": "graph-test-transfer"
                },
                headers=sender_headers
            )
        self.assertEqual(transfer.status_code, 201, transfer.text)
        self.assertEqual(transfer.json()["status"], "COMPLETED")

        db = self.TestingSession()
        try:
            investigator = User(
                username="graph-investigator",
                email="graph.investigator@example.com",
                password_hash=hash_password("Secure-graph-investigator-2026!"),
                role="INVESTIGATOR"
            )
            db.add(investigator)
            db.commit()
            db.refresh(investigator)
            investigator_id = investigator.id
        finally:
            db.close()

        investigator_headers = {
            "Authorization": f"Bearer {create_access_token(investigator_id, 'INVESTIGATOR')}"
        }
        graph = self.client.get(
            "/api/v1/admin/network",
            headers=investigator_headers
        )
        self.assertEqual(graph.status_code, 200, graph.text)
        graph_data = graph.json()
        sender_number = sender.json()["account"]["account_number"]
        receiver_number = receiver.json()["account"]["account_number"]
        self.assertTrue(
            any(
                edge["source"] == sender_number
                and edge["target"] == receiver_number
                for edge in graph_data["edges"]
            ),
            graph_data["edges"]
        )

    @staticmethod
    def _assessment(risk_level, complete=True):
        insufficient = risk_level == "INCOMPLETE"
        decision_status = (
            "COMPLETE" if complete
            else "INSUFFICIENT_EVIDENCE"
            if insufficient
            else "FALLBACK"
        )
        return {
            "ml_result": (
                None if insufficient
                else {"fraud_probability": 0.1, "prediction": 0}
            ),
            "dl_result": (
                {"anomaly_score": 0.01, "threshold": 0.1, "is_anomaly": False}
                if complete else None
            ),
            "graph_result": (
                None if insufficient else {
                    "graph_risk_score": 10.0,
                    "risk_level": "LOW",
                    "risk_reasons": ["Test graph result."]
                }
            ),
            "decision_result": {
                "final_risk_level": risk_level,
                "risk_reasons": ["Test risk decision."],
                "assessment_complete": complete,
                "decision_status": decision_status,
                "assessment_path": "ENSEMBLE" if complete else "FALLBACK",
                "missing_signals": [] if complete else [
                    "ML fraud probability",
                    "DL anomaly score",
                    "graph risk score"
                ] if insufficient else [
                    "DL anomaly score"
                ],
                "human_review_status": (
                    "NOT_REQUIRED" if risk_level == "LOW" else "REQUIRED"
                )
            },
            "model_versions": {
                "signal_status": {
                    "ml": "UNAVAILABLE" if insufficient else "READY",
                    "dl": "READY" if complete else "WARMING_UP",
                    "graph": "UNAVAILABLE" if insufficient else "READY"
                }
            }
        }

    def _create_staff(self, username, role):
        from app.core.security import create_access_token, hash_password
        from app.models.user import User

        db = self.TestingSession()
        try:
            user = User(
                username=username,
                email=f"{username}@example.com",
                password_hash=hash_password("Secure-staff-password-2026"),
                role=role
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            token = create_access_token(user.id, user.role)
        finally:
            db.close()
        return {"Authorization": f"Bearer {token}"}

    def _deposit(self, headers, amount, idempotency_key):
        response = self.client.post(
            "/api/v1/banking/deposits",
            json={"amount": amount, "idempotency_key": idempotency_key},
            headers=headers
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()


def main():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(BackendApiTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
