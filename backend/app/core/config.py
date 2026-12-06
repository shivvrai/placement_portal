"""
CCIP Backend Configuration.

Loads settings from environment variables with sensible defaults for development.
"""

from functools import lru_cache
import json
from pathlib import Path
from typing import List, Union
from pydantic import field_validator
from pydantic_settings import BaseSettings
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
ENV_FILE = BACKEND_DIR / ".env"
DEFAULT_DB_FILE = BACKEND_DIR / "ccip_dev.db"


def normalize_async_database_url(raw_url: str) -> str:
    """Normalize Postgres URLs for SQLAlchemy + asyncpg compatibility."""
    if not raw_url or raw_url.startswith("sqlite"):
        return raw_url

    url = make_url(raw_url)
    if url.drivername in (
        "postgres",
        "postgresql",
        "postgresql+psycopg2",
        "postgresql+psycopg",
    ):
        url = url.set(drivername="postgresql+asyncpg")

    if url.drivername == "postgresql+asyncpg" and url.query:
        query = dict(url.query)
        # asyncpg.connect() expects `ssl`, not libpq's `sslmode` or `channel_binding`.
        sslmode = query.pop("sslmode", None)
        query.pop("channel_binding", None)
        if sslmode and "ssl" not in query:
            query["ssl"] = sslmode
        url = url.set(query=query)

    return url.render_as_string(hide_password=False)


class Settings(BaseSettings):
    # Application
    APP_NAME: str = "CCIP - Campus Career & Curriculum Intelligence Platform"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    # Database (defaults to absolute path of ccip_dev.db in backend directory)
    DATABASE_URL: str = f"sqlite+aiosqlite:///{DEFAULT_DB_FILE.as_posix()}"
    DATABASE_ECHO: bool = False
    AUTO_SEED: bool = True
    # Demo data uses passwords published in the README. It is only seeded when DEBUG=true,
    # or when ALLOW_DEMO_SEED=true is set explicitly (e.g. for a demo-day deployment).
    ALLOW_DEMO_SEED: bool = False
    # Creates the first administrator on startup if no user with this email exists.
    BOOTSTRAP_ADMIN_EMAIL: str = ""
    BOOTSTRAP_ADMIN_PASSWORD: str = ""

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        if isinstance(value, str):
            return normalize_async_database_url(value)
        return value

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Auth / JWT
    SECRET_KEY: str = "dev-secret-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Registration invite codes (override in production!)
    STAFF_INVITE_CODE: str = "CCIP-STAFF-2026"
    RECRUITER_INVITE_CODE: str = "RECRUIT2024"

    # Executes student-submitted code on the API host. Only enable inside an isolated sandbox.
    # Unset => follows DEBUG (on for local development, off for DEBUG=false deployments).
    ENABLE_CODE_EXECUTION: bool | None = None

    @property
    def demo_mode(self) -> bool:
        return self.DEBUG or self.ALLOW_DEMO_SEED

    @property
    def code_execution_enabled(self) -> bool:
        return self.DEBUG if self.ENABLE_CODE_EXECUTION is None else bool(self.ENABLE_CODE_EXECUTION)

    # UMS Integration Mode
    UMS_MODE: str = "mock"  # "mock" | "api" | "etl"

    # LLM / AI (Basic models & features)
    LLM_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = ""

    # File Storage
    UPLOAD_DIR: str = str((BACKEND_DIR / "uploads").as_posix())
    MAX_RESUME_SIZE_MB: int = 10

    # CORS / Frontend deployment
    FRONTEND_URL: str = ""
    CORS_ORIGINS: Union[List[str], str] = [
        "https://placement-portal-chi-six.vercel.app",
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]
    # Local development + this project's Vercel frontend. Custom frontends go in FRONTEND_URL / CORS_ORIGINS.
    # Wildcard *.vercel.app is intentionally NOT allowed so third-party Vercel sites cannot call the API.
    CORS_ORIGIN_REGEX: str = (
        r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
        r"|^https://placement-portal-chi-six\.vercel\.app$"
    )

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: Union[List[str], str]) -> List[str]:
        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                return [item.strip().rstrip("/") for item in json.loads(raw) if item.strip()]
            return [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]
        return [str(item).strip().rstrip("/") for item in value if str(item).strip()]

    @property
    def allowed_cors_origins(self) -> List[str]:
        origins = list(self.CORS_ORIGINS) if isinstance(self.CORS_ORIGINS, list) else []
        if self.FRONTEND_URL:
            frontend = self.FRONTEND_URL.strip().rstrip("/")
            if frontend and frontend not in origins:
                origins.append(frontend)
        return origins

    model_config = {
        "env_file": str(ENV_FILE),
        "env_file_encoding": "utf-8",
        "case_sensitive": True,
        "extra": "ignore",
    }


_INSECURE_SECRET_KEYS = {
    "dev-secret-key-change-in-production",
    "dev_secret_key_change_in_production_32bytesmin",
    "CHANGE_ME_GENERATE_A_STRONG_SECRET_KEY",
}


@lru_cache()
def get_settings() -> Settings:
    s = Settings()
    if not s.DEBUG and (s.SECRET_KEY in _INSECURE_SECRET_KEYS or len(s.SECRET_KEY) < 32):
        # Anyone who knows a published default key can forge JWTs for any user/role.
        raise RuntimeError(
            "SECRET_KEY is missing, a published default, or shorter than 32 characters. "
            "Set a strong random SECRET_KEY when DEBUG=false."
        )
    return s
