"""Pydantic schemas for assistant ON/OFF control endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.assistant_state import AssistantStatusValue


class AssistantStatusResponse(BaseModel):
    """Response payload representing application-level assistant status."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "is_active": True,
                    "status": "active",
                    "message": "NIRA assistant is active",
                    "updated_at": "2026-12-04T15:42:20.123456Z",
                },
                {
                    "is_active": False,
                    "status": "inactive",
                    "message": "NIRA assistant is inactive",
                    "updated_at": "2026-12-04T15:42:20.123456Z",
                },
            ]
        }
    )

    is_active: bool = Field(
        ...,
        description="Whether the NIRA assistant is active at the application level.",
    )
    status: AssistantStatusValue = Field(
        ...,
        description="Human-readable assistant state ('active' or 'inactive').",
    )
    message: str = Field(
        ...,
        description="Status summary message for the current assistant state.",
    )
    updated_at: datetime = Field(
        ...,
        description="UTC ISO-8601 timestamp of initialization or last state transition.",
    )

