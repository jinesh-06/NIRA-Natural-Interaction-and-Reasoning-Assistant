"""Tests for PostgreSQL/SQLAlchemy-backed persistent singleton assistant state."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.assistant_state import (
    AssistantStatusValue,
    DatabaseAssistantStateStore,
)
from app.core.config import get_settings
from app.database.models import (
    ASSISTANT_STATE_SINGLETON_ID,
    AssistantStateRecord,
)
from app.database.session import dispose_engine
from app.main import create_app


@pytest.fixture(autouse=True)
def reset_runtime_state() -> Iterator[None]:
    """Reset settings cache and lazy database engine around each test."""
    dispose_engine()
    get_settings.cache_clear()
    yield
    dispose_engine()
    get_settings.cache_clear()


@pytest.fixture
def isolated_db_url(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> str:
    """Create an isolated temp SQLite DB upgraded to Alembic head."""
    backend_dir = Path(__file__).resolve().parents[1]
    db_file = tmp_path / "assistant_state_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("NIRA_DATABASE_URL", db_url)

    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    command.upgrade(alembic_cfg, "1a705e7119c8")
    return db_url


def test_alembic_assistant_state_upgrade_and_downgrade(
    isolated_db_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify migration 1a705e7119c8 creates and drops assistant_state cleanly."""
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    engine = create_engine(isolated_db_url)
    try:
        with engine.connect() as conn:
            current_rev = MigrationContext.configure(conn).get_current_revision()
            tables = set(inspect(conn).get_table_names())
        assert current_rev == "1a705e7119c8"
        assert "assistant_state" in tables
    finally:
        engine.dispose()

    monkeypatch.setenv("NIRA_DATABASE_URL", isolated_db_url)
    command.downgrade(alembic_cfg, "-1")

    engine = create_engine(isolated_db_url)
    try:
        with engine.connect() as conn:
            current_rev = MigrationContext.configure(conn).get_current_revision()
            tables = set(inspect(conn).get_table_names())
        assert current_rev == "c95f000b8d90"
        assert "assistant_state" not in tables
        assert {"users", "callers", "call_records", "conversations"}.issubset(tables)
    finally:
        engine.dispose()


def test_singleton_constraint_prevents_multiple_records(isolated_db_url: str) -> None:
    """Verify DB check constraint rejects creating a second singleton row (id != 1)."""
    engine = create_engine(isolated_db_url)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    session = factory()
    try:
        session.add(AssistantStateRecord(id=ASSISTANT_STATE_SINGLETON_ID, is_active=False))
        session.commit()

        session.add(AssistantStateRecord(id=2, is_active=True))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
    finally:
        session.close()
        engine.dispose()


def test_db_store_transitions_idempotency_and_persistence(isolated_db_url: str) -> None:
    """Verify activate/deactivate, idempotent updated_at stability, and persistence."""
    engine = create_engine(isolated_db_url)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    try:
        with factory() as session:
            store = DatabaseAssistantStateStore(session)
            initial = store.get_status()
            assert initial.is_active is False
            assert initial.status == AssistantStatusValue.INACTIVE
            assert initial.updated_at.tzinfo == UTC
            assert initial.changed is False

            # Repeated deactivation keeps timestamp unchanged
            repeated_inactive = store.deactivate()
            assert repeated_inactive.is_active is False
            assert repeated_inactive.changed is False
            assert repeated_inactive.updated_at == initial.updated_at

            # Activate transitions state and updates timestamp
            activated = store.activate()
            assert activated.is_active is True
            assert activated.status == AssistantStatusValue.ACTIVE
            assert activated.changed is True
            assert activated.updated_at >= initial.updated_at

            # Repeated activation keeps timestamp unchanged
            repeated_active = store.activate()
            assert repeated_active.is_active is True
            assert repeated_active.changed is False
            assert repeated_active.updated_at == activated.updated_at

        # Fresh session and store instance see persisted active state
        with factory() as fresh_session:
            fresh_store = DatabaseAssistantStateStore(fresh_session)
            persisted = fresh_store.get_status()
            assert persisted.is_active is True
            assert persisted.updated_at == activated.updated_at

            deactivated = fresh_store.deactivate()
            assert deactivated.is_active is False
            assert deactivated.status == AssistantStatusValue.INACTIVE
            assert deactivated.changed is True
            assert deactivated.updated_at >= activated.updated_at

        with factory() as verify_session:
            row_count = verify_session.execute(
                text("SELECT COUNT(*) FROM assistant_state")
            ).scalar_one()
            assert row_count == 1
    finally:
        engine.dispose()


def test_db_store_rolls_back_on_commit_error(
    isolated_db_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify transaction rollback is invoked if commit raises an exception."""
    engine = create_engine(isolated_db_url)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    rollback_called = 0
    original_rollback = Session.rollback

    def tracked_rollback(self: Session) -> None:
        nonlocal rollback_called
        rollback_called += 1
        original_rollback(self)

    def failing_commit(self: Session) -> None:
        raise RuntimeError("simulated commit failure")

    try:
        with factory() as seed_session:
            DatabaseAssistantStateStore(seed_session).get_status()

        with factory() as session:
            monkeypatch.setattr(Session, "rollback", tracked_rollback)
            monkeypatch.setattr(Session, "commit", failing_commit)

            with pytest.raises(RuntimeError, match="simulated commit failure"):
                DatabaseAssistantStateStore(session).activate()

        assert rollback_called >= 1
    finally:
        engine.dispose()


def test_api_persists_state_across_fresh_app_instances_and_closes_sessions(
    isolated_db_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify FastAPI routes persist state across app restarts and close DB sessions."""
    closed_calls = 0
    original_close = Session.close

    def tracked_close(self: Session) -> None:
        nonlocal closed_calls
        closed_calls += 1
        original_close(self)

    monkeypatch.setattr(Session, "close", tracked_close)

    # First app instance activates assistant
    with TestClient(create_app()) as client_one:
        init_res = client_one.get("/api/v1/assistant/status")
        assert init_res.status_code == 200
        assert init_res.json()["is_active"] is False

        act_res = client_one.post("/api/v1/assistant/activate")
        assert act_res.status_code == 200
        activated_payload = act_res.json()
        assert activated_payload["is_active"] is True
        assert activated_payload["status"] == "active"
        assert activated_payload["message"] == "NIRA assistant is active"
        datetime.fromisoformat(activated_payload["updated_at"])

    # Second fresh app instance reads persisted active state
    with TestClient(create_app()) as client_two:
        status_res = client_two.get("/api/v1/assistant/status")
        assert status_res.status_code == 200
        assert status_res.json() == activated_payload

        deact_res = client_two.post("/api/v1/assistant/deactivate")
        assert deact_res.status_code == 200
        assert deact_res.json()["is_active"] is False
        assert deact_res.json()["status"] == "inactive"
        assert deact_res.json()["message"] == "NIRA assistant is inactive"

    assert closed_calls == 4
