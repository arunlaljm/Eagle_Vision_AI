import random
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from pathlib import Path
from typing import Literal

import pandas as pd


PaySimScenario = Literal["ANY", "FRAUD", "LEGITIMATE"]
PAYSIM_SAMPLE_ROWS = 100_000


class NoMatchingPaySimScenario(LookupError):
    pass


@lru_cache(maxsize=1)
def _load_transfer_samples(dataset_path: str) -> tuple[tuple[int, float, bool], ...]:
    path = Path(dataset_path)
    if not path.is_file():
        raise FileNotFoundError(f"PaySim dataset is missing: {path}")

    frame = pd.read_csv(
        path,
        usecols=["step", "type", "amount", "isFraud"],
        nrows=PAYSIM_SAMPLE_ROWS
    )
    transfers = frame.loc[
        (frame["type"] == "TRANSFER")
        & frame["step"].notna()
        & frame["amount"].notna()
        & frame["isFraud"].isin([0, 1]),
        ["step", "amount", "isFraud"]
    ]
    return tuple(
        (int(row.step), float(row.amount), bool(row.isFraud))
        for row in transfers.itertuples(index=False)
        if float(row.amount) > 0
    )


def sample_paysim_transfer(
    dataset_path: Path,
    maximum_amount: Decimal,
    scenario: PaySimScenario = "ANY"
) -> dict[str, str | int | Decimal]:
    if maximum_amount <= 0:
        raise NoMatchingPaySimScenario(
            "No transfer amount is available within the current account limits."
        )

    samples = _load_transfer_samples(str(dataset_path))
    maximum = float(maximum_amount)
    eligible = [
        sample for sample in samples
        if sample[1] <= maximum
        and (
            scenario == "ANY"
            or (scenario == "FRAUD" and sample[2])
            or (scenario == "LEGITIMATE" and not sample[2])
        )
    ]
    if not eligible:
        raise NoMatchingPaySimScenario(
            "No PaySim transfer sample of that type fits the current account balance and daily limit."
        )

    step, amount, is_fraud = random.choice(eligible)
    return {
        "dataset": "PaySim",
        "amount": Decimal(str(amount)).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP
        ),
        "source_step": step,
        "source_label": "FRAUD" if is_fraud else "LEGITIMATE"
    }
