"""Conversation database model."""

from typing import TYPE_CHECKING
import uuid

from sqlalchemy import ForeignKey, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.database.models.call_record import CallRecord


class Conversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Transcript and summary associated with a single CallRecord."""

    __tablename__ = "conversations"

    call_record_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("call_records.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    call_record: Mapped["CallRecord"] = relationship(back_populates="conversation")

