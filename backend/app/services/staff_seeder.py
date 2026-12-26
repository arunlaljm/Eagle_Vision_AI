import json

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, validate_password_strength
from app.database.database import SessionLocal
from app.models.user import User


STAFF_ROLES = ("ADMIN", "INVESTIGATOR")


def seed_staff_accounts(
    db: Session,
    staff_accounts: dict[str, dict[str, str]]
) -> list[User]:
    if set(staff_accounts) != set(STAFF_ROLES):
        raise ValueError("Provide exactly one ADMIN and one INVESTIGATOR identity.")

    identities: dict[str, dict[str, str]] = {}
    for role in STAFF_ROLES:
        identity = staff_accounts[role]
        if not isinstance(identity, dict):
            raise ValueError(f"{role} identity must be an object.")
        if set(identity) != {"username", "email", "password"}:
            raise ValueError(
                f"{role} identity requires username, email, and password."
            )
        if not all(isinstance(value, str) and value.strip() for value in identity.values()):
            raise ValueError(f"{role} identity fields must be non-empty text.")
        if not 12 <= len(identity["password"]) <= 128:
            raise ValueError(f"{role} password must be 12-128 characters.")
        validate_password_strength(identity["password"])
        identities[role] = identity

    if (
        identities["ADMIN"]["username"] == identities["INVESTIGATOR"]["username"]
        or identities["ADMIN"]["email"].lower()
        == identities["INVESTIGATOR"]["email"].lower()
    ):
        raise ValueError("ADMIN and INVESTIGATOR identities must be unique.")

    users: list[User] = []
    try:
        for role, identity in identities.items():
            user = db.query(User).filter(
                (User.username == identity["username"])
                | (User.email == identity["email"].lower())
            ).first()
            if user is not None:
                if (
                    user.username != identity["username"]
                    or user.email != identity["email"].lower()
                    or user.role != role
                ):
                    raise RuntimeError(
                        f"Configured {role} identity conflicts with an existing user."
                    )
                users.append(user)
                continue
            user = User(
                username=identity["username"],
                email=identity["email"].lower(),
                password_hash=hash_password(identity["password"]),
                role=role
            )
            db.add(user)
            users.append(user)
        db.commit()
        for user in users:
            db.refresh(user)
        return users
    except (IntegrityError, RuntimeError, TypeError, ValueError):
        db.rollback()
        raise


def main() -> None:
    configured_staff = get_settings().staff_accounts_json
    if configured_staff is None or not configured_staff.get_secret_value():
        raise RuntimeError(
            "Set STAFF_ACCOUNTS_JSON in the private environment before provisioning staff."
        )
    try:
        staff_accounts = json.loads(configured_staff.get_secret_value())
    except json.JSONDecodeError as error:
        raise ValueError(
            "STAFF_ACCOUNTS_JSON must contain ADMIN and INVESTIGATOR objects."
        ) from error
    if not isinstance(staff_accounts, dict):
        raise ValueError(
            "STAFF_ACCOUNTS_JSON must contain ADMIN and INVESTIGATOR objects."
        )
    db = SessionLocal()
    try:
        users = seed_staff_accounts(db, staff_accounts)
        print(f"Staff accounts available: {len(users)}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
