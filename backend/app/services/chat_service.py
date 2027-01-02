"""Service coordinating chat session persistence, state checks, and AI generation."""

from dataclasses import dataclass
import uuid

from fastapi import Depends
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.assistant_state import AssistantStateStore, get_assistant_state
from app.core.exceptions import (
    BadRequestException,
    ConflictException,
    ExternalServiceException,
    NiraException,
    NotFoundException,
)
from app.core.identity import DEFAULT_DEV_USER_ID
from app.core.logging import get_logger
from app.database.base import utc_now
from app.database.models.chat_message import ChatMessage, ChatMessageRole
from app.database.models.chat_session import ChatSession, DEFAULT_CHAT_SESSION_TITLE
from app.database.models.user_memory import UserMemory
from app.database.session import get_db
from app.services.ai.base import AIMessage, AIProvider, AIRole
from app.services.ai.factory import get_ai_provider
from app.services.memory_service import (
    MemoryService,
    format_memory_context,
    get_memory_service,
)

logger = get_logger("nira.chat")

DEFAULT_MAX_HISTORY_MESSAGES = 20
DEFAULT_LIST_SESSIONS_LIMIT = 50
DEFAULT_SYSTEM_PROMPT = (
    "You are NIRA (Natural Interaction and Reasoning Assistant), "
    "a helpful, concise, and natural assistant."
)


@dataclass(frozen=True, slots=True)
class ChatTurnResult:
    """Result returned after a user message is processed by the AI provider."""

    session: ChatSession
    user_message: ChatMessage
    assistant_message: ChatMessage
    provider: str
    model: str
    latency_ms: float | None = None


class ChatService:
    """Coordinates chat session/message persistence and provider-agnostic AI replies.

    Transaction policy for `send_message`:
    - Verifies assistant active state and session existence before any writes.
    - Persists and commits the user message before calling the AI provider so
      no database transaction is held open during slow model inference.
    - On AI provider failure, no assistant message is saved while the user's
      message remains persisted for visibility and retry.
    """

    def __init__(
        self,
        db: Session,
        ai_provider: AIProvider,
        assistant_state: AssistantStateStore,
        *,
        memory_service: MemoryService | None = None,
        max_history_messages: int = DEFAULT_MAX_HISTORY_MESSAGES,
        system_prompt: str | None = DEFAULT_SYSTEM_PROMPT,
    ) -> None:
        if max_history_messages < 1:
            raise ValueError("max_history_messages must be at least 1.")
        self._db = db
        self._ai_provider = ai_provider
        self._assistant_state = assistant_state
        self._memory_service = memory_service or MemoryService(db)
        self._max_history_messages = max_history_messages
        self._system_prompt = system_prompt.strip() if system_prompt and system_prompt.strip() else None

    def create_session(self, title: str | None = None) -> ChatSession:
        """Create and persist a new chat session."""
        resolved_title = (
            title.strip() if title and title.strip() else DEFAULT_CHAT_SESSION_TITLE
        )
        chat_session = ChatSession(title=resolved_title)
        try:
            self._db.add(chat_session)
            self._db.commit()
            self._db.refresh(chat_session)
        except Exception:
            self._db.rollback()
            raise
        logger.info("Created chat session (session_id=%s)", chat_session.id)
        return chat_session

    def get_session(self, session_id: uuid.UUID) -> ChatSession:
        """Retrieve a chat session by UUID or raise NotFoundException."""
        chat_session = self._db.get(ChatSession, session_id)
        if chat_session is None:
            raise NotFoundException(
                "Chat session was not found.",
                error_code="CHAT_SESSION_NOT_FOUND",
            )
        return chat_session

    def list_sessions(
        self,
        *,
        limit: int = DEFAULT_LIST_SESSIONS_LIMIT,
        offset: int = 0,
    ) -> list[ChatSession]:
        """List chat sessions ordered by most recently updated first."""
        if limit < 1:
            raise BadRequestException(
                "limit must be at least 1.",
                error_code="INVALID_PAGINATION",
            )
        if offset < 0:
            raise BadRequestException(
                "offset cannot be negative.",
                error_code="INVALID_PAGINATION",
            )
        stmt = (
            select(ChatSession)
            .order_by(desc(ChatSession.updated_at), desc(ChatSession.created_at))
            .limit(limit)
            .offset(offset)
        )
        return list(self._db.execute(stmt).scalars().all())

    def get_messages(
        self,
        session_id: uuid.UUID,
        *,
        limit: int | None = None,
    ) -> list[ChatMessage]:
        """Return messages for a session in chronological order.

        When `limit` is specified, fetches the most recent `limit` messages and
        returns them ordered oldest-to-newest.
        """
        self.get_session(session_id)
        if limit is not None:
            if limit < 1:
                raise BadRequestException(
                    "limit must be at least 1.",
                    error_code="INVALID_PAGINATION",
                )
            stmt = (
                select(ChatMessage)
                .where(ChatMessage.session_id == session_id)
                .order_by(desc(ChatMessage.created_at))
                .limit(limit)
            )
            recent = list(self._db.execute(stmt).scalars().all())
            recent.reverse()
            return recent

        stmt = (
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.asc())
        )
        return list(self._db.execute(stmt).scalars().all())

    def _build_ai_messages(
        self,
        history: list[ChatMessage],
        memories: list[UserMemory] | None = None,
    ) -> list[AIMessage]:
        """Convert bounded persisted ChatMessage rows and user memories into AI messages."""
        ai_messages: list[AIMessage] = []
        memory_block = format_memory_context(memories) if memories else ""
        if self._system_prompt is not None and memory_block:
            system_content = f"{self._system_prompt}\n\n{memory_block}"
        elif self._system_prompt is not None:
            system_content = self._system_prompt
        else:
            system_content = memory_block

        if system_content:
            ai_messages.append(AIMessage(role=AIRole.SYSTEM, content=system_content))
        for message in history:
            ai_messages.append(AIMessage(role=AIRole(message.role), content=message.content))
        return ai_messages

    async def send_message(
        self,
        session_id: uuid.UUID,
        content: str,
        *,
        user_id: str = DEFAULT_DEV_USER_ID,
        model: str | None = None,
    ) -> ChatTurnResult:
        """Persist a user message, generate an AI reply with memory context, and save facts."""
        cleaned_content = content.strip()
        if not cleaned_content:
            raise BadRequestException(
                "Message content cannot be empty.",
                error_code="EMPTY_MESSAGE",
            )

        if not self._assistant_state.get_status().is_active:
            raise ConflictException(
                "NIRA assistant is inactive. Activate the assistant before sending messages.",
                error_code="ASSISTANT_INACTIVE",
            )

        chat_session = self.get_session(session_id)

        user_message = ChatMessage(
            session_id=chat_session.id,
            role=ChatMessageRole.USER,
            content=cleaned_content,
            created_at=utc_now(),
        )
        try:
            self._db.add(user_message)
            chat_session.updated_at = user_message.created_at
            self._db.commit()
            self._db.refresh(user_message)
            self._db.refresh(chat_session)
        except Exception:
            self._db.rollback()
            raise

        history = self.get_messages(
            chat_session.id,
            limit=self._max_history_messages,
        )
        memories = self._memory_service.get_relevant_memories(
            user_id=user_id,
            query=cleaned_content,
        )
        ai_messages = self._build_ai_messages(history, memories)

        try:
            ai_response = await self._ai_provider.generate(ai_messages, model=model)
        except NiraException:
            self._db.rollback()
            raise
        except Exception as exc:
            self._db.rollback()
            logger.exception(
                "Unexpected AI provider error (session_id=%s, error_type=%s)",
                chat_session.id,
                type(exc).__name__,
            )
            raise ExternalServiceException(
                "The AI assistant failed to generate a response.",
                error_code="AI_PROVIDER_ERROR",
            ) from exc

        assistant_message = ChatMessage(
            session_id=chat_session.id,
            role=ChatMessageRole.ASSISTANT,
            content=ai_response.content,
            created_at=utc_now(),
        )
        try:
            self._db.add(assistant_message)
            chat_session.updated_at = assistant_message.created_at
            self._db.commit()
            self._db.refresh(assistant_message)
            self._db.refresh(chat_session)
        except Exception:
            self._db.rollback()
            raise

        try:
            self._memory_service.extract_and_save_from_message(
                user_id=user_id,
                content=cleaned_content,
                source_session_id=chat_session.id,
            )
        except Exception as exc:
            logger.warning(
                "Failed to persist extracted personal memory (session_id=%s, error_type=%s)",
                chat_session.id,
                type(exc).__name__,
            )

        logger.info(
            "Chat turn completed (session_id=%s, provider=%s, model=%s)",
            chat_session.id,
            ai_response.provider,
            ai_response.model,
        )
        return ChatTurnResult(
            session=chat_session,
            user_message=user_message,
            assistant_message=assistant_message,
            provider=ai_response.provider,
            model=ai_response.model,
            latency_ms=ai_response.latency_ms,
        )


def get_chat_service(
    db: Session = Depends(get_db),
    ai_provider: AIProvider = Depends(get_ai_provider),
    assistant_state: AssistantStateStore = Depends(get_assistant_state),
    memory_service: MemoryService = Depends(get_memory_service),
) -> ChatService:
    """FastAPI dependency returning a ChatService wired to existing app dependencies."""
    return ChatService(
        db=db,
        ai_provider=ai_provider,
        assistant_state=assistant_state,
        memory_service=memory_service,
    )
