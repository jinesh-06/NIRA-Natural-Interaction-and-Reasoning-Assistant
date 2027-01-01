"""Pydantic request and response schemas for the Chat API."""

from datetime import UTC, datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.database.models.chat_message import ChatMessageRole


def _ensure_utc(value: datetime) -> datetime:
    """Normalize naive datetimes (e.g. from SQLite) to UTC-aware datetimes."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class ChatSessionCreateRequest(BaseModel):
    """Request payload for creating a new chat session."""

    title: str | None = Field(
        default=None,
        max_length=200,
        description="Optional human-readable title for the conversation session.",
    )


class ChatSessionResponse(BaseModel):
    """Response payload representing a persisted chat session."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="Unique UUID identifier of the session.")
    title: str = Field(..., description="Conversation session title.")
    created_at: datetime = Field(..., description="UTC ISO-8601 creation timestamp.")
    updated_at: datetime = Field(..., description="UTC ISO-8601 last update timestamp.")

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def normalize_timestamps_utc(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class ChatMessageCreateRequest(BaseModel):
    """Request payload for sending a user message in a chat session."""

    content: str = Field(
        ...,
        min_length=1,
        description="Text content of the user message.",
    )
    model: str | None = Field(
        default=None,
        max_length=120,
        description="Optional AI model override.",
    )


class ChatMessageResponse(BaseModel):
    """Response payload representing a persisted chat message."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="Unique UUID identifier of the message.")
    session_id: uuid.UUID = Field(..., description="Parent chat session UUID.")
    role: ChatMessageRole = Field(..., description="Message role (system, user, assistant).")
    content: str = Field(..., description="Message text content.")
    created_at: datetime = Field(..., description="UTC ISO-8601 creation timestamp.")

    @field_validator("created_at", mode="after")
    @classmethod
    def normalize_created_at_utc(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class ChatTurnResponse(BaseModel):
    """Response payload returned after processing a user message turn."""

    session: ChatSessionResponse = Field(..., description="Updated chat session metadata.")
    user_message: ChatMessageResponse = Field(..., description="Persisted user message.")
    assistant_message: ChatMessageResponse = Field(
        ..., description="Persisted assistant response message."
    )
    provider: str = Field(..., description="AI provider identifier used for generation.")
    model: str = Field(..., description="AI model identifier used for generation.")
    latency_ms: float | None = Field(
        default=None, description="AI provider inference latency in milliseconds."
    )
