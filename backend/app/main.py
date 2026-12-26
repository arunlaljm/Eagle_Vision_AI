import asyncio
from contextlib import asynccontextmanager
import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.auth import router as auth_router
from app.api.accounts import router as accounts_router
from app.api.transactions import router as transactions_router
from app.api.investigations import router as investigations_router
from app.api.notifications import router as notifications_router
from app.api.admin import router as admin_router
from app.api.banking import router as banking_router
from app.api.events import router as events_router
from app.api.demo_scenarios import router as demo_scenarios_router
from app.api.simulation import router as simulation_router
from app.api.model_lifecycle import router as model_lifecycle_router
from app.core.config import get_settings
from app.core.errors import ApplicationError
from app.database.base import Base
from app.database.database import engine
import app.models


logger = logging.getLogger("eagle_vision")
settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.auto_create_schema:
        from alembic import command
        from alembic.config import Config

        alembic_config = Config(
            str(Path(__file__).resolve().parents[1] / "alembic.ini")
        )
        alembic_config.set_main_option("sqlalchemy.url", settings.database_url)
        command.upgrade(alembic_config, "head")
        Base.metadata.create_all(bind=engine)
        if settings.database_url.startswith("sqlite"):
            with engine.begin() as connection:
                columns = {
                    row[1]
                    for row in connection.execute(text("PRAGMA table_info(accounts)")).all()
                }
                if "reserved_balance" not in columns:
                    connection.execute(text(
                        "ALTER TABLE accounts ADD COLUMN reserved_balance NUMERIC(18, 2) NOT NULL DEFAULT 0.00"
                    ))
            with engine.begin() as connection:
                user_columns = {
                    row[1]
                    for row in connection.execute(text("PRAGMA table_info(users)")).all()
                }
                if "transaction_pin_hash" not in user_columns:
                    connection.execute(text(
                        "ALTER TABLE users ADD COLUMN transaction_pin_hash VARCHAR(255)"
                    ))
            with engine.begin() as connection:
                account_columns = {
                    row[1]
                    for row in connection.execute(text("PRAGMA table_info(accounts)")).all()
                }
                if "account_type" not in account_columns:
                    connection.execute(text(
                        "ALTER TABLE accounts ADD COLUMN account_type VARCHAR(32) NOT NULL DEFAULT 'VIRTUAL'"
                    ))
    if settings.preload_fraud_models:
        from app.services.transaction_ai_service import preload_transaction_models

        await asyncio.to_thread(preload_transaction_models)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Virtual banking, fraud monitoring, and investigation APIs.",
    lifespan=lifespan
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)
app.add_middleware(GZipMiddleware, minimum_size=1024)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "private, no-store"
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.exception_handler(ApplicationError)
async def application_error_handler(_request: Request, error: ApplicationError):
    return JSONResponse(
        status_code=error.status_code,
        content={
            "error": {
                "code": error.code,
                "message": error.message
            }
        }
    )


@app.get("/health", tags=["health"])
def health_check():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok", "service": settings.app_name}


api_router_prefix = "/api/v1"
app.include_router(auth_router, prefix=api_router_prefix)
app.include_router(accounts_router, prefix=api_router_prefix)
app.include_router(transactions_router, prefix=api_router_prefix)
app.include_router(investigations_router, prefix=api_router_prefix)
app.include_router(notifications_router, prefix=api_router_prefix)
app.include_router(admin_router, prefix=api_router_prefix)
app.include_router(banking_router, prefix=api_router_prefix)
app.include_router(events_router, prefix=api_router_prefix)
app.include_router(demo_scenarios_router, prefix=api_router_prefix)
app.include_router(simulation_router, prefix=api_router_prefix)
app.include_router(model_lifecycle_router, prefix=api_router_prefix)

vice_banks_dir = Path(__file__).resolve().parents[2] / "frontend" / "vice_banks"
eagle_vision_dir = Path(__file__).resolve().parents[2] / "frontend" / "eagle-vision"


@app.get("/eagle", include_in_schema=False)
def redirect_eagle_dashboard():
    return RedirectResponse(url="/eagle/", status_code=307)


app.mount(
    "/eagle",
    StaticFiles(directory=eagle_vision_dir, html=True),
    name="eagle-vision"
)
app.mount(
    "/",
    StaticFiles(directory=vice_banks_dir, html=True),
    name="vice-banks"
)

