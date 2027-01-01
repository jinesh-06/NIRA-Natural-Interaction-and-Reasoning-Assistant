"""ChatSession database model for persistent multi-turn conversations."""

from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.database.models.chat_message import ChatMessage

DEFAULT_CHAT_SESSION_TITLE = "New conversation"


class ChatSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persistent conversation session grouping ordered chat messages."""

    __tablename__ = "chat_sessions"

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        default=DEFAULT_CHAT_SESSION_TITLE,
        server_default=DEFAULT_CHAT_SESSION_TITLE,
    )

    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )
