import sys
from decimal import Decimal
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.behavioral_risk_service import assess_amount_deviation


def main():
    history = [
        Decimal("1000.00"),
        Decimal("1200.00"),
        Decimal("900.00"),
        Decimal("1100.00")
    ]

    normal = assess_amount_deviation(Decimal("1000.00"), history)
    assert normal.status == "READY"
    assert normal.historical_median == 1050.0
    assert normal.deviation_ratio < 3
    assert normal.risk_level == "LOW"

    moderate = assess_amount_deviation(Decimal("3150.00"), history)
    assert moderate.risk_level == "MEDIUM"
    assert moderate.deviation_ratio == 3.0

    extreme = assess_amount_deviation(Decimal("100000.00"), history)
    assert extreme.risk_level == "HIGH"
    assert extreme.deviation_ratio > 90

    insufficient = assess_amount_deviation(
        Decimal("100000.00"),
        history[:2]
    )
    assert insufficient.status == "INSUFFICIENT_HISTORY"
    assert insufficient.baseline_sample_size == 2
    assert insufficient.deviation_ratio is None


if __name__ == "__main__":
    main()
