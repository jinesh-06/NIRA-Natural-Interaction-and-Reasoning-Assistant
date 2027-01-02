"""Tests for ChatSession and ChatMessage SQLAlchemy models and Alembic migration."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
import uuid

import pytest
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.models import (
    ChatMessage,
    ChatMessageRole,
    ChatSession,
    DEFAULT_CHAT_SESSION_TITLE,
)
from app.database.session import dispose_engine


@pytest.fixture(autouse=True)
def isolate_runtime_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Isolate tests from developer backend/.env database configuration."""
    dispose_engine()
    get_settings.cache_clear()
    monkeypatch.setenv("NIRA_DATABASE_URL", "")
    yield
    dispose_engine()
    get_settings.cache_clear()


@pytest.fixture
def chat_db_url(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> str:
    """Create an isolated temporary SQLite database upgraded to Alembic head."""
    backend_dir = Path(__file__).resolve().parents[1]
    db_file = tmp_path / "chat_models_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("NIRA_DATABASE_URL", db_url)

    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    command.upgrade(alembic_cfg, "head")
    return db_url


@pytest.fixture
def chat_session_factory(chat_db_url: str) -> Iterator[sessionmaker[Session]]:
    """Provide a SQLite sessionmaker with foreign key enforcement enabled."""
    engine = create_engine(chat_db_url)

    @event.listens_for(engine, "connect")
    def _enable_fks(dbapi_conn: object, _record: object) -> None:
        cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    try:
        yield factory
    finally:
        engine.dispose()


def test_alembic_chat_migration_upgrade_and_downgrade(
    chat_db_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify migration 528fd8952e04 creates and drops chat tables safely."""
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    monkeypatch.setenv("NIRA_DATABASE_URL", chat_db_url)

    engine = create_engine(chat_db_url)
    try:
        with engine.connect() as conn:
            rev = MigrationContext.configure(conn).get_current_revision()
            inspector = inspect(conn)
            tables = set(inspector.get_table_names())
            msg_indexes = {idx["name"] for idx in inspector.get_indexes("chat_messages")}
        assert rev == "a7c3f1d2e840"
        assert {"chat_sessions", "chat_messages"}.issubset(tables)
        assert {
            "ix_chat_messages_role",
            "ix_chat_messages_session_id",
            "ix_chat_messages_session_id_created_at",
        }.issubset(msg_indexes)
    finally:
        engine.dispose()

    command.downgrade(alembic_cfg, "1a705e7119c8")

    engine = create_engine(chat_db_url)
    try:
        with engine.connect() as conn:
            rev = MigrationContext.configure(conn).get_current_revision()
            tables = set(inspect(conn).get_table_names())
        assert rev == "1a705e7119c8"
        assert not {"chat_sessions", "chat_messages"} & tables
        assert {
            "users",
            "callers",
            "call_records",
            "conversations",
            "assistant_state",
        }.issubset(tables)
    finally:
        engine.dispose()


def test_chat_session_creation_defaults_and_timestamps(
    chat_session_factory: sessionmaker[Session],
) -> None:
    """Verify ChatSession assigns UUID PK, default/custom title, and timestamps."""
    with chat_session_factory() as db:
        default_session = ChatSession()
        custom_session = ChatSession(title="Morning briefing")
        db.add_all([default_session, custom_session])
        db.commit()

        assert isinstance(default_session.id, uuid.UUID)
        assert default_session.title == DEFAULT_CHAT_SESSION_TITLE
        assert default_session.created_at is not None
        assert default_session.updated_at is not None
        assert custom_session.title == "Morning briefing"


def test_multiple_messages_ordering_and_relationships(
    chat_session_factory: sessionmaker[Session],
) -> None:
    """Verify multiple roles/messages load in chronological order with bidirectional links."""
    base_time = datetime(2027, 1, 1, 10, 0, 0, tzinfo=UTC)
    with chat_session_factory() as db:
        chat_session = ChatSession(title="Planning chat")
        msg_assistant = ChatMessage(
            session=chat_session,
            role=ChatMessageRole.ASSISTANT,
            content="Hello! How can I help?",
            created_at=base_time + timedelta(seconds=2),
        )
        msg_system = ChatMessage(
            session=chat_session,
            role=ChatMessageRole.SYSTEM,
            content="You are NIRA.",
            created_at=base_time,
        )
        msg_user = ChatMessage(
            session=chat_session,
            role="user",
            content="Plan my day.",
            created_at=base_time + timedelta(seconds=1),
        )
        db.add(chat_session)
        db.commit()
        session_id = chat_session.id
        msg_ids = {msg_system.id, msg_user.id, msg_assistant.id}

    with chat_session_factory() as fresh_db:
        loaded = fresh_db.get(ChatSession, session_id)
        assert loaded is not None
        assert len(loaded.messages) == 3
        assert [m.role for m in loaded.messages] == ["system", "user", "assistant"]
        assert {m.id for m in loaded.messages} == msg_ids
        assert all(m.session.id == session_id for m in loaded.messages)


def test_invalid_role_rejected_at_app_and_db_layers(
    chat_session_factory: sessionmaker[Session],
) -> None:
    """Verify invalid roles fail both ORM validation and database CHECK constraint."""
    with chat_session_factory() as db:
        chat_session = ChatSession(title="Role check")
        db.add(chat_session)
        db.commit()

        with pytest.raises(ValueError, match="Invalid chat message role"):
            ChatMessage(session=chat_session, role="tool", content="Should fail")

        with pytest.raises(IntegrityError):
            db.execute(
                text(
                    "INSERT INTO chat_messages (id, session_id, role, content) "
                    "VALUES (:id, :session_id, :role, :content)"
                ),
                {
                    "id": uuid.uuid4().hex,
                    "session_id": chat_session.id.hex,
                    "role": "invalid_role",
                    "content": "Raw SQL invalid role",
                },
            )
            db.commit()
        db.rollback()


def test_deleting_chat_session_cascades_to_messages_only(
    chat_session_factory: sessionmaker[Session],
) -> None:
    """Verify deleting one ChatSession deletes its messages without affecting others."""
    with chat_session_factory() as db:
        session_a = ChatSession(title="Session A")
        session_b = ChatSession(title="Session B")
        db.add_all(
            [
                ChatMessage(session=session_a, role="user", content="A1"),
                ChatMessage(session=session_a, role="assistant", content="A2"),
                ChatMessage(session=session_b, role="user", content="B1"),
            ]
        )
        db.commit()
        session_b_id = session_b.id

        db.delete(session_a)
        db.commit()

    with chat_session_factory() as verify_db:
        assert verify_db.query(ChatSession).count() == 1
        remaining_messages = verify_db.query(ChatMessage).all()
        assert len(remaining_messages) == 1
        assert remaining_messages[0].session_id == session_b_id
        assert remaining_messages[0].content == "B1"
