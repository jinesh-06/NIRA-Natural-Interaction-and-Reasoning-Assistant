"""Standardized API error response schemas."""

from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    """Structured error body returned in API error responses."""

    code: str
    message: str
    details: list[dict[str, Any]] | dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    """Consistent top-level envelope for all API error responses."""

    error: ErrorDetail

