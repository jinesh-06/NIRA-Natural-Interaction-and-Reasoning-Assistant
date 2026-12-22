"""Tests for centralized application settings and environment overrides."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app

NIRA_ENV_VARS = (
    "NIRA_APP_NAME",
    "NIRA_APP_VERSION",
    "NIRA_ENV",
    "NIRA_ENVIRONMENT",
    "NIRA_DEBUG",
    "NIRA_API_PREFIX",
    "NIRA_DATABASE_URL",
    "NIRA_AI_PROVIDER",
    "NIRA_AI_API_KEY",
    "NIRA_TELEPHONY_PROVIDER",
    "NIRA_TELEPHONY_ACCOUNT_SID",
    "NIRA_TELEPHONY_AUTH_TOKEN",
)


@pytest.fixture(autouse=True)
def clear_settings_cache() -> Iterator[None]:
    """Ensure settings cache is clean before and after each test."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_default_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify default settings when env vars and .env file are absent."""
    for var in NIRA_ENV_VARS:
        monkeypatch.delenv(var, raising=False)

    settings = Settings(_env_file=None)

    assert settings.app_name == "NIRA"
    assert settings.app_version == "0.1.0"
    assert settings.environment == "development"
    assert settings.debug is False
    assert settings.api_prefix == "/api/v1"
    assert settings.database_url is None
    assert settings.ai_provider is None
    assert settings.ai_api_key is None
    assert settings.telephony_provider is None
    assert settings.telephony_account_sid is None
    assert settings.telephony_auth_token is None


def test_environment_variable_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify environment variables override defaults and settings are cached."""
    monkeypatch.setenv("NIRA_APP_NAME", "NIRA Test")
    monkeypatch.setenv("NIRA_APP_VERSION", "0.2.0")
    monkeypatch.setenv("NIRA_ENV", "staging")
    monkeypatch.setenv("NIRA_DEBUG", "true")
    monkeypatch.setenv("NIRA_API_PREFIX", "/api/v2")
    monkeypatch.setenv("NIRA_AI_API_KEY", "super-secret-value")

    first = get_settings()
    second = get_settings()

    assert first is second
    assert first.app_name == "NIRA Test"
    assert first.app_version == "0.2.0"
    assert first.environment == "staging"
    assert first.debug is True
    assert first.api_prefix == "/api/v2"
    assert first.ai_api_key is not None
    assert "super-secret-value" not in repr(first)


def test_api_prefix_normalization(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify API prefix values are normalized consistently."""
    for var in NIRA_ENV_VARS:
        monkeypatch.delenv(var, raising=False)

    assert Settings(_env_file=None, api_prefix="api/v1/").api_prefix == "/api/v1"
    assert Settings(_env_file=None, api_prefix="/").api_prefix == ""
    assert Settings(_env_file=None, api_prefix="").api_prefix == ""


def test_cors_origins_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify NIRA_CORS_ORIGINS parses comma-separated strings and JSON arrays."""
    monkeypatch.setenv("NIRA_CORS_ORIGINS", "http://localhost:8081, http://localhost:3000")
    assert get_settings().cors_origins == [
        "http://localhost:8081",
        "http://localhost:3000",
    ]

    get_settings.cache_clear()
    monkeypatch.setenv("NIRA_CORS_ORIGINS", '["http://127.0.0.1:8081"]')
    assert get_settings().cors_origins == ["http://127.0.0.1:8081"]


def test_create_app_uses_centralized_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify FastAPI app and health endpoint reflect overridden settings."""
    monkeypatch.setenv("NIRA_APP_NAME", "NIRA Custom")
    monkeypatch.setenv("NIRA_APP_VERSION", "1.2.3")
    monkeypatch.setenv("NIRA_ENV", "production")
    monkeypatch.setenv("NIRA_DEBUG", "false")
    monkeypatch.setenv("NIRA_AI_API_KEY", "do-not-expose")

    application = create_app()
    assert application.title == "NIRA Custom"
    assert application.version == "1.2.3"
    assert application.debug is False

    client = TestClient(application)
    response = client.get("/health")
    assert response.status_code == 200

    payload = response.json()
    assert payload == {
        "status": "ok",
        "app": "NIRA Custom",
        "version": "1.2.3",
        "environment": "production",
    }
    assert "do-not-expose" not in response.text

