import json

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, validate_password_strength
from app.database.database import SessionLocal
from app.models.account import Account
from app.models.user import User
from app.services.account_service import (
    generate_account_number,
    generate_synthetic_balance
)


DEMO_PROFILES = (
    ("U001", "REGULAR_CUSTOMER"),
    ("U002", "SALARY_ACCOUNT"),
    ("U003", "BUSINESS_ACCOUNT"),
    ("U004", "HIGH_VALUE_CUSTOMER"),
    ("U005", "UNUSUAL_BEHAVIOUR"),
    ("U006", "RAPID_FORWARDING"),
    ("U007", "ANOMALY_TESTING")
)


def seed_demo_accounts(
    db: Session,
    passwords: dict[str, str]
) -> list[Account]:
    expected_ids = {demo_id for demo_id, _ in DEMO_PROFILES}
    if set(passwords) != expected_ids:
        raise ValueError("Provide exactly one password for each demo ID U001-U007.")
    for password in passwords.values():
        if not isinstance(password, str) or not 12 <= len(password) <= 128:
            raise ValueError("Each demo password must be 12-128 characters.")
        validate_password_strength(password)

    existing_accounts: dict[str, Account] = {}
    for demo_id, profile in DEMO_PROFILES:
        username = f"demo_{demo_id.lower()}"
        user = db.query(User).filter(User.username == username).first()
        if user is None:
            continue
        if (
            user.role != "CUSTOMER"
            or user.account is None
            or user.account.behaviour_profile != profile
        ):
            raise RuntimeError(
                f"Demo identity {username} already exists in an incompatible state."
            )
        existing_accounts[demo_id] = user.account

    created: list[Account] = []
    try:
        for demo_id, profile in DEMO_PROFILES:
            if demo_id in existing_accounts:
                created.append(existing_accounts[demo_id])
                continue
            username = f"demo_{demo_id.lower()}"
            user = User(
                username=username,
                email=f"{username}@example.invalid",
                password_hash=hash_password(passwords[demo_id]),
                role="CUSTOMER"
            )
            db.add(user)
            db.flush()
            account = Account(
                user_id=user.id,
                account_number=generate_account_number(db),
                balance=generate_synthetic_balance(),
                daily_transfer_limit=get_settings().daily_transfer_limit,
                behaviour_profile=profile,
                status="ACTIVE",
                balance_is_synthetic=True
            )
            db.add(account)
            created.append(account)
        db.commit()
        for account in created:
            db.refresh(account)
        return created
    except (IntegrityError, RuntimeError, OSError, TypeError, ValueError):
        db.rollback()
        raise


def main() -> None:
    configured_passwords = get_settings().demo_account_passwords_json
    if configured_passwords is None or not configured_passwords.get_secret_value():
        raise RuntimeError(
            "Set DEMO_ACCOUNT_PASSWORDS_JSON in the private environment before seeding."
        )
    try:
        passwords = json.loads(configured_passwords.get_secret_value())
    except json.JSONDecodeError as error:
        raise ValueError(
            "DEMO_ACCOUNT_PASSWORDS_JSON must be a JSON object keyed by U001-U007."
        ) from error
    if not isinstance(passwords, dict):
        raise ValueError(
            "DEMO_ACCOUNT_PASSWORDS_JSON must be a JSON object keyed by U001-U007."
        )
    db = SessionLocal()
    try:
        accounts = seed_demo_accounts(db, passwords)
        print(f"Demo accounts available: {len(accounts)}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
