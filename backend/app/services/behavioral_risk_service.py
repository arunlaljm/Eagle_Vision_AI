from decimal import Decimal
from statistics import median
from typing import Sequence

from ai_engine.decision_engine.schemas import BehavioralResult


MINIMUM_AMOUNT_HISTORY = 3


def assess_amount_deviation(
    current_amount: Decimal,
    historical_amounts: Sequence[Decimal]
) -> BehavioralResult:
    amounts = [
        Decimal(str(amount))
        for amount in historical_amounts
        if Decimal(str(amount)) > 0
    ]
    current = Decimal(str(current_amount))
    if len(amounts) < MINIMUM_AMOUNT_HISTORY:
        return BehavioralResult(
            current_amount=float(current),
            status="INSUFFICIENT_HISTORY",
            baseline_sample_size=len(amounts),
            historical_median=None,
            deviation_ratio=None,
            risk_level="UNKNOWN",
            risk_reasons=[
                "Amount deviation unavailable: at least three prior outgoing "
                f"transfer attempts are required; observed {len(amounts)}."
            ]
        )

    historical_median = Decimal(str(median(amounts)))
    deviation_ratio = current / historical_median
    risk_level = (
        "HIGH" if deviation_ratio >= Decimal("10")
        else "MEDIUM" if deviation_ratio >= Decimal("3")
        else "LOW"
    )
    return BehavioralResult(
        current_amount=float(current),
        status="READY",
        baseline_sample_size=len(amounts),
        historical_median=float(historical_median),
        deviation_ratio=float(deviation_ratio),
        risk_level=risk_level,
        risk_reasons=[
            "Current transaction amount is approximately "
            f"{deviation_ratio:.1f}x the account's historical median "
            f"outgoing transfer of ₹{historical_median:,.2f} "
            f"({len(amounts)} prior outgoing transfer attempts)."
        ]
    )
