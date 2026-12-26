from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    hash_password,
    validate_password_strength,
    verify_password
)
from app.database.database import SessionLocal
from app.models.audit_log import AuditLog
from app.models.user import User


MASTER_ADMIN_USERNAME = "admin#1"
MASTER_ADMIN_EMAIL = "master-admin@eagle-vision.example.com"
LEGACY_MASTER_ADMIN_EMAIL = "master-admin@eagle-vision.invalid"


def bootstrap_master_admin(db: Session, password: str) -> User:
    validate_password_strength(password)
    admin = db.query(User).filter(
        User.username == MASTER_ADMIN_USERNAME
    ).first()
    if admin is not None:
        if admin.role != "ADMIN":
            raise RuntimeError(
                "The configured master-admin username belongs to a non-admin user."
            )
        if not verify_password(password, admin.password_hash):
            admin.password_hash = hash_password(password)
            db.add(AuditLog(
                actor_user_id=admin.id,
                action="MASTER_ADMIN_PASSWORD_ROTATED",
                entity_type="User",
                entity_id=admin.id,
                details={"username": admin.username}
            ))
        if not admin.is_master_admin:
            admin.is_master_admin = True
            db.add(AuditLog(
                actor_user_id=admin.id,
                action="MASTER_ADMIN_PRIVILEGE_BOOTSTRAPPED",
                entity_type="User",
                entity_id=admin.id,
                details={"username": admin.username}
            ))
        if admin.email == LEGACY_MASTER_ADMIN_EMAIL:
            admin.email = MASTER_ADMIN_EMAIL
            db.add(AuditLog(
                actor_user_id=admin.id,
                action="MASTER_ADMIN_EMAIL_MIGRATED",
                entity_type="User",
                entity_id=admin.id,
                details={"username": admin.username}
            ))
        db.commit()
        db.refresh(admin)
        return admin

    admin = User(
        username=MASTER_ADMIN_USERNAME,
        email=MASTER_ADMIN_EMAIL,
        password_hash=hash_password(password),
        role="ADMIN",
        is_active=True,
        is_master_admin=True
    )
    db.add(admin)
    db.flush()
    db.add(AuditLog(
        actor_user_id=admin.id,
        action="MASTER_ADMIN_BOOTSTRAPPED",
        entity_type="User",
        entity_id=admin.id,
        details={"username": admin.username}
    ))
    db.commit()
    db.refresh(admin)
    return admin


def main() -> None:
    configured_password = get_settings().master_admin_password
    if configured_password is None or not configured_password.get_secret_value():
        raise RuntimeError(
            "Set MASTER_ADMIN_PASSWORD in the private environment before bootstrapping."
        )
    db = SessionLocal()
    try:
        admin = bootstrap_master_admin(db, configured_password.get_secret_value())
        print(f"Master administrator provisioned: {admin.username}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
