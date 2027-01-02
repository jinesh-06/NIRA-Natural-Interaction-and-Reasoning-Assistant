"""Pydantic request and response schemas for the Personal Memory API."""

from datetime import UTC, datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.database.models.user_memory import MemoryCategory


def _ensure_utc(value: datetime) -> datetime:
    """Normalize naive datetimes (e.g. from SQLite) to UTC-aware datetimes."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class UserMemoryUpsertRequest(BaseModel):
    """Request payload for creating or updating an explicit personal memory."""

    memory_key: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Short normalized identifier for the fact (e.g. name, location).",
    )
    memory_value: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Fact value to remember for the current user.",
    )
    category: MemoryCategory = Field(
        default=MemoryCategory.OTHER,
        description="Category describing the memory.",
    )
    source_session_id: uuid.UUID | None = Field(
        default=None,
        description="Optional originating chat session UUID.",
    )


class UserMemoryResponse(BaseModel):
    """Response payload representing a persisted user-scoped memory."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="Unique UUID identifier of the memory.")
    user_id: str = Field(..., description="Scoped user identifier owning this memory.")
    memory_key: str = Field(..., description="Short identifier for the fact.")
    memory_value: str = Field(..., description="Stored memory value.")
    category: MemoryCategory = Field(..., description="Memory category.")
    source_session_id: uuid.UUID | None = Field(
        default=None,
        description="Optional originating chat session UUID.",
    )
    created_at: datetime = Field(..., description="UTC ISO-8601 creation timestamp.")
    updated_at: datetime = Field(..., description="UTC ISO-8601 last update timestamp.")

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def normalize_timestamps_utc(cls, value: datetime) -> datetime:
        return _ensure_utc(value)
