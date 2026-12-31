"""Tests for the Assistant ON/OFF control API and state isolation."""

from collections.abc import Iterator
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.core.assistant_state import (
    InMemoryAssistantState,
    get_assistant_state,
)
from app.core.config import get_settings
from app.core.exceptions import ExternalServiceException
from app.database.session import dispose_engine
from app.main import create_app


@pytest.fixture(autouse=True)
def isolate_from_dev_database(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keep in-memory assistant API unit tests isolated from backend/.env PostgreSQL."""
    dispose_engine()
    get_settings.cache_clear()
    monkeypatch.setenv("NIRA_DATABASE_URL", "")
    yield
    dispose_engine()
    get_settings.cache_clear()


def test_initial_assistant_state_is_inactive() -> None:
    """GET /api/v1/assistant/status starts inactive with a valid ISO-8601 timestamp."""
    client = TestClient(create_app())

    response = client.get("/api/v1/assistant/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["is_active"] is False
    assert payload["status"] == "inactive"
    assert payload["message"] == "NIRA assistant is inactive"
    datetime.fromisoformat(payload["updated_at"])


def test_activate_and_deactivate_assistant() -> None:
    """POST /activate and POST /deactivate transition state and update timestamps."""
    client = TestClient(create_app())

    initial = client.get("/api/v1/assistant/status").json()

    activate_res = client.post("/api/v1/assistant/activate")
    assert activate_res.status_code == 200
    activated = activate_res.json()
    assert activated["is_active"] is True
    assert activated["status"] == "active"
    assert activated["message"] == "NIRA assistant is active"
    assert datetime.fromisoformat(activated["updated_at"]) >= datetime.fromisoformat(
        initial["updated_at"]
    )

    status_after_activate = client.get("/api/v1/assistant/status")
    assert status_after_activate.status_code == 200
    assert status_after_activate.json() == activated

    deactivate_res = client.post("/api/v1/assistant/deactivate")
    assert deactivate_res.status_code == 200
    deactivated = deactivate_res.json()
    assert deactivated["is_active"] is False
    assert deactivated["status"] == "inactive"
    assert deactivated["message"] == "NIRA assistant is inactive"
    assert datetime.fromisoformat(deactivated["updated_at"]) >= datetime.fromisoformat(
        activated["updated_at"]
    )

    status_after_deactivate = client.get("/api/v1/assistant/status")
    assert status_after_deactivate.status_code == 200
    assert status_after_deactivate.json() == deactivated


def test_repeated_activation_is_idempotent() -> None:
    """Repeated POST /activate calls safely keep active state and timestamp."""
    client = TestClient(create_app())

    first = client.post("/api/v1/assistant/activate")
    second = client.post("/api/v1/assistant/activate")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["is_active"] is True
    assert second.json() == first.json()


def test_repeated_deactivation_is_idempotent() -> None:
    """Repeated POST /deactivate calls safely keep inactive state and timestamp."""
    client = TestClient(create_app())

    first = client.post("/api/v1/assistant/deactivate")
    second = client.post("/api/v1/assistant/deactivate")

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["is_active"] is False
    assert second.json() == first.json()


def test_state_isolation_between_separate_app_instances() -> None:
    """Activating assistant in one app instance does not mutate another app instance."""
    app_one = create_app()
    app_two = create_app()
    client_one = TestClient(app_one)
    client_two = TestClient(app_two)

    assert client_one.post("/api/v1/assistant/activate").json()["is_active"] is True
    assert client_one.get("/api/v1/assistant/status").json()["is_active"] is True

    app_two_status = client_two.get("/api/v1/assistant/status")
    assert app_two_status.status_code == 200
    assert app_two_status.json()["is_active"] is False


def test_dependency_override_and_health_endpoint_preserved() -> None:
    """Verify dependency injection override works and /health remains unaffected."""
    app = create_app()
    custom_state = InMemoryAssistantState(initial_active=True)
    app.dependency_overrides[get_assistant_state] = lambda: custom_state
    client = TestClient(app)

    status_res = client.get("/api/v1/assistant/status")
    assert status_res.status_code == 200
    assert status_res.json()["is_active"] is True

    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"


def test_assistant_endpoints_error_handling_compatibility() -> None:
    """Verify assistant routes honor global NiraException, HTTP, and 500 handlers."""
    app = create_app()
    client = TestClient(app, raise_server_exceptions=False)

    # Unsupported HTTP method uses unified HTTP_ERROR format
    method_res = client.get("/api/v1/assistant/activate")
    assert method_res.status_code == 405
    assert method_res.json()["error"]["code"] == "HTTP_ERROR"

    # Simulated application exception via dependency override
    def _raise_app_error() -> InMemoryAssistantState:
        raise ExternalServiceException("State backend unavailable.")

    app.dependency_overrides[get_assistant_state] = _raise_app_error
    app_err_res = client.get("/api/v1/assistant/status")
    assert app_err_res.status_code == 502
    assert app_err_res.json() == {
        "error": {
            "code": "EXTERNAL_SERVICE_ERROR",
            "message": "State backend unavailable.",
            "details": None,
        }
    }

    # Simulated unexpected exception via dependency override hides internals
    def _raise_unexpected() -> InMemoryAssistantState:
        raise RuntimeError("secret_internal_state_pointer")

    app.dependency_overrides[get_assistant_state] = _raise_unexpected
    crash_res = client.post("/api/v1/assistant/activate")
    assert crash_res.status_code == 500
    assert crash_res.json() == {
        "error": {
            "code": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected internal server error occurred.",
            "details": None,
        }
    }
    assert "secret_internal_state_pointer" not in crash_res.text

