from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from jose import JWTError, jwt

from app.core.config import get_settings


_password_hasher = PasswordHasher()


def validate_password_strength(password: str) -> None:
    if not any(character.isalpha() for character in password):
        raise ValueError("Password must contain at least one letter.")
    if not any(character.isdigit() for character in password):
        raise ValueError("Password must contain at least one number.")
    if not any(not character.isalnum() for character in password):
        raise ValueError("Password must contain at least one special character.")


def hash_password(password: str) -> str:
    if not password or not password.strip():
        raise ValueError("Password cannot be empty.")
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (InvalidHashError, VerificationError, VerifyMismatchError):
        return False


def create_access_token(subject: str, role: str) -> str:
    settings = get_settings()
    if len(settings.jwt_secret_key) < 32:
        raise RuntimeError(
            "JWT_SECRET_KEY must be configured with at least 32 characters."
        )
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )
    return jwt.encode(
        {"sub": subject, "role": role, "exp": expires_at},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm
    )


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    if len(settings.jwt_secret_key) < 32:
        raise RuntimeError(
            "JWT_SECRET_KEY must be configured with at least 32 characters."
        )
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm]
        )
    except JWTError as error:
        raise ValueError("Invalid or expired access token.") from error
    if not isinstance(payload.get("sub"), str) or not payload["sub"]:
        raise ValueError("Access token has no valid subject.")
    return payload
