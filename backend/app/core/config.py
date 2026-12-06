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
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]
    CORS_ORIGIN_REGEX: str = (
        r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
        r"|^https://[a-zA-Z0-9-]+\.vercel\.app$"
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


@lru_cache()
def get_settings() -> Settings:
    return Settings()
