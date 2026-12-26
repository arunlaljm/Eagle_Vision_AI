from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    app_name: str = "EAGLE VISION AI"
    app_version: str = "1.0.0"
    database_url: str = (
        f"sqlite:///{(BACKEND_DIR / 'storage' / 'eagle_vision.db').as_posix()}"
    )
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    auto_create_schema: bool = True
    preload_fraud_models: bool = False
    paysim_data_path: Path = BACKEND_DIR.parent / "datasets" / "raw" / "paysim.csv"
    synthetic_balance_minimum: float = 0.0
    synthetic_balance_maximum: float = 10_000_000.0
    daily_transfer_limit: float = 500_000.0
    demo_account_passwords_json: SecretStr | None = None
    staff_accounts_json: SecretStr | None = None
    master_admin_password: SecretStr | None = None
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:4174",
        "http://127.0.0.1:4174"
    ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
