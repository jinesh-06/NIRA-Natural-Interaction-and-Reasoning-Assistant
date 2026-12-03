"""Application configuration settings."""

import os
from functools import lru_cache

from pydantic import BaseModel


class Settings(BaseModel):
    """Runtime settings loaded from environment variables."""

    app_name: str = os.getenv("NIRA_APP_NAME", "NIRA Backend")
    app_version: str = os.getenv("NIRA_APP_VERSION", "0.1.0")
    environment: str = os.getenv("NIRA_ENV", "development")
    debug: bool = os.getenv("NIRA_DEBUG", "false").lower() in {"1", "true", "yes"}
    api_prefix: str = os.getenv("NIRA_API_PREFIX", "")


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()

