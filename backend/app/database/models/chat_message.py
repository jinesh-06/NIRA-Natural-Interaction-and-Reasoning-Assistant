"""ChatMessage database model for persisted conversation turns."""

from enum import StrEnum
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.database.models.chat_session import ChatSession


class ChatMessageRole(StrEnum):
    """Allowed roles for persisted chat messages."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


VALID_CHAT_MESSAGE_ROLES: tuple[str, ...] = tuple(role.value for role in ChatMessageRole)
_ROLE_CHECK_SQL = "role IN ('system', 'user', 'assistant')"


class ChatMessage(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Individual message belonging to a ChatSession."""

    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint(_ROLE_CHECK_SQL, name="valid_role"),
        Index("ix_chat_messages_session_id_created_at", "session_id", "created_at"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)

    session: Mapped["ChatSession"] = relationship(back_populates="messages")

    @validates("role")
    def validate_role(self, _key: str, value: str | ChatMessageRole) -> str:
        """Validate role against allowed chat message roles before persistence."""
        normalized = (
            value.value if isinstance(value, ChatMessageRole) else str(value).strip().lower()
        )
        if normalized not in VALID_CHAT_MESSAGE_ROLES:
            allowed = ", ".join(VALID_CHAT_MESSAGE_ROLES)
            raise ValueError(
                f"Invalid chat message role '{value}'. Expected one of: {allowed}."
            )
        return normalized
