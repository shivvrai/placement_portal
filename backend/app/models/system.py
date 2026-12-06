"""
SQLAlchemy ORM models — Intelligence & System domain.
Tables: audit_logs, used_reset_tokens
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import String, DateTime, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from app.core.db_types import UUIDType, JSONB


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUIDType, ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    entity_type: Mapped[str | None] = mapped_column(String(50))
    entity_id: Mapped[str | None] = mapped_column(String(50))
    details = mapped_column(JSONB, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class UsedResetToken(Base):
    __tablename__ = "used_reset_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUIDType, ForeignKey("users.id"), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SystemSetting(Base):
    """Persistent platform configuration singleton stored in system_settings."""
    __tablename__ = "system_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    config = mapped_column(JSONB, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class ContentUpvote(Base):
    """One row per (user, content) so a user can upvote a given item only once.

    Previously upvote endpoints just incremented a counter, so one user (or, for
    interview experiences, even an anonymous caller) could inflate counts without limit.
    """
    __tablename__ = "content_upvotes"
    __table_args__ = (
        UniqueConstraint("user_id", "content_type", "content_id", name="uq_content_upvote"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUIDType, ForeignKey("users.id"), index=True, nullable=False)
    content_type: Mapped[str] = mapped_column(String(40), nullable=False)
    content_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


async def register_upvote(db, user_id, content_type: str, content_id,
                          conflict_detail: str = "You have already upvoted this item") -> None:
    """Record a once-per-user action (upvote, anonymous survey submission...).

    Raises HTTP 409 if this user already performed it on this item. Only the fact that the
    user acted is stored, never what they submitted, so anonymous surveys stay anonymous.
    """
    from fastapi import HTTPException
    from sqlalchemy import select
    existing = await db.execute(
        select(ContentUpvote.id).where(
            ContentUpvote.user_id == user_id,
            ContentUpvote.content_type == content_type,
            ContentUpvote.content_id == str(content_id),
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail=conflict_detail)
    db.add(ContentUpvote(user_id=user_id, content_type=content_type, content_id=str(content_id)))
    await db.flush()
