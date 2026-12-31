"""AssistantStateRecord database model for persistent singleton assistant state."""

from sqlalchemy import Boolean, CheckConstraint, Integer, false
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin

ASSISTANT_STATE_SINGLETON_ID = 1


class AssistantStateRecord(TimestampMixin, Base):
    """Singleton row storing the persisted application-level assistant ON/OFF state."""

    __tablename__ = "assistant_state"
    __table_args__ = (
        CheckConstraint(
            f"id = {ASSISTANT_STATE_SINGLETON_ID}",
            name="singleton_row",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        default=ASSISTANT_STATE_SINGLETON_ID,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
