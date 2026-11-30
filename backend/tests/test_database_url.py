"""Tests for async PostgreSQL DATABASE_URL normalization."""

from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings, normalize_async_database_url


def test_normalize_postgres_schemes_and_sslmode():
    url = normalize_async_database_url(
        "postgres://user:p%40ss@db.example.com:5432/appdb?sslmode=require"
    )
    assert url == "postgresql+asyncpg://user:p%40ss@db.example.com:5432/appdb?ssl=require"

    url2 = normalize_async_database_url(
        "postgresql://user:pass@db.example.com/appdb?sslmode=require&channel_binding=require"
    )
    assert url2 == "postgresql+asyncpg://user:pass@db.example.com/appdb?ssl=require"

    url3 = normalize_async_database_url(
        "postgresql+asyncpg://user:pass@db.example.com/appdb?sslmode=disable"
    )
    assert url3 == "postgresql+asyncpg://user:pass@db.example.com/appdb?ssl=disable"


def test_normalize_preserves_existing_ssl_and_sqlite():
    assert (
        normalize_async_database_url(
            "postgresql+asyncpg://user:pass@db.example.com/appdb?ssl=require&sslmode=prefer"
        )
        == "postgresql+asyncpg://user:pass@db.example.com/appdb?ssl=require"
    )
    sqlite_url = "sqlite+aiosqlite:///./ccip_dev.db"
    assert normalize_async_database_url(sqlite_url) == sqlite_url


def test_settings_strips_sslmode_for_asyncpg_engine():
    settings = Settings(
        DATABASE_URL="postgresql+asyncpg://user:pass@localhost:5432/db?sslmode=require"
    )
    engine = create_async_engine(settings.DATABASE_URL, connect_args={"statement_cache_size": 0})
    _, cparams = engine.dialect.create_connect_args(engine.url)
    assert "sslmode" not in cparams
    assert cparams["ssl"] == "require"
