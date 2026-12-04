"""Tests for SQLAlchemy models, relationships, session cleanup, and DB config."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.logging import redact_sensitive_text
from app.database.base import Base
from app.database.models import CallRecord, Caller, Conversation, User
from app.database.session import dispose_engine, get_db, get_engine
from app.main import create_app


@pytest.fixture(autouse=True)
def reset_db_and_settings() -> Iterator[None]:
    """Reset settings cache and lazy database engine around each test."""
    dispose_engine()
    get_settings.cache_clear()
    yield
    dispose_engine()
    get_settings.cache_clear()


@pytest.fixture
def sqlite_session() -> Iterator[Session]:
    """Provide an isolated SQLite in-memory session with FK enforcement enabled."""
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_conn: object, _record: object) -> None:
        cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_database_configuration_and_credential_safety(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify NIRA_DATABASE_URL driver normalization and secret masking."""
    monkeypatch.setenv("NIRA_DATABASE_URL", "postgresql://user:s3cr3t@localhost:5432/nira")
    settings = get_settings()

    assert settings.database_url is not None
    assert "s3cr3t" not in repr(settings)
    assert settings.get_sqlalchemy_database_url() == (
        "postgresql+psycopg://user:s3cr3t@localhost:5432/nira"
    )

    monkeypatch.setenv("NIRA_DATABASE_URL", "   ")
    get_settings.cache_clear()
    blank_settings = get_settings()
    assert blank_settings.database_url is None
    assert blank_settings.get_sqlalchemy_database_url() is None

    redacted = redact_sensitive_text("Failed connecting to postgresql+psycopg://user:s3cr3t@localhost/nira")
    assert "s3cr3t" not in redacted
    assert "[REDACTED]" in redacted


def test_app_starts_without_database_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify FastAPI app initializes without PostgreSQL when NIRA_DATABASE_URL is unset."""
    monkeypatch.delenv("NIRA_DATABASE_URL", raising=False)
    application = create_app()
    assert application.title

    with pytest.raises(RuntimeError, match="NIRA_DATABASE_URL"):
        get_engine()


def test_model_schema_primary_keys_and_foreign_keys() -> None:
    """Verify tables, UUID primary keys, foreign keys, and unique indexes."""
    tables = Base.metadata.tables
    assert {"users", "callers", "call_records", "conversations"}.issubset(tables.keys())

    for table_name in ("users", "callers", "call_records", "conversations"):
        pk_cols = [col.name for col in tables[table_name].primary_key.columns]
        assert pk_cols == ["id"]

    call_record_fks = list(tables["call_records"].foreign_keys)
    assert len(call_record_fks) == 1
    assert call_record_fks[0].column.table.name == "callers"
    assert call_record_fks[0].column.name == "id"

    conversation_fks = list(tables["conversations"].foreign_keys)
    assert len(conversation_fks) == 1
    assert conversation_fks[0].column.table.name == "call_records"
    assert conversation_fks[0].column.name == "id"


def test_user_and_caller_uniqueness_constraints(sqlite_session: Session) -> None:
    """Verify email and phone_number uniqueness and UUID assignment."""
    user = User(name="Alice", email="alice@example.com")
    sqlite_session.add(user)
    sqlite_session.commit()
    assert isinstance(user.id, uuid.UUID)
    assert user.created_at is not None
    assert user.updated_at is not None

    duplicate_user = User(name="Alice Clone", email="alice@example.com")
    sqlite_session.add(duplicate_user)
    with pytest.raises(IntegrityError):
        sqlite_session.commit()
    sqlite_session.rollback()

    caller = Caller(name="Bob", phone_number="+15550001111", notes="VIP")
    sqlite_session.add(caller)
    sqlite_session.commit()

    duplicate_caller = Caller(phone_number="+15550001111")
    sqlite_session.add(duplicate_caller)
    with pytest.raises(IntegrityError):
        sqlite_session.commit()
    sqlite_session.rollback()


def test_caller_call_record_conversation_relationships(sqlite_session: Session) -> None:
    """Verify 1-to-many Caller->CallRecord and 1-to-1 CallRecord->Conversation."""
    caller = Caller(name="Jane Doe", phone_number="+15551234567")
    started = datetime.now(UTC)
    call_record = CallRecord(
        caller=caller,
        call_type="inbound",
        call_status="completed",
        started_at=started,
        ended_at=started,
        duration_seconds=45,
    )
    conversation = Conversation(
        call_record=call_record,
        transcript="Hello, this is NIRA.",
        summary="Caller checked status.",
    )

    sqlite_session.add(caller)
    sqlite_session.commit()
    sqlite_session.refresh(caller)

    assert len(caller.call_records) == 1
    assert caller.call_records[0].id == call_record.id
    assert call_record.caller_id == caller.id
    assert call_record.conversation is not None
    assert call_record.conversation.id == conversation.id
    assert conversation.call_record_id == call_record.id

    # Deleting caller cascades to call_records and conversations
    sqlite_session.delete(caller)
    sqlite_session.commit()
    assert sqlite_session.query(CallRecord).count() == 0
    assert sqlite_session.query(Conversation).count() == 0


def test_get_db_dependency_closes_session_on_success_and_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify get_db yields a working Session and always closes it."""
    db_file = tmp_path / "session_test.db"
    monkeypatch.setenv("NIRA_DATABASE_URL", f"sqlite:///{db_file.as_posix()}")

    closed_calls = 0
    original_close = Session.close

    def tracked_close(self: Session) -> None:
        nonlocal closed_calls
        closed_calls += 1
        original_close(self)

    monkeypatch.setattr(Session, "close", tracked_close)

    gen = get_db()
    session = next(gen)
    assert isinstance(session, Session)
    with pytest.raises(StopIteration):
        next(gen)
    assert closed_calls == 1

    gen_err = get_db()
    _ = next(gen_err)
    with pytest.raises(ValueError, match="boom"):
        gen_err.throw(ValueError("boom"))
    assert closed_calls == 2


def test_alembic_initial_migration_upgrade_and_downgrade(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify initial Alembic migration creates and drops all expected tables."""
    backend_dir = Path(__file__).resolve().parents[1]
    db_file = tmp_path / "alembic_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("NIRA_DATABASE_URL", db_url)

    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    command.upgrade(alembic_cfg, "head")
    engine = create_engine(db_url)
    try:
        table_names = set(inspect(engine).get_table_names())
        assert {"users", "callers", "call_records", "conversations", "alembic_version"}.issubset(
            table_names
        )
    finally:
        engine.dispose()

    command.downgrade(alembic_cfg, "base")
    engine = create_engine(db_url)
    try:
        table_names = set(inspect(engine).get_table_names())
        assert not {"users", "callers", "call_records", "conversations"} & table_names
    finally:
        engine.dispose()

