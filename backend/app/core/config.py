"""Application configuration settings loaded from environment variables."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE_PATH = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    """Centralized runtime configuration for the NIRA backend."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE_PATH,
        env_file_encoding="utf-8",
        env_prefix="NIRA_",
        case_sensitive=False,
        populate_by_name=True,
        extra="ignore",
    )

    # Application
    app_name: str = "NIRA"
    app_version: str = "0.1.0"
    environment: str = Field(
        default="development",
        validation_alias=AliasChoices("NIRA_ENV", "NIRA_ENVIRONMENT"),
    )
    debug: bool = False
    log_level: str | None = None
    api_prefix: str = "/api/v1"
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:8081",
            "http://127.0.0.1:8081",
            "http://localhost:19006",
            "http://127.0.0.1:19006",
        ]
    )

    # Database
    database_url: SecretStr | None = None
    db_echo: bool = False
    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)
    db_pool_pre_ping: bool = True

    # AI Provider
    ai_provider: str | None = None
    ai_api_key: SecretStr | None = None
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:1.5b"
    ai_timeout_seconds: float = Field(default=60.0, gt=0)

    # Future integrations (optional; left unset until implemented)
    telephony_provider: str | None = None
    telephony_account_sid: str | None = None
    telephony_auth_token: SecretStr | None = None

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_empty_database_url(cls, value: object) -> object:
        """Treat blank NIRA_DATABASE_URL strings as unset."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    def get_sqlalchemy_database_url(self) -> str | None:
        """Return a SQLAlchemy-compatible database URL using the psycopg driver."""
        if self.database_url is None:
            return None
        raw_url = self.database_url.get_secret_value().strip()
        if not raw_url:
            return None
        if raw_url.startswith("postgres://"):
            return f"postgresql+psycopg://{raw_url.removeprefix('postgres://')}"
        if raw_url.startswith("postgresql://"):
            return f"postgresql+psycopg://{raw_url.removeprefix('postgresql://')}"
        return raw_url

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        """Accept comma-separated strings or JSON arrays for NIRA_CORS_ORIGINS."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                return json.loads(stripped)
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    @field_validator("ollama_base_url")
    @classmethod
    def normalize_ollama_base_url(cls, value: str) -> str:
        """Strip whitespace and trailing slashes from the Ollama endpoint URL."""
        stripped = value.strip().rstrip("/")
        if not stripped:
            raise ValueError("NIRA_OLLAMA_BASE_URL cannot be empty.")
        return stripped

    @field_validator("api_prefix")
    @classmethod
    def normalize_api_prefix(cls, value: str) -> str:
        """Ensure non-empty API prefixes start with '/' and omit trailing slashes."""
        stripped = value.strip()
        if not stripped or stripped == "/":
            return ""
        return f"/{stripped.strip('/')}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached singleton Settings instance."""
    return Settings()
