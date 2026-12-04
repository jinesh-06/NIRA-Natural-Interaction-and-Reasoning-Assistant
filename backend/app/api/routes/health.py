"""Health check endpoint."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.config import Settings, get_settings

router = APIRouter(tags=["health"])


class HealthStatus(BaseModel):
    """Response payload for service health checks."""

    status: str
    app: str
    version: str
    environment: str


@router.get("/health", response_model=HealthStatus, summary="Health check")
def health_check(settings: Settings = Depends(get_settings)) -> HealthStatus:
    """Return basic service liveness and non-sensitive application metadata."""
    return HealthStatus(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )
