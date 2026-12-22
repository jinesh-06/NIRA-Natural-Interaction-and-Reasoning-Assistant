"""Tests for custom application exceptions and global exception handlers."""

import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.exceptions import BadRequestException, NotFoundException
from app.main import create_app


class _SamplePayload(BaseModel):
    caller_name: str
    retry_count: int


def _build_test_app() -> FastAPI:
    """Create a fresh app instance with test-only routes for exception verification."""
    test_app = create_app()

    @test_app.get("/_test/not-found")
    def raise_not_found() -> None:
        raise NotFoundException(
            "Caller profile not found.",
            details={"caller_id": "caller-42"},
        )

    @test_app.get("/_test/bad-request")
    def raise_bad_request() -> None:
        raise BadRequestException("Missing required call reference.")

    @test_app.post("/_test/validate")
    def validate_body(payload: _SamplePayload) -> dict[str, object]:
        return {"caller_name": payload.caller_name, "retry_count": payload.retry_count}

    @test_app.get("/_test/crash")
    def raise_unexpected() -> None:
        raise RuntimeError("internal_database_pointer_0xdeadbeef")

    return test_app


def test_custom_application_exceptions_return_consistent_json() -> None:
    """Verify custom NiraException subclasses return structured JSON error responses."""
    client = TestClient(_build_test_app())

    not_found_res = client.get("/_test/not-found")
    assert not_found_res.status_code == 404
    assert not_found_res.json() == {
        "error": {
            "code": "NOT_FOUND",
            "message": "Caller profile not found.",
            "details": {"caller_id": "caller-42"},
        }
    }

    bad_request_res = client.get("/_test/bad-request")
    assert bad_request_res.status_code == 400
    assert bad_request_res.json() == {
        "error": {
            "code": "BAD_REQUEST",
            "message": "Missing required call reference.",
            "details": None,
        }
    }


def test_request_validation_error_returns_consistent_json() -> None:
    """Verify invalid request bodies produce a structured 422 JSON error payload."""
    client = TestClient(_build_test_app())

    response = client.post(
        "/_test/validate",
        json={"caller_name": "NIRA", "retry_count": "not-an-integer"},
    )

    assert response.status_code == 422
    payload = response.json()
    assert payload["error"]["code"] == "VALIDATION_ERROR"
    assert payload["error"]["message"] == "Request validation failed."
    assert isinstance(payload["error"]["details"], list)
    assert len(payload["error"]["details"]) == 1
    assert payload["error"]["details"][0]["loc"] == ["body", "retry_count"]
    assert "type" in payload["error"]["details"][0]
    assert "message" in payload["error"]["details"][0]


def test_unexpected_exception_logs_stack_trace_and_hides_internals(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify unhandled exceptions return safe 500 JSON and log full traceback server-side."""
    client = TestClient(_build_test_app(), raise_server_exceptions=False)

    with caplog.at_level(logging.ERROR, logger="nira.exceptions"):
        response = client.get("/_test/crash")

    assert response.status_code == 500
    assert response.json() == {
        "error": {
            "code": "INTERNAL_SERVER_ERROR",
            "message": "An unexpected internal server error occurred.",
            "details": None,
        }
    }
    assert "internal_database_pointer_0xdeadbeef" not in response.text
    assert "Traceback" not in response.text

    error_records = [r for r in caplog.records if r.name == "nira.exceptions"]
    assert len(error_records) == 1
    assert error_records[0].exc_info is not None
    assert "RuntimeError" in caplog.text


def test_unknown_route_returns_consistent_http_error_json() -> None:
    """Verify standard HTTP 404 responses use the unified error envelope."""
    client = TestClient(_build_test_app())

    response = client.get("/_test/does-not-exist")
    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "HTTP_ERROR",
            "message": "Not Found",
            "details": None,
        }
    }


def test_health_endpoint_preserved_with_exception_handlers() -> None:
    """Verify existing /health endpoint continues to return 200 OK."""
    with TestClient(_build_test_app()) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"

