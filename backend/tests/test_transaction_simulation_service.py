import csv
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.services.transaction_simulation_service import (
    NoMatchingPaySimScenario,
    _load_transfer_samples,
    sample_paysim_transfer
)


class TransactionSimulationServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dataset_path = Path(self.temp_dir.name) / "paysim.csv"
        with self.dataset_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["step", "type", "amount", "isFraud"])
            writer.writerow([1, "TRANSFER", "25.25", 1])
            writer.writerow([2, "PAYMENT", "10.00", 1])
            writer.writerow([3, "TRANSFER", "75.50", 0])
        _load_transfer_samples.cache_clear()

    def tearDown(self):
        _load_transfer_samples.cache_clear()
        self.temp_dir.cleanup()

    def test_fraud_scenario_uses_matching_dataset_transfer_within_limit(self):
        sample = sample_paysim_transfer(
            self.dataset_path,
            Decimal("50.00"),
            "FRAUD"
        )
        self.assertEqual(sample["amount"], Decimal("25.25"))
        self.assertEqual(sample["source_step"], 1)
        self.assertEqual(sample["source_label"], "FRAUD")
        self.assertEqual(sample["dataset"], "PaySim")

    def test_scenario_with_no_eligible_dataset_transfer_is_rejected(self):
        with self.assertRaises(NoMatchingPaySimScenario):
            sample_paysim_transfer(
                self.dataset_path,
                Decimal("20.00"),
                "FRAUD"
            )

    def test_non_transfer_rows_are_not_used_for_samples(self):
        with patch(
            "app.services.transaction_simulation_service.random.choice",
            side_effect=lambda values: values[0]
        ):
            sample = sample_paysim_transfer(
                self.dataset_path,
                Decimal("100.00"),
                "ANY"
            )
        self.assertEqual(sample["source_step"], 1)


if __name__ == "__main__":
    unittest.main()
