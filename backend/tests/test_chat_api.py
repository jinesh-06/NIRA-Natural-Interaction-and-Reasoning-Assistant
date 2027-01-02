"""API endpoint tests for /api/v1/chat/sessions and message turns."""

from collections.abc import Iterator, Sequence
from datetime import datetime
from pathlib import Path
import uuid

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.assistant_state import InMemoryAssistantState, get_assistant_state
from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableException
from app.database.models import DEFAULT_CHAT_SESSION_TITLE
from app.database.session import dispose_engine, get_db
from app.main import create_app
from app.services.ai.base import AIMessage, AIResponse
from app.services.ai.factory import get_ai_provider


class FakeAIProvider:
    """Stub AIProvider for isolated FastAPI endpoint tests."""

    def __init__(
        self,
        *,
        reply: str = "Hello from fake AI.",
        model: str = "qwen2.5:1.5b",
        provider: str = "fake",
        error: Exception | None = None,
    ) -> None:
        self.reply = reply
        self.model = model
        self.provider = provider
        self.error = error
        self.calls: list[list[AIMessage]] = []

    async def generate(
        self,
        messages: Sequence[AIMessage],
        *,
        model: str | None = None,
    ) -> AIResponse:
        self.calls.append(list(messages))
        if self.error is not None:
            raise self.error
        return AIResponse(
            content=self.reply,
            model=model or self.model,
            provider=self.provider,
            latency_ms=10.0,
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
def chat_test_context(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[tuple[FastAPI, InMemoryAssistantState, FakeAIProvider]]:
    """Build an isolated FastAPI app backed by temporary SQLite, state, and fake AI."""
    backend_dir = Path(__file__).resolve().parents[1]
    db_file = tmp_path / "chat_api_test.db"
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

    application = create_app()
    application.dependency_overrides[get_db] = _override_get_db
    application.dependency_overrides[get_assistant_state] = lambda: state
    application.dependency_overrides[get_ai_provider] = lambda: provider

    try:
        yield application, state, provider
    finally:
        application.dependency_overrides.clear()
        engine.dispose()


def test_create_list_and_get_chat_sessions(
    chat_test_context: tuple[FastAPI, InMemoryAssistantState, FakeAIProvider],
) -> None:
    """Verify POST/GET /api/v1/chat/sessions creation, pagination, and retrieval."""
    app, _, _ = chat_test_context
    with TestClient(app) as client:
        default_res = client.post("/api/v1/chat/sessions")
        assert default_res.status_code == 201
        default_session = default_res.json()
        uuid.UUID(default_session["id"])
        assert default_session["title"] == DEFAULT_CHAT_SESSION_TITLE
        datetime.fromisoformat(default_session["created_at"])
        datetime.fromisoformat(default_session["updated_at"])

        titled_res = client.post("/api/v1/chat/sessions", json={"title": "Project planning"})
        assert titled_res.status_code == 201
        titled_session = titled_res.json()
        assert titled_session["title"] == "Project planning"

        # Newest updated first + pagination
        list_res = client.get("/api/v1/chat/sessions?limit=1&offset=0")
        assert list_res.status_code == 200
        assert len(list_res.json()) == 1
        assert list_res.json()[0]["id"] == titled_session["id"]

        page_two = client.get("/api/v1/chat/sessions?limit=1&offset=1")
        assert page_two.status_code == 200
        assert len(page_two.json()) == 1
        assert page_two.json()[0]["id"] == default_session["id"]

        # Retrieve specific session
        get_res = client.get(f"/api/v1/chat/sessions/{titled_session['id']}")
        assert get_res.status_code == 200
        assert get_res.json() == titled_session

        # Missing session -> 404
        missing_res = client.get(f"/api/v1/chat/sessions/{uuid.uuid4()}")
        assert missing_res.status_code == 404
        assert missing_res.json()["error"]["code"] == "CHAT_SESSION_NOT_FOUND"

        # Invalid UUID -> 422
        invalid_res = client.get("/api/v1/chat/sessions/not-a-uuid")
        assert invalid_res.status_code == 422
        assert invalid_res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_send_and_retrieve_messages_chronologically(
    chat_test_context: tuple[FastAPI, InMemoryAssistantState, FakeAIProvider],
) -> None:
    """Verify POST/GET messages persist turns, serialize UTC timestamps, and respect limit."""
    app, _, provider = chat_test_context
    with TestClient(app) as client:
        session_id = client.post("/api/v1/chat/sessions", json={"title": "Chat"}).json()["id"]

        turn_one = client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"content": "First message"},
        )
        assert turn_one.status_code == 201
        payload = turn_one.json()
        assert payload["session"]["id"] == session_id
        assert payload["user_message"]["role"] == "user"
        assert payload["user_message"]["content"] == "First message"
        assert payload["assistant_message"]["role"] == "assistant"
        assert payload["assistant_message"]["content"] == "Hello from fake AI."
        assert payload["provider"] == "fake"
        assert payload["model"] == "qwen2.5:1.5b"
        datetime.fromisoformat(payload["user_message"]["created_at"])
        datetime.fromisoformat(payload["assistant_message"]["created_at"])

        provider.reply = "Second reply"
        turn_two = client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"content": "Second message"},
        )
        assert turn_two.status_code == 201

        all_messages = client.get(f"/api/v1/chat/sessions/{session_id}/messages")
        assert all_messages.status_code == 200
        items = all_messages.json()
        assert [m["role"] for m in items] == ["user", "assistant", "user", "assistant"]
        assert [m["content"] for m in items] == [
            "First message",
            "Hello from fake AI.",
            "Second message",
            "Second reply",
        ]

        bounded = client.get(f"/api/v1/chat/sessions/{session_id}/messages?limit=2")
        assert bounded.status_code == 200
        assert [m["content"] for m in bounded.json()] == ["Second message", "Second reply"]


def test_send_message_error_cases(
    chat_test_context: tuple[FastAPI, InMemoryAssistantState, FakeAIProvider],
) -> None:
    """Verify 409 inactive, 404 missing session, 400 empty, 422 missing field, and 503 AI failure."""
    app, state, provider = chat_test_context
    with TestClient(app) as client:
        session_id = client.post("/api/v1/chat/sessions").json()["id"]

        # Missing session on GET/POST messages
        missing_id = uuid.uuid4()
        assert client.get(f"/api/v1/chat/sessions/{missing_id}/messages").status_code == 404
        missing_post = client.post(
            f"/api/v1/chat/sessions/{missing_id}/messages",
            json={"content": "Hello"},
        )
        assert missing_post.status_code == 404
        assert missing_post.json()["error"]["code"] == "CHAT_SESSION_NOT_FOUND"

        # Whitespace-only content -> 400 EMPTY_MESSAGE
        empty_res = client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"content": "   "},
        )
        assert empty_res.status_code == 400
        assert empty_res.json()["error"]["code"] == "EMPTY_MESSAGE"

        # Missing content field -> 422 VALIDATION_ERROR
        missing_field_res = client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={},
        )
        assert missing_field_res.status_code == 422
        assert missing_field_res.json()["error"]["code"] == "VALIDATION_ERROR"

        # Inactive assistant -> 409 ASSISTANT_INACTIVE (no AI call, no persisted message)
        state.deactivate()
        inactive_res = client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"content": "Should fail while inactive"},
        )
        assert inactive_res.status_code == 409
        assert inactive_res.json()["error"]["code"] == "ASSISTANT_INACTIVE"
        assert provider.calls == []
        assert client.get(f"/api/v1/chat/sessions/{session_id}/messages").json() == []

        # AI provider unavailable -> 503 (user message persisted, no assistant reply, safe message)
        state.activate()
        provider.error = ServiceUnavailableException(
            "The AI assistant is currently unavailable.",
            error_code="AI_PROVIDER_UNAVAILABLE",
        )
        fail_res = client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"content": "Keep me for retry"},
        )
        assert fail_res.status_code == 503
        assert fail_res.json() == {
            "error": {
                "code": "AI_PROVIDER_UNAVAILABLE",
                "message": "The AI assistant is currently unavailable.",
                "details": None,
            }
        }
        assert "11434" not in fail_res.text

        messages = client.get(f"/api/v1/chat/sessions/{session_id}/messages").json()
        assert len(messages) == 1
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "Keep me for retry"


def test_restored_session_preserves_context_and_isolates_sessions(
    chat_test_context: tuple[FastAPI, InMemoryAssistantState, FakeAIProvider],
) -> None:
    """Verify reopening a session restores its AI context without cross-session leakage."""
    app, _, provider = chat_test_context
    with TestClient(app) as client:
        session_a = client.post(
            "/api/v1/chat/sessions", json={"title": "Alex intro"}
        ).json()["id"]

        provider.reply = "Nice to meet you, Alex."
        turn_a1 = client.post(
            f"/api/v1/chat/sessions/{session_a}/messages",
            json={"content": "My name is Alex. Remember my name."},
            headers={"X-NIRA-User-ID": "user-a"},
        )
        assert turn_a1.status_code == 201

        # Create a separate session B for a different user and confirm zero leakage
        session_b = client.post(
            "/api/v1/chat/sessions", json={"title": "Other chat"}
        ).json()["id"]
        provider.reply = "I do not know your name yet."
        turn_b1 = client.post(
            f"/api/v1/chat/sessions/{session_b}/messages",
            json={"content": "What is my name?"},
            headers={"X-NIRA-User-ID": "user-b"},
        )
        assert turn_b1.status_code == 201

        session_b_prompt = provider.calls[-1]
        assert [(str(m.role), m.content) for m in session_b_prompt[1:]] == [
            ("user", "What is my name?"),
        ]
        assert all("Alex" not in m.content for m in session_b_prompt)

        # Simulate restoring session A from History (fetch messages, then continue)
        restored_history = client.get(
            f"/api/v1/chat/sessions/{session_a}/messages?limit=100"
        )
        assert restored_history.status_code == 200
        assert [(m["role"], m["content"]) for m in restored_history.json()] == [
            ("user", "My name is Alex. Remember my name."),
            ("assistant", "Nice to meet you, Alex."),
        ]

        provider.reply = "Your name is Alex."
        turn_a2 = client.post(
            f"/api/v1/chat/sessions/{session_a}/messages",
            json={"content": "What name did I tell you earlier?"},
            headers={"X-NIRA-User-ID": "user-a"},
        )
        assert turn_a2.status_code == 201
        assert turn_a2.json()["session"]["id"] == session_a

        restored_prompt = provider.calls[-1]
        assert [(str(m.role), m.content) for m in restored_prompt[1:]] == [
            ("user", "My name is Alex. Remember my name."),
            ("assistant", "Nice to meet you, Alex."),
            ("user", "What name did I tell you earlier?"),
        ]
        assert all(m.content != "What is my name?" for m in restored_prompt)

        # Verify session B remains unaffected and session A has all 4 messages chronologically
        session_a_messages = client.get(
            f"/api/v1/chat/sessions/{session_a}/messages"
        ).json()
        assert len(session_a_messages) == 4
        assert [m["session_id"] for m in session_a_messages] == [session_a] * 4
        assert len(
            client.get(f"/api/v1/chat/sessions/{session_b}/messages").json()
        ) == 2
