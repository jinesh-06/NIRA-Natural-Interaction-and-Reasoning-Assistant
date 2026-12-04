"""Caller database model."""

from typing import TYPE_CHECKING

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.database.models.call_record import CallRecord


class Caller(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """External caller profile identified by phone number."""

    __tablename__ = "callers"

    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone_number: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        unique=True,
        index=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    call_records: Mapped[list["CallRecord"]] = relationship(
        back_populates="caller",
        cascade="all, delete-orphan",
    )

