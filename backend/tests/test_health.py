"""Tests for the health check endpoint."""

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app

client = TestClient(app)


def test_health_check_returns_ok() -> None:
    """GET /health returns 200 and non-sensitive application metadata."""
    settings = get_settings()
    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["app"] == settings.app_name
    assert payload["version"] == settings.app_version
    assert payload["environment"] == settings.environment
    assert "database_url" not in payload
    assert "ai_api_key" not in payload
    assert "telephony_auth_token" not in payload
