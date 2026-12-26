from decimal import Decimal
from types import SimpleNamespace
import unittest

from app.services.transaction_explanation_service import (
    build_transaction_explanation
)


class TransactionExplanationServiceTests(unittest.TestCase):
    def _build(self, status, probability=None, ledger_count=0):
        transaction = SimpleNamespace(
            id="transaction-1",
            reference="EVTX-REFERENCE",
            transaction_type="TRANSFER",
            amount=Decimal("25.00"),
            sender_account_id=1,
            receiver_account_id=2,
            status=status,
            source="PRODUCTION",
            created_at=None,
            sender_display_name="Aven Marlowe",
            receiver_display_name="Bryn Solari",
            risk_level="INCOMPLETE",
            risk_reasons=["Assessment evidence is incomplete."],
            decided_at=None
        )
        prediction = SimpleNamespace(
            ml_result=(
                {"fraud_probability": probability, "prediction": 0}
                if probability is not None else None
            ),
            dl_result=None,
            graph_result=None,
            model_versions={
                "signal_status": {
                    "ml": "READY" if probability is not None else "UNAVAILABLE",
                    "dl": "WARMING_UP",
                    "graph": "INCOMPLETE"
                }
            },
            decision_result={
                "final_risk_level": "INCOMPLETE",
                "decision_status": "INSUFFICIENT_EVIDENCE",
                "assessment_path": "FALLBACK",
                "assessment_complete": False,
                "human_review_status": "REQUIRED",
                "missing_signals": ["LSTM anomaly score", "graph risk score"],
                "risk_reasons": ["Assessment evidence is incomplete."],
                "behavioral_result": None,
                "velocity_result": None
            }
        )
        ledger = [
            SimpleNamespace(
                entry_type="POSTING",
                side="DEBIT" if index == 0 else "CREDIT",
                amount=Decimal("25.00"),
                account_id=1 if index == 0 else 2
            )
            for index in range(ledger_count)
        ]
        return build_transaction_explanation(
            transaction,
            prediction,
            ledger,
            None
        )

    def test_explanation_preserves_small_raw_probability(self):
        probability = 7.25e-7

        explanation = self._build("BLOCKED", probability)

        self.assertEqual(
            explanation["technical"]["signals"]["xgboost"]["fraud_probability"],
            probability
        )
        self.assertIn(
            "7.25e-07",
            explanation["simple"]["xgboost"]
        )
        self.assertFalse(
            explanation["technical"]["money_movement"]["completed"]
        )

    def test_missing_signals_are_explained_without_claiming_money_moved(self):
        explanation = self._build("UNDER_REVIEW")

        self.assertIn(
            "LSTM anomaly score",
            explanation["simple"]["unavailable_signals"]
        )
        self.assertFalse(
            explanation["technical"]["money_movement"]["completed"]
        )
        self.assertIn("reserved", explanation["simple"]["money_action"])

    def test_completed_transfer_requires_balanced_postings_for_confirmation(self):
        explanation = self._build("COMPLETED", 0.01, ledger_count=2)

        self.assertTrue(
            explanation["technical"]["money_movement"]["completed"]
        )
        self.assertEqual(
            explanation["technical"]["money_movement"]["posting_ledger_entries"],
            2
        )


if __name__ == "__main__":
    unittest.main()
