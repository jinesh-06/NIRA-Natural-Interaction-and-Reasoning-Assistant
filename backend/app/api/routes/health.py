"""Health check endpoint."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import get_settings

router = APIRouter(tags=["health"])


class HealthStatus(BaseModel):
    """Response payload for service health checks."""

    status: str
    app: str
    version: str
    environment: str


@router.get("/health", response_model=HealthStatus, summary="Health check")
def health_check() -> HealthStatus:
    """Return basic service liveness and configuration metadata."""
    settings = get_settings()
    return HealthStatus(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )

