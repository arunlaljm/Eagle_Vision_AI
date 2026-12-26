from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import joblib
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.errors import ApplicationError
from app.database.base import Base
from app.models.account import Account
from app.models.model_candidate import ModelCandidate
from app.models.transaction import Transaction
from app.models.user import User
from app.services.model_lifecycle_service import (
    prepare_training_dataset,
    _promotion_gate,
    promote_candidate,
    rollback_latest_candidate
)


class _FixedProbabilityModel:
    def __init__(self, feature_names):
        self.feature_names_in_ = feature_names

    def predict(self, features):
        return [0] * len(features)

    def predict_proba(self, features):
        return [[0.9, 0.1] for _ in range(len(features))]


class ModelLifecycleServiceTests(unittest.TestCase):
    def _database(self):
        folder = tempfile.TemporaryDirectory(prefix="eagle-training-data-")
        engine = create_engine(
            f"sqlite:///{(Path(folder.name) / 'training.sqlite').as_posix()}",
            connect_args={"check_same_thread": False}
        )
        Base.metadata.create_all(bind=engine)
        return folder, engine, sessionmaker(
            bind=engine,
            expire_on_commit=False
        )

    def test_dataset_uses_confirmed_labels_and_disjoint_temporal_splits(self):
        folder, engine, session_factory = self._database()
        with tempfile.TemporaryDirectory(prefix="eagle-dataset-output-") as output:
            with patch(
                "app.services.model_lifecycle_service.DATASET_DIR",
                Path(output)
            ), session_factory() as db:
                sender = User(
                    username="training-sender",
                    display_name="Aven Marlowe",
                    email="training.sender@vicebanks.demo",
                    password_hash="test-hash",
                    role="CUSTOMER"
                )
                receiver = User(
                    username="training-receiver",
                    display_name="Bryn Solari",
                    email="training.receiver@vicebanks.demo",
                    password_hash="test-hash",
                    role="CUSTOMER"
                )
                db.add_all((sender, receiver))
                db.flush()
                sender_account = Account(
                    user_id=sender.id,
                    account_number="EV0000000000000011",
                    upi_id="training.sender@vicebanks",
                    balance=Decimal("1000000.00"),
                    reserved_balance=Decimal("0.00"),
                    daily_transfer_limit=Decimal("1000000.00"),
                    behaviour_profile="SIMULATION_CUSTOMER",
                    status="ACTIVE",
                    balance_is_synthetic=True
                )
                receiver_account = Account(
                    user_id=receiver.id,
                    account_number="EV0000000000000012",
                    upi_id="training.receiver@vicebanks",
                    balance=Decimal("1000000.00"),
                    reserved_balance=Decimal("0.00"),
                    daily_transfer_limit=Decimal("1000000.00"),
                    behaviour_profile="SIMULATION_CUSTOMER",
                    status="ACTIVE",
                    balance_is_synthetic=True
                )
                db.add_all((sender_account, receiver_account))
                db.flush()
                start = datetime(2026, 1, 1, tzinfo=timezone.utc)
                transactions = []
                for index in range(30):
                    amount = Decimal(str(100 + index * 10)).quantize(
                        Decimal("0.01")
                    )
                    transactions.append(Transaction(
                        reference=f"EVTX-TRAINING-{index:04d}",
                        idempotency_key=f"training-{index}",
                        sender_user_id=sender.id,
                        sender_account_id=sender_account.id,
                        receiver_account_id=receiver_account.id,
                        amount=amount,
                        transaction_type="TRANSFER",
                        source="SIMULATED_DEMO",
                        synthetic_scenario="NORMAL",
                        synthetic_ground_truth=index % 2 == 0,
                        synthetic_label_source="ADMIN_REVIEW",
                        status="COMPLETED",
                        risk_level="LOW",
                        risk_reasons=[],
                        step=index + 1,
                        sender_balance_before=Decimal("1000000.00"),
                        receiver_balance_before=Decimal("1000000.00"),
                        created_at=start + timedelta(minutes=index)
                    ))
                transactions.append(Transaction(
                    reference="EVTX-TRAINING-UNKNOWN",
                    idempotency_key="training-unknown",
                    sender_user_id=sender.id,
                    sender_account_id=sender_account.id,
                    receiver_account_id=receiver_account.id,
                    amount=Decimal("900.00"),
                    transaction_type="TRANSFER",
                    source="SIMULATED_DEMO",
                    synthetic_scenario="MIXED",
                    synthetic_ground_truth=None,
                    status="COMPLETED",
                    risk_level="LOW",
                    risk_reasons=[],
                    step=31,
                    sender_balance_before=Decimal("1000000.00"),
                    receiver_balance_before=Decimal("1000000.00"),
                    created_at=start + timedelta(minutes=30)
                ))
                db.add_all(transactions)
                db.commit()

                manifest = prepare_training_dataset(db)
                dataset_path = Path(output) / manifest["dataset_version"]
                self.assertTrue(manifest["synthetic_only"])
                self.assertTrue(manifest["temporal_split"])
                self.assertTrue(manifest["test_used_for_tuning"] is False)
                self.assertEqual(
                    sum(split["rows"] for split in manifest["splits"].values()),
                    30
                )
                self.assertTrue(all(
                    split["fraud_labels"] > 0
                    and split["legitimate_labels"] > 0
                    for split in manifest["splits"].values()
                ))
                train = pd.read_csv(dataset_path / "train.csv")
                validation = pd.read_csv(dataset_path / "validation.csv")
                test = pd.read_csv(dataset_path / "test.csv")
                self.assertEqual(
                    set(train.columns) - {"isFraud"},
                    set(manifest["feature_names"])
                )
                self.assertNotIn("nameOrig", train.columns)
                self.assertLess(
                    train["step"].max(),
                    validation["step"].min()
                )
                self.assertLess(
                    validation["step"].max(),
                    test["step"].min()
                )
        engine.dispose()
        folder.cleanup()

    def test_temporal_training_rejects_missing_confirmed_classes(self):
        folder, engine, session_factory = self._database()
        with session_factory() as db:
            with tempfile.TemporaryDirectory(prefix="eagle-empty-dataset-") as output, patch(
                "app.services.model_lifecycle_service.DATASET_DIR",
                Path(output)
            ):
                with self.assertRaises(ApplicationError) as raised:
                    prepare_training_dataset(db)
        self.assertEqual(raised.exception.code, "NO_CONFIRMED_LABELS")
        engine.dispose()
        folder.cleanup()

    def test_promotion_gate_requires_non_degrading_validation_pr_auc_and_recall(self):
        candidate = ModelCandidate(
            id="candidate",
            dataset_version="dataset",
            status="EVALUATED",
            artifact_path="storage/model_candidates/candidate.joblib",
            baseline_metrics={"pr_auc": 0.6, "recall": 0.75},
            candidate_metrics={
                "validation": {
                    "candidate": {"pr_auc": 0.6, "recall": 0.75}
                }
            },
            feature_names=[]
        )
        self.assertEqual(_promotion_gate(candidate), (True, None))

        candidate.candidate_metrics["validation"]["candidate"]["recall"] = 0.74
        allowed, reason = _promotion_gate(candidate)
        self.assertFalse(allowed)
        self.assertIn("recall", reason)

    def test_candidate_promotion_preserves_and_restores_previous_artifact(self):
        from app.models.audit_log import AuditLog

        folder, engine, session_factory = self._database()
        with tempfile.TemporaryDirectory(
            prefix="eagle-model-registry-"
        ) as temporary:
            root = Path(temporary)
            candidate_directory = root / "storage" / "model_candidates"
            registry_directory = root / "storage" / "model_registry"
            registry_models = registry_directory / "models"
            manifest_path = registry_directory / "deployed_xgboost.json"
            baseline_path = root / "saved_models" / "baseline.joblib"
            candidate_id = "candidate-promotion-test"
            artifact_path = candidate_directory / f"{candidate_id}.joblib"
            candidate_directory.mkdir(parents=True)
            baseline_path.parent.mkdir(parents=True)
            model = _FixedProbabilityModel(["feature"])
            joblib.dump(model, artifact_path)
            joblib.dump(model, baseline_path)

            with session_factory() as db:
                administrator = User(
                    username="promotion-admin",
                    display_name="Promotion Administrator",
                    email="promotion-admin@example.test",
                    password_hash="test-hash",
                    role="ADMIN"
                )
                candidate = ModelCandidate(
                    id=candidate_id,
                    dataset_version="dataset-version",
                    status="EVALUATED",
                    artifact_path=artifact_path.relative_to(root).as_posix(),
                    baseline_metrics={"pr_auc": 0.5, "recall": 0.5},
                    candidate_metrics={
                        "validation": {
                            "candidate": {
                                "pr_auc": 0.5,
                                "recall": 0.5
                            }
                        }
                    },
                    feature_names=["feature"]
                )
                db.add_all((administrator, candidate))
                db.commit()

                with (
                    patch(
                        "app.services.model_lifecycle_service.BACKEND_DIR",
                        root
                    ),
                    patch(
                        "app.services.model_lifecycle_service.CANDIDATE_DIR",
                        candidate_directory
                    ),
                    patch(
                        "app.services.model_lifecycle_service.REGISTRY_MODEL_DIR",
                        registry_models
                    ),
                    patch(
                        "app.services.model_lifecycle_service.MODEL_REGISTRY_DIR",
                        registry_directory
                    ),
                    patch(
                        "app.services.model_lifecycle_service.DEPLOYED_MODEL_MANIFEST",
                        manifest_path
                    ),
                    patch(
                        "app.services.model_lifecycle_service.get_deployed_model_details",
                        return_value=(baseline_path, "baseline-v1")
                    )
                ):
                    promoted = promote_candidate(
                        db,
                        candidate,
                        administrator,
                        "Validated in isolated test storage."
                    )
                    self.assertEqual(promoted.status, "PROMOTED")
                    self.assertTrue(
                        Path(root / promoted.previous_artifact_path).is_file()
                    )
                    self.assertTrue(manifest_path.is_file())
                    self.assertEqual(
                        db.query(AuditLog).filter(
                            AuditLog.action == "MODEL_CANDIDATE_PROMOTED"
                        ).count(),
                        1
                    )

                    rolled_back = rollback_latest_candidate(
                        db,
                        administrator,
                        "Rollback path test."
                    )
                    self.assertEqual(rolled_back.status, "ROLLED_BACK")
                    self.assertEqual(
                        json.loads(
                            manifest_path.read_text(encoding="utf-8")
                        )["version"],
                        "rollback-candidate-promotion-test"
                    )
                    self.assertEqual(
                        db.query(AuditLog).filter(
                            AuditLog.action == "MODEL_CANDIDATE_ROLLED_BACK"
                        ).count(),
                        1
                    )

        engine.dispose()
        folder.cleanup()


if __name__ == "__main__":
    unittest.main()
