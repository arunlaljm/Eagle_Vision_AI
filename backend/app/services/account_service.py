import random
import re
import secrets
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache

import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.account import Account


@lru_cache(maxsize=1)
def _paysim_balance_sample() -> tuple[float, ...]:
    settings = get_settings()
    path = settings.paysim_data_path
    if not path.is_file():
        raise RuntimeError(
            f"Cannot generate a PaySim-pattern synthetic balance; "
            f"dataset is missing: {path}"
        )
    sample = pd.read_csv(
        path,
        usecols=["oldbalanceOrg"],
        nrows=100_000
    )["oldbalanceOrg"]
    values = tuple(
        float(value)
        for value in sample
        if pd.notna(value)
        and settings.synthetic_balance_minimum <= float(value)
        <= settings.synthetic_balance_maximum
    )
    if not values:
        raise RuntimeError(
            "PaySim dataset contains no balance values in the configured range."
        )
    return values


def generate_synthetic_balance() -> Decimal:
    amount = random.choice(_paysim_balance_sample())
    return Decimal(str(amount)).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )


def generate_account_number(db: Session) -> str:
    for _ in range(10):
        candidate = "EV" + "".join(
            str(secrets.randbelow(10)) for _ in range(16)
        )
        exists = db.query(Account.id).filter(
            Account.account_number == candidate
        ).first()
        if exists is None:
            return candidate
    raise RuntimeError("Unable to allocate a unique virtual account number.")


def generate_upi_id(db: Session, display_name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", ".", display_name.lower()).strip(".")
    base = base[:48].strip(".") or "customer"
    candidate = f"{base}@vicebanks"
    suffix = 1
    while db.query(Account.id).filter(Account.upi_id == candidate).first():
        candidate = f"{base}.{suffix}@vicebanks"
        suffix += 1
    return candidate
