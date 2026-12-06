"""
Async SQLAlchemy database engine and session management.
"""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from app.core.config import get_settings

settings = get_settings()
IS_SQLITE = settings.DATABASE_URL.startswith("sqlite")

# SQLite doesn't support pool_size / max_overflow
engine_kwargs = {"echo": settings.DATABASE_ECHO}
if not IS_SQLITE:
    engine_kwargs["pool_size"] = 5
    engine_kwargs["max_overflow"] = 10
    engine_kwargs["pool_pre_ping"] = True
    engine_kwargs["pool_recycle"] = 300
    engine_kwargs["connect_args"] = {"statement_cache_size": 0}
else:
    engine_kwargs["connect_args"] = {
        "check_same_thread": False,
        "timeout": 60.0,
    }

engine = create_async_engine(settings.DATABASE_URL, **engine_kwargs)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)
async_sessionmaker_db = AsyncSessionLocal

_db_ready_event: asyncio.Event | None = None


def set_db_ready_event(event: asyncio.Event | None) -> None:
    """Register the lifespan DB readiness event."""
    global _db_ready_event
    _db_ready_event = event


async def wait_for_db_ready(timeout: float = 45.0) -> None:
    """Wait briefly for background startup schema/seed init if running under lifespan."""
    if _db_ready_event is not None and not _db_ready_event.is_set():
        try:
            await asyncio.wait_for(_db_ready_event.wait(), timeout=timeout)
        except asyncio.TimeoutError:
            pass


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""
    pass


async def get_db() -> AsyncSession:
    """FastAPI dependency that yields a database session."""
    await wait_for_db_ready()
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
