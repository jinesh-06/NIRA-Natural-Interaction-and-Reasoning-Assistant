"""Tests for persistent cross-session personal memory, extraction, isolation, and API."""

from collections.abc import Iterator, Sequence
from pathlib import Path
import uuid

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.assistant_state import InMemoryAssistantState, get_assistant_state
from app.core.config import get_settings
from app.database.models import ChatSession, UserMemory
from app.database.session import dispose_engine, get_db
from app.main import create_app
from app.services.ai.base import AIMessage, AIResponse, AIRole
from app.services.ai.factory import get_ai_provider
from app.services.memory_service import extract_facts


class FakeAIProvider:
    """In-memory AIProvider stub capturing system prompts and messages."""

    def __init__(self, reply: str = "Got it.") -> None:
        self.reply = reply
        self.calls: list[list[AIMessage]] = []

    async def generate(
        self,
        messages: Sequence[AIMessage],
        *,
        model: str | None = None,
    ) -> AIResponse:
        self.calls.append(list(messages))
        return AIResponse(
            content=self.reply,
            model=model or "qwen2.5:1.5b",
            provider="fake",
            latency_ms=5.0,
        )

    async def aclose(self) -> None:
        return None


@pytest.fixture(autouse=True)
def isolate_runtime(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Isolate tests from developer backend/.env database configuration."""
    dispose_engine()
    get_settings.cache_clear()
    monkeypatch.setenv("NIRA_DATABASE_URL", "")
    yield
    dispose_engine()
    get_settings.cache_clear()


@pytest.fixture
def memory_test_context(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[tuple[FastAPI, sessionmaker[Session], FakeAIProvider]]:
    """Build an isolated FastAPI app backed by SQLite migrated to Alembic head."""
    backend_dir = Path(__file__).resolve().parents[1]
    db_file = tmp_path / "memory_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("NIRA_DATABASE_URL", db_url)

    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(db_url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _enable_fks(dbapi_conn: object, _record: object) -> None:
        cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    def _override_get_db() -> Iterator[Session]:
        db = factory()
        try:
            yield db
        finally:
            db.close()

    state = InMemoryAssistantState(initial_active=True)
    provider = FakeAIProvider()

    app = create_app()
    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_assistant_state] = lambda: state
    app.dependency_overrides[get_ai_provider] = lambda: provider

    try:
        yield app, factory, provider
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_alembic_user_memories_migration_upgrade_and_downgrade(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify user_memories migration creates table, indexes, and cleanly downgrades."""
    backend_dir = Path(__file__).resolve().parents[1]
    db_file = tmp_path / "memory_migration.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("NIRA_DATABASE_URL", db_url)

    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(db_url)
    try:
        inspector = inspect(engine)
        assert "user_memories" in inspector.get_table_names()
        index_names = {idx["name"] for idx in inspector.get_indexes("user_memories")}
        assert "ix_user_memories_user_id" in index_names
        assert "ix_user_memories_category" in index_names
        assert "ix_user_memories_user_id_updated_at" in index_names
        assert "ix_user_memories_source_session_id" in index_names

        # Verify unique constraint on (user_id, memory_key)
        factory = sessionmaker(bind=engine)
        with factory() as db:
            db.add(UserMemory(user_id="u1", memory_key="name", memory_value="Alex", category="personal"))
            db.commit()
            db.add(UserMemory(user_id="u1", memory_key="name", memory_value="Bob", category="personal"))
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()
    finally:
        engine.dispose()

    command.downgrade(alembic_cfg, "528fd8952e04")
    engine = create_engine(db_url)
    try:
        assert "user_memories" not in inspect(engine).get_table_names()
    finally:
        engine.dispose()

    command.upgrade(alembic_cfg, "head")


def test_deterministic_extraction_filters_and_sensitive_rejection() -> None:
    """Verify high-precision extraction and rejection of questions, quotes, and secrets."""
    extracted = {f.memory_key: (f.memory_value, f.category.value) for f in extract_facts(
        "My name is Alex. I live in Chennai. I am a software developer. "
        "My favourite programming language is Python. I prefer short answers."
    )}
    assert extracted["name"] == ("Alex", "personal")
    assert extracted["location"] == ("Chennai", "location")
    assert extracted["occupation"] == ("software developer", "work")
    assert extracted["favorite_programming_language"] == ("Python", "preference")
    assert extracted["answer_style"] == ("short answers", "preference")

    # Questions, hypotheticals, quotes, and unrelated statements must not save facts
    assert extract_facts("What is my name?") == []
    assert extract_facts("For example, my name is FakePerson.") == []
    assert extract_facts("Imagine I say my name is Imaginary.") == []
    assert extract_facts('Someone said "my name is Quoted".') == []
    assert extract_facts("27 times 34 equals 918.") == []

    # Sensitive data must never be extracted
    assert extract_facts("My password is supersecretpassword.") == []
    assert extract_facts("My api_key is sk-1234567890abcdefghijklmnop.") == []
    assert extract_facts("My credit card number is 4111 1111 1111 1111.") == []


def test_cross_session_memory_save_retrieve_update_delete_and_prompt_injection(
    memory_test_context: tuple[FastAPI, sessionmaker[Session], FakeAIProvider],
) -> None:
    """Verify full Chat A -> Chat B memory flow, update, delete, and prompt injection."""
    app, factory, provider = memory_test_context
    headers = {"X-NIRA-User-ID": "user-alex"}

    with TestClient(app) as client:
        # Chat A: user shares name
        session_a = client.post("/api/v1/chat/sessions", json={"title": "Chat A"}).json()["id"]
        provider.reply = "Nice to meet you, Alex!"
        turn_a = client.post(
            f"/api/v1/chat/sessions/{session_a}/messages",
            json={"content": "My name is Alex."},
            headers=headers,
        )
        assert turn_a.status_code == 201

        # Verify saved memory via GET /api/v1/memories
        memories_res = client.get("/api/v1/memories", headers=headers)
        assert memories_res.status_code == 200
        memories = memories_res.json()
        assert len(memories) == 1
        assert memories[0]["memory_key"] == "name"
        assert memories[0]["memory_value"] == "Alex"
        assert memories[0]["category"] == "personal"
        assert memories[0]["source_session_id"] == session_a
        name_memory_id = memories[0]["id"]

        # Chat B (new session): name is injected into system prompt, Chat A history is NOT
        session_b = client.post("/api/v1/chat/sessions", json={"title": "Chat B"}).json()["id"]
        provider.reply = "Your name is Alex."
        turn_b = client.post(
            f"/api/v1/chat/sessions/{session_b}/messages",
            json={"content": "What is my name?"},
            headers=headers,
        )
        assert turn_b.status_code == 201
        prompt_b = provider.calls[-1]
        assert prompt_b[0].role == AIRole.SYSTEM
        assert "Relevant information about the current user:" in prompt_b[0].content
        assert "- Name: Alex" in prompt_b[0].content
        assert "Do not invent additional personal facts." in prompt_b[0].content
        # Session history stays strictly session-specific
        assert [(str(m.role), m.content) for m in prompt_b[1:]] == [
            ("user", "What is my name?"),
        ]

        # Update name in conversation -> updates existing row (no duplicate)
        turn_b2 = client.post(
            f"/api/v1/chat/sessions/{session_b}/messages",
            json={"content": "My name is John now."},
            headers=headers,
        )
        assert turn_b2.status_code == 201
        after_update = client.get("/api/v1/memories", headers=headers).json()
        assert len(after_update) == 1
        assert after_update[0]["id"] == name_memory_id
        assert after_update[0]["memory_value"] == "John"

        # Deleting the originating chat session preserves memory (source_session_id -> NULL)
        with factory() as db:
            chat_b_row = db.get(ChatSession, uuid.UUID(session_b))
            assert chat_b_row is not None
            db.delete(chat_b_row)
            db.commit()
        after_session_delete = client.get("/api/v1/memories", headers=headers).json()
        assert len(after_session_delete) == 1
        assert after_session_delete[0]["source_session_id"] is None

        # Delete memory -> no longer injected into subsequent prompts
        del_res = client.delete(f"/api/v1/memories/{name_memory_id}", headers=headers)
        assert del_res.status_code == 204
        assert client.get("/api/v1/memories", headers=headers).json() == []

        session_c = client.post("/api/v1/chat/sessions", json={"title": "Chat C"}).json()["id"]
        client.post(
            f"/api/v1/chat/sessions/{session_c}/messages",
            json={"content": "What is my name?"},
            headers=headers,
        )
        prompt_c = provider.calls[-1]
        assert "Relevant information about the current user:" not in prompt_c[0].content
        assert "John" not in prompt_c[0].content


def test_user_isolation_and_explicit_memory_api_validation(
    memory_test_context: tuple[FastAPI, sessionmaker[Session], FakeAIProvider],
) -> None:
    """Verify strict per-user isolation and sensitive/invalid input rejection."""
    app, _, provider = memory_test_context
    user_a = {"X-NIRA-User-ID": "user-a"}
    user_b = {"X-NIRA-User-ID": "user-b"}

    with TestClient(app) as client:
        # User A explicitly creates a memory
        created = client.post(
            "/api/v1/memories",
            json={"memory_key": "name", "memory_value": "Alice", "category": "personal"},
            headers=user_a,
        )
        assert created.status_code == 201
        memory_a_id = created.json()["id"]

        # User B sees NO memories from User A
        assert client.get("/api/v1/memories", headers=user_b).json() == []

        # User B cannot delete User A's memory
        forbidden_del = client.delete(f"/api/v1/memories/{memory_a_id}", headers=user_b)
        assert forbidden_del.status_code == 404
        assert forbidden_del.json()["error"]["code"] == "MEMORY_NOT_FOUND"

        # User B's chat prompt does NOT receive User A's memory
        session_b = client.post("/api/v1/chat/sessions", json={"title": "B"}).json()["id"]
        client.post(
            f"/api/v1/chat/sessions/{session_b}/messages",
            json={"content": "What is my name?"},
            headers=user_b,
        )
        assert "Alice" not in provider.calls[-1][0].content

        # Sensitive explicit memory is rejected with 400
        sensitive_res = client.post(
            "/api/v1/memories",
            json={"memory_key": "api_key", "memory_value": "sk-1234567890abcdefghijklmnop"},
            headers=user_a,
        )
        assert sensitive_res.status_code == 400
        assert sensitive_res.json()["error"]["code"] == "SENSITIVE_MEMORY_REJECTED"

        # Invalid user ID header format is rejected with 400
        bad_user_res = client.get("/api/v1/memories", headers={"X-NIRA-User-ID": "bad user/id!"})
        assert bad_user_res.status_code == 400
        assert bad_user_res.json()["error"]["code"] == "INVALID_USER_ID"
