"""CallRecord database model."""

from datetime import datetime
from typing import TYPE_CHECKING
import uuid

from sqlalchemy import DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, utc_now

if TYPE_CHECKING:
    from app.database.models.caller import Caller
    from app.database.models.conversation import Conversation


class CallRecord(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Metadata record for an individual call with a caller."""

    __tablename__ = "call_records"

    caller_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("callers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    call_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    call_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)

    caller: Mapped["Caller"] = relationship(back_populates="call_records")
    conversation: Mapped["Conversation | None"] = relationship(
        back_populates="call_record",
        uselist=False,
        cascade="all, delete-orphan",
    )

