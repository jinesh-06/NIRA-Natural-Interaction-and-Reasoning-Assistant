"""Unit tests for ChatService session management, ON/OFF gating, and AI turns."""

import asyncio
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.assistant_state import InMemoryAssistantState
from app.core.config import get_settings
from app.core.exceptions import (
    BadRequestException,
    ConflictException,
    ExternalServiceException,
    NotFoundException,
    ServiceUnavailableException,
)
from app.database.models import ChatMessage, DEFAULT_CHAT_SESSION_TITLE
from app.database.session import dispose_engine
from app.services.ai.base import AIMessage, AIResponse, AIRole
from app.services.chat_service import ChatService


class FakeAIProvider:
    """In-memory AIProvider stub capturing requests for assertions."""

    def __init__(
        self,
        *,
        reply: str = "Mock AI reply",
        model: str = "qwen2.5:1.5b",
        provider: str = "fake",
        error: Exception | None = None,
    ) -> None:
        self.reply = reply
        self.model = model
        self.provider = provider
        self.error = error
        self.calls: list[tuple[list[AIMessage], str | None]] = []

    async def generate(
        self,
        messages: Sequence[AIMessage],
        *,
        model: str | None = None,
    ) -> AIResponse:
        self.calls.append((list(messages), model))
        if self.error is not None:
            raise self.error
        return AIResponse(
            content=self.reply,
            model=model or self.model,
            provider=self.provider,
            latency_ms=12.5,
        )

    async def aclose(self) -> None:
        return None


@pytest.fixture(autouse=True)
def isolate_from_dev_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keep tests isolated from developer backend/.env database configuration."""
    dispose_engine()
    get_settings.cache_clear()
    monkeypatch.setenv("NIRA_DATABASE_URL", "")
    yield
    dispose_engine()
    get_settings.cache_clear()


@pytest.fixture
def session_factory(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[sessionmaker[Session]]:
    """Provide an isolated SQLite sessionmaker migrated to Alembic head."""
    backend_dir = Path(__file__).resolve().parents[1]
    db_file = tmp_path / "chat_service_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("NIRA_DATABASE_URL", db_url)

    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(db_url)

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


def test_session_create_get_and_list_newest_updated_first(
    session_factory: sessionmaker[Session],
) -> None:
    """Verify create/get/list session operations and updated_at ordering."""
    state = InMemoryAssistantState(initial_active=True)
    provider = FakeAIProvider()

    with session_factory() as db:
        service = ChatService(db, provider, state)
        first = service.create_session()
        second = service.create_session("Work planning")

        assert first.title == DEFAULT_CHAT_SESSION_TITLE
        assert second.title == "Work planning"

        # Bump first session's updated_at so it moves ahead of second
        first.updated_at = second.updated_at + timedelta(seconds=10)
        db.commit()

        fetched = service.get_session(second.id)
        assert fetched.id == second.id

        listed = service.list_sessions()
        assert [s.id for s in listed] == [first.id, second.id]


def test_send_message_persists_turn_and_updates_session_timestamp(
    session_factory: sessionmaker[Session],
) -> None:
    """Verify send_message saves user/assistant turns, calls AIProvider, and persists."""
    state = InMemoryAssistantState(initial_active=True)
    provider = FakeAIProvider(reply="Hello! I am NIRA.", model="qwen2.5:1.5b")

    with session_factory() as db:
        service = ChatService(db, provider, state, system_prompt="You are NIRA.")
        chat_session = service.create_session("Intro")
        initial_updated = chat_session.updated_at

        result = asyncio.run(service.send_message(chat_session.id, "  Hello NIRA  "))

        assert result.user_message.role == "user"
        assert result.user_message.content == "Hello NIRA"
        assert result.assistant_message.role == "assistant"
        assert result.assistant_message.content == "Hello! I am NIRA."
        assert result.provider == "fake"
        assert result.model == "qwen2.5:1.5b"
        assert result.session.updated_at >= initial_updated

        assert len(provider.calls) == 1
        sent_messages, sent_model = provider.calls[0]
        assert sent_model is None
        assert sent_messages == [
            AIMessage(role=AIRole.SYSTEM, content="You are NIRA."),
            AIMessage(role=AIRole.USER, content="Hello NIRA"),
        ]
        session_id = chat_session.id

    with session_factory() as fresh_db:
        fresh_service = ChatService(fresh_db, provider, state)
        messages = fresh_service.get_messages(session_id)
        assert [m.role for m in messages] == ["user", "assistant"]
        assert [m.content for m in messages] == ["Hello NIRA", "Hello! I am NIRA."]


def test_send_message_uses_bounded_chronological_history(
    session_factory: sessionmaker[Session],
) -> None:
    """Verify only the most recent max_history_messages are passed in chronological order."""
    state = InMemoryAssistantState(initial_active=True)
    provider = FakeAIProvider(reply="Final reply")

    with session_factory() as db:
        service = ChatService(
            db,
            provider,
            state,
            max_history_messages=3,
            system_prompt="System prompt",
        )
        chat_session = service.create_session("History test")
        base_time = datetime(2027, 1, 1, 12, 0, 0, tzinfo=UTC)
        for idx in range(4):
            db.add(
                ChatMessage(
                    session_id=chat_session.id,
                    role="user" if idx % 2 == 0 else "assistant",
                    content=f"msg-{idx}",
                    created_at=base_time + timedelta(seconds=idx),
                )
            )
        db.commit()

        asyncio.run(service.send_message(chat_session.id, "msg-4"))

        sent_messages, _ = provider.calls[0]
        assert [(m.role, m.content) for m in sent_messages] == [
            (AIRole.SYSTEM, "System prompt"),
            (AIRole.USER, "msg-2"),
            (AIRole.ASSISTANT, "msg-3"),
            (AIRole.USER, "msg-4"),
        ]


def test_send_message_rejected_when_assistant_inactive(
    session_factory: sessionmaker[Session],
) -> None:
    """Verify inactive assistant blocks writes and never calls AIProvider."""
    state = InMemoryAssistantState(initial_active=False)
    provider = FakeAIProvider()

    with session_factory() as db:
        service = ChatService(db, provider, state)
        chat_session = service.create_session("Inactive check")

        with pytest.raises(ConflictException) as exc_info:
            asyncio.run(service.send_message(chat_session.id, "Are you awake?"))

        assert exc_info.value.status_code == 409
        assert exc_info.value.error_code == "ASSISTANT_INACTIVE"
        assert provider.calls == []
        assert service.get_messages(chat_session.id) == []


def test_missing_session_and_empty_message_errors(
    session_factory: sessionmaker[Session],
) -> None:
    """Verify missing UUID raises NotFoundException and blank content raises BadRequestException."""
    state = InMemoryAssistantState(initial_active=True)
    provider = FakeAIProvider()
    missing_id = uuid.uuid4()

    with session_factory() as db:
        service = ChatService(db, provider, state)

        with pytest.raises(NotFoundException) as exc_get:
            service.get_session(missing_id)
        assert exc_get.value.error_code == "CHAT_SESSION_NOT_FOUND"

        with pytest.raises(NotFoundException):
            service.get_messages(missing_id)

        with pytest.raises(NotFoundException):
            asyncio.run(service.send_message(missing_id, "Hello"))

        chat_session = service.create_session("Empty message test")
        with pytest.raises(BadRequestException) as exc_empty:
            asyncio.run(service.send_message(chat_session.id, "   "))
        assert exc_empty.value.error_code == "EMPTY_MESSAGE"
        assert provider.calls == []


def test_provider_failure_keeps_user_message_without_assistant_reply(
    session_factory: sessionmaker[Session],
) -> None:
    """Verify provider errors persist user message safely with no fake assistant message."""
    state = InMemoryAssistantState(initial_active=True)
    unavailable_provider = FakeAIProvider(
        error=ServiceUnavailableException(
            "The AI assistant is currently unavailable.",
            error_code="AI_PROVIDER_UNAVAILABLE",
        )
    )

    with session_factory() as db:
        service = ChatService(db, unavailable_provider, state)
        chat_session = service.create_session("Failure test")

        with pytest.raises(ServiceUnavailableException) as exc_info:
            asyncio.run(service.send_message(chat_session.id, "Retryable prompt"))
        assert exc_info.value.error_code == "AI_PROVIDER_UNAVAILABLE"

        messages = service.get_messages(chat_session.id)
        assert len(messages) == 1
        assert messages[0].role == "user"
        assert messages[0].content == "Retryable prompt"

    # Unexpected non-NiraException errors are wrapped safely without leaking internals
    crashing_provider = FakeAIProvider(error=RuntimeError("http://127.0.0.1:11434 secret_boom"))
    with session_factory() as db:
        service = ChatService(db, crashing_provider, state)
        chat_session = service.create_session("Unexpected crash test")

        with pytest.raises(ExternalServiceException) as exc_crash:
            asyncio.run(service.send_message(chat_session.id, "Hello"))
        assert exc_crash.value.error_code == "AI_PROVIDER_ERROR"
        assert "11434" not in exc_crash.value.message
        assert "secret_boom" not in exc_crash.value.message

        messages = service.get_messages(chat_session.id)
        assert [m.role for m in messages] == ["user"]
