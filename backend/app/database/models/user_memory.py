"""UserMemory database model for persistent cross-session personal facts."""

from enum import StrEnum
import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class MemoryCategory(StrEnum):
    """Allowed categories for persisted personal memories."""

    PERSONAL = "personal"
    PREFERENCE = "preference"
    WORK = "work"
    LOCATION = "location"
    OTHER = "other"


VALID_MEMORY_CATEGORIES: tuple[str, ...] = tuple(cat.value for cat in MemoryCategory)
_CATEGORY_CHECK_SQL = "category IN ('personal', 'preference', 'work', 'location', 'other')"


class UserMemory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """User-scoped long-term memory entry shared across chat sessions."""

    __tablename__ = "user_memories"
    __table_args__ = (
        UniqueConstraint("user_id", "memory_key", name="user_id_memory_key"),
        CheckConstraint(_CATEGORY_CHECK_SQL, name="valid_category"),
        Index("ix_user_memories_user_id_updated_at", "user_id", "updated_at"),
    )

    user_id: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        index=True,
    )
    memory_key: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    memory_value: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    category: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=MemoryCategory.OTHER.value,
        server_default=MemoryCategory.OTHER.value,
        index=True,
    )
    source_session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    @validates("category")
    def validate_category(self, _key: str, value: str | MemoryCategory) -> str:
        """Validate memory category against allowed values before persistence."""
        normalized = (
            value.value if isinstance(value, MemoryCategory) else str(value).strip().lower()
        )
        if normalized not in VALID_MEMORY_CATEGORIES:
            allowed = ", ".join(VALID_MEMORY_CATEGORIES)
            raise ValueError(
                f"Invalid memory category '{value}'. Expected one of: {allowed}."
            )
        return normalized

    @validates("memory_key")
    def validate_memory_key(self, _key: str, value: str) -> str:
        """Normalize memory_key to trimmed lowercase snake-like text."""
        normalized = str(value).strip().lower()
        if not normalized:
            raise ValueError("memory_key cannot be empty.")
        return normalized

    @validates("user_id")
    def validate_user_id(self, _key: str, value: str) -> str:
        """Ensure user_id is non-empty."""
        normalized = str(value).strip()
        if not normalized:
            raise ValueError("user_id cannot be empty.")
        return normalized
