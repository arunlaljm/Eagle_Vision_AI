from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.errors import ApplicationError
from app.models.transaction import Transaction
from app.models.user import User
from app.services.customer_ecosystem_service import ensure_simulated_customers
from app.services.transaction_service import create_transfer


HISTORICAL_TRANSFERS_PER_SENDER = 15
AMOUNTS = (
    Decimal("250.00"),
    Decimal("480.00"),
    Decimal("725.00"),
    Decimal("980.00"),
    Decimal("1250.00"),
    Decimal("1750.00"),
)


def bootstrap_demo_history(db: Session) -> dict[str, int]:
    accounts, accounts_created = ensure_simulated_customers(db)
    users = {
        account.id: db.get(User, account.user_id)
        for account in accounts
    }
    transfers_created = 0
    transfers_existing = 0
    now = datetime.now(timezone.utc)
    sequence_start = 0

    for sender_index, sender_account in enumerate(accounts):
        sender = users[sender_account.id]
        if sender is None:
            raise ApplicationError(
                503,
                "DEMO_ACCOUNT_UNAVAILABLE",
                "A demo customer account is unavailable."
            )

        existing_count = db.query(Transaction).filter(
            Transaction.sender_account_id == sender_account.id,
            Transaction.source == "DEMO_BOOTSTRAP",
            Transaction.status == "COMPLETED"
        ).count()
        transfers_existing += existing_count

        for transfer_index in range(HISTORICAL_TRANSFERS_PER_SENDER):
            receiver_account = accounts[(sender_index + 1 + (transfer_index % 5)) % len(accounts)]
            if receiver_account.id == sender_account.id:
                receiver_account = accounts[(sender_index + 1) % len(accounts)]

            amount = AMOUNTS[(sender_index + transfer_index) % len(AMOUNTS)]
            idempotency_key = (
                f"bootstrap-v1:{sender_account.account_number}:{transfer_index + 1}"
            )
            if db.query(Transaction).filter(
                Transaction.sender_user_id == sender.id,
                Transaction.idempotency_key == idempotency_key
            ).first():
                transfers_existing += 1
                continue
            historical_created_at = now - timedelta(
                days=75,
                minutes=sequence_start * 37
            )
            sequence_start += 1
            try:
                create_transfer(
                    db=db,
                    sender=sender,
                    receiver_account_number=receiver_account.account_number,
                    amount=amount,
                    idempotency_key=idempotency_key,
                    source="DEMO_BOOTSTRAP",
                    synthetic_scenario="NORMAL",
                    bootstrap=True,
                    historical_created_at=historical_created_at,
                    historical_step=sequence_start
                )
                transfers_created += 1
            except ApplicationError as error:
                if error.code == "IDEMPOTENCY_KEY_REUSED":
                    transfers_existing += 1
                    continue
                raise

    db.commit()
    remaining = db.query(Transaction).filter(
        Transaction.source == "DEMO_BOOTSTRAP",
        Transaction.status == "COMPLETED"
    ).count()
    return {
        "accounts_created": accounts_created,
        "historical_transfers_created": transfers_created,
        "historical_transfers_existing": transfers_existing,
        "historical_transfers_total": remaining,
    }


def main() -> None:
    from app.database.database import SessionLocal

    db = SessionLocal()
    try:
        result = bootstrap_demo_history(db)
        print(
            "Demo history bootstrap: "
            f"{result['historical_transfers_created']} created, "
            f"{result['historical_transfers_total']} completed "
            "bootstrap transfers in the production database."
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
