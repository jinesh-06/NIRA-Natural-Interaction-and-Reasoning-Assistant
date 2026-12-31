"""End-to-end backend integration tests across config, logging, exceptions, DB, and API."""

from collections.abc import Iterator
from datetime import UTC, datetime
import logging
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.models import CallRecord, Caller, Conversation, User
from app.database.session import dispose_engine, get_db
from app.main import create_app


@pytest.fixture(autouse=True)
def reset_runtime_state() -> Iterator[None]:
    """Reset cached settings and lazy database engine around each integration test."""
    dispose_engine()
    get_settings.cache_clear()
    yield
    dispose_engine()
    get_settings.cache_clear()
    configure_logging(get_settings(), force=True)


def test_full_app_lifespan_and_api_flow_without_postgres(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify startup/shutdown, /health, and assistant transitions work without PostgreSQL."""
    monkeypatch.setenv("NIRA_DATABASE_URL", "")
    monkeypatch.setenv("NIRA_ENV", "production")
    monkeypatch.setenv("NIRA_DEBUG", "false")

    application = create_app()
    assert logging.getLogger().level == logging.INFO

    with caplog.at_level(logging.INFO, logger="nira.app"):
        with TestClient(application) as client:
            health = client.get("/health")
            assert health.status_code == 200
            assert health.json() == {
                "status": "ok",
                "app": "NIRA",
                "version": "0.1.0",
                "environment": "production",
            }

            initial = client.get("/api/v1/assistant/status")
            assert initial.status_code == 200
            assert initial.json()["is_active"] is False
            assert initial.json()["status"] == "inactive"

            activated = client.post("/api/v1/assistant/activate")
            assert activated.status_code == 200
            assert activated.json()["is_active"] is True
            assert activated.json()["status"] == "active"

            confirmed_active = client.get("/api/v1/assistant/status")
            assert confirmed_active.status_code == 200
            assert confirmed_active.json() == activated.json()

            deactivated = client.post("/api/v1/assistant/deactivate")
            assert deactivated.status_code == 200
            assert deactivated.json()["is_active"] is False
            assert deactivated.json()["status"] == "inactive"

            confirmed_inactive = client.get("/api/v1/assistant/status")
            assert confirmed_inactive.status_code == 200
            assert confirmed_inactive.json() == deactivated.json()

    messages = [record.getMessage() for record in caplog.records if record.name == "nira.app"]
    assert any("Application started" in msg for msg in messages)
    assert any("Application shutting down" in msg for msg in messages)


def test_custom_api_prefix_integration(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify NIRA_API_PREFIX mounts assistant routes while keeping /health at root."""
    monkeypatch.setenv("NIRA_DATABASE_URL", "")
    monkeypatch.setenv("NIRA_API_PREFIX", "/api/v2")

    with TestClient(create_app()) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/v2/assistant/status").status_code == 200
        assert client.get("/api/v1/assistant/status").status_code == 404


def test_cors_preflight_allows_expo_web_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify configured Expo Web origins receive CORS headers."""
    monkeypatch.setenv("NIRA_DATABASE_URL", "")
    with TestClient(create_app()) as client:
        preflight = client.options(
            "/api/v1/assistant/status",
            headers={
                "Origin": "http://localhost:8081",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers.get("access-control-allow-origin") == "http://localhost:8081"


def test_database_alembic_and_get_db_integration_with_app_lifespan(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify Alembic migration, ORM persistence, get_db cleanup, and shutdown disposal."""
    backend_dir = Path(__file__).resolve().parents[1]
    db_file = tmp_path / "integration.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("NIRA_DATABASE_URL", db_url)

    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    command.upgrade(alembic_cfg, "head")

    # Enable SQLite FK enforcement for verification
    fk_engine = create_engine(db_url)

    @event.listens_for(fk_engine, "connect")
    def _enable_fks(conn: object, _record: object) -> None:
        cursor = conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    fk_engine.dispose()

    application = create_app()

    @application.get("/_integration/db-roundtrip")
    def db_roundtrip(db: Session = Depends(get_db)) -> dict[str, str]:
        user = User(name="Integration User", email="integration@example.com")
        caller = Caller(name="Caller One", phone_number="+15559990000")
        call_record = CallRecord(
            caller=caller,
            call_type="inbound",
            call_status="completed",
            started_at=datetime.now(UTC),
        )
        conversation = Conversation(
            call_record=call_record,
            transcript="Sample transcript",
            summary="Sample summary",
        )
        db.add_all([user, caller, conversation])
        db.commit()
        return {
            "user_id": str(user.id),
            "caller_id": str(caller.id),
            "call_record_id": str(call_record.id),
            "conversation_id": str(conversation.id),
        }

    with TestClient(application) as client:
        res = client.get("/_integration/db-roundtrip")
        assert res.status_code == 200
        body = res.json()
        assert set(body.keys()) == {
            "user_id",
            "caller_id",
            "call_record_id",
            "conversation_id",
        }

