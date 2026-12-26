import csv
import random
import secrets
from decimal import Decimal
from pathlib import Path

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, validate_password_strength
from app.models.account import Account
from app.models.audit_log import AuditLog
from app.models.user import User
from app.services.account_service import generate_account_number, generate_upi_id


_LEGACY_CUSTOMER_NAMES = (
    "Jijo R S",
    "Anish T",
    "Lawanya B",
    "Amika B S",
    "Vinisha V",
    "Jino S",
    "MuhuSina S",
    "Robert J",
    "M D Luffy",
    "Dev N",
    "Nila P",
    "Arjun K"
)
_SYNTHETIC_GIVEN_NAMES = (
    "Aven", "Bryn", "Celyn", "Dara", "Eris", "Fenn", "Ivo", "Jori",
    "Kestrel", "Luma", "Miro", "Nemi", "Orin", "Pella", "Quin",
    "Riven", "Sela", "Tavi", "Uma", "Vero", "Wynn", "Xara", "Yori",
    "Zella"
)
_SYNTHETIC_FAMILY_NAMES = (
    "Marlowe", "Solari", "Voss", "Fenwick", "Calder", "Rowan", "North",
    "Bellweather", "Morrow", "Wren", "Foxglove", "Ashford", "Vale",
    "Thorne", "Linden", "Sable", "Hollis", "Cove", "Aster", "Briar",
    "Quill", "Rook", "Ember", "Fable"
)
TARGET_SIMULATED_CUSTOMERS = 24
SIMULATION_PROFILE = "SIMULATION_CUSTOMER"
BACKEND_DIR = Path(__file__).resolve().parents[2]
CREDENTIALS_PATH = (
    BACKEND_DIR / "storage" / "simulated_customer_credentials.csv"
)
_CREDENTIAL_FIELDS = (
    "display_name",
    "username",
    "password",
    "transaction_pin",
    "upi_id",
    "account_number"
)


def _username_for(display_name: str) -> str:
    normalized = "".join(
        character.lower() if character.isalnum() else "_"
        for character in display_name
    ).strip("_")
    return f"sim_{normalized}"[:32]


def _simulated_customer_names(db: Session) -> list[str]:
    legacy_by_username = {
        _username_for(name): name
        for name in _LEGACY_CUSTOMER_NAMES
    }
    existing_rows = db.query(User.username, User.display_name).join(
        Account,
        Account.user_id == User.id
    ).filter(
        Account.behaviour_profile == SIMULATION_PROFILE
    ).all()
    names = list(_LEGACY_CUSTOMER_NAMES)
    for username, display_name in existing_rows:
        if not username.startswith("sim_"):
            continue
        existing_name = legacy_by_username.get(username, display_name)
        if existing_name and existing_name not in names:
            names.append(existing_name)

    usernames = {_username_for(name) for name in names}
    while len(names) < TARGET_SIMULATED_CUSTOMERS:
        display_name = (
            f"{secrets.choice(_SYNTHETIC_GIVEN_NAMES)} "
            f"{secrets.choice(_SYNTHETIC_FAMILY_NAMES)}"
        )
        username = _username_for(display_name)
        if display_name in names or username in usernames:
            continue
        names.append(display_name)
        usernames.add(username)
    return names


def _read_credentials() -> dict[str, dict[str, str]]:
    if not CREDENTIALS_PATH.exists():
        return {}
    with CREDENTIALS_PATH.open(newline="", encoding="utf-8") as file:
        return {
            row["username"]: row
            for row in csv.DictReader(file)
            if row.get("username")
        }


def _write_credentials(rows: list[dict[str, str]]) -> None:
    CREDENTIALS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = CREDENTIALS_PATH.with_suffix(".tmp")
    with temporary_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=_CREDENTIAL_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    temporary_path.replace(CREDENTIALS_PATH)


def _new_password() -> str:
    password = f"Vb!{secrets.token_urlsafe(18)}9a"
    validate_password_strength(password)
    return password


def _new_transaction_pin() -> str:
    return "".join(str(secrets.randbelow(10)) for _ in range(6))


def ensure_simulated_customers(db: Session) -> tuple[list[Account], int]:
    settings = get_settings()
    credentials = _read_credentials()
    accounts: list[Account] = []
    credential_rows: list[dict[str, str]] = []
    created_count = 0
    customer_names = _simulated_customer_names(db)

    try:
        for display_name in customer_names:
            username = _username_for(display_name)
            user = db.query(User).filter(User.username == username).first()
            stored_credentials = credentials.get(username)
            transaction_pin = (
                stored_credentials.get("transaction_pin")
                if stored_credentials else None
            )
            if not transaction_pin or len(transaction_pin) != 6 or not transaction_pin.isdigit():
                transaction_pin = _new_transaction_pin()
            if user is not None and (
                user.role != "CUSTOMER"
                or user.account is None
                or user.account.behaviour_profile != SIMULATION_PROFILE
            ):
                raise RuntimeError(
                    f"Simulation identity {username} already exists in an incompatible state."
                )

            if stored_credentials is None:
                password = _new_password()
                if user is not None:
                    user.password_hash = hash_password(password)
            else:
                password = stored_credentials["password"]
            if user is not None:
                user.transaction_pin_hash = hash_password(transaction_pin)

            if user is None:
                user = User(
                    username=username,
                    display_name=display_name,
                    email=f"{username}@vicebanks.demo",
                    password_hash=hash_password(password),
                    transaction_pin_hash=hash_password(transaction_pin),
                    role="CUSTOMER"
                )
                db.add(user)
                db.flush()
                account = Account(
                    user_id=user.id,
                    account_number=generate_account_number(db),
                    upi_id=generate_upi_id(db, display_name),
                    balance=Decimal(str(random.randint(50_000, 500_000))).quantize(
                        Decimal("0.01")
                    ),
                    daily_transfer_limit=Decimal(str(settings.daily_transfer_limit)),
                    behaviour_profile=SIMULATION_PROFILE,
                    status="ACTIVE",
                    balance_is_synthetic=True
                )
                db.add(account)
                db.flush()
                db.add(AuditLog(
                    actor_user_id=None,
                    action="SIMULATION_ACCOUNT_CREATED",
                    entity_type="Account",
                    entity_id=str(account.id),
                    details={
                        "display_name": display_name,
                        "upi_id": account.upi_id
                    }
                ))
                created_count += 1
            else:
                account = user.account
                if user.display_name != display_name:
                    user.display_name = display_name
                if user.email.endswith("@example.invalid"):
                    user.email = f"{username}@vicebanks.demo"
                if not account.upi_id:
                    account.upi_id = generate_upi_id(db, display_name)
                if account.balance < Decimal("50000.00"):
                    account.balance = Decimal(str(random.randint(50_000, 500_000)))

            accounts.append(account)
            credential_rows.append({
                "display_name": display_name,
                "username": username,
                "password": password,
                "transaction_pin": transaction_pin,
                "upi_id": account.upi_id or "",
                "account_number": account.account_number
            })

        db.commit()
        for account in accounts:
            db.refresh(account)
    except (IntegrityError, OSError, RuntimeError, TypeError, ValueError):
        db.rollback()
        raise

    _write_credentials(credential_rows)
    return accounts, created_count
