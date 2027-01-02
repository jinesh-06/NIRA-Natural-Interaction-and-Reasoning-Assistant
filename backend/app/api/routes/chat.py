"""Chat session and messaging API endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, status

from app.core.identity import get_current_user_id
from app.schemas.chat import (
    ChatMessageCreateRequest,
    ChatMessageResponse,
    ChatSessionCreateRequest,
    ChatSessionResponse,
    ChatTurnResponse,
)
from app.schemas.error import ErrorResponse
from app.services.chat_service import (
    ChatService,
    DEFAULT_LIST_SESSIONS_LIMIT,
    get_chat_service,
)

router = APIRouter(
    prefix="/chat",
    tags=["chat"],
    responses={
        status.HTTP_500_INTERNAL_SERVER_ERROR: {
            "model": ErrorResponse,
            "description": "Unexpected internal server error",
        }
    },
)


@router.post(
    "/sessions",
    response_model=ChatSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a chat session",
    description="Create and persist a new conversation session with an optional title.",
)
def create_chat_session(
    payload: ChatSessionCreateRequest | None = None,
    service: ChatService = Depends(get_chat_service),
) -> ChatSessionResponse:
    """Create a new chat session."""
    title = payload.title if payload is not None else None
    session = service.create_session(title=title)
    return ChatSessionResponse.model_validate(session)


@router.get(
    "/sessions",
    response_model=list[ChatSessionResponse],
    status_code=status.HTTP_200_OK,
    summary="List chat sessions",
    description="Return persisted chat sessions ordered by most recently updated first.",
)
def list_chat_sessions(
    limit: int = Query(default=DEFAULT_LIST_SESSIONS_LIMIT, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    service: ChatService = Depends(get_chat_service),
) -> list[ChatSessionResponse]:
    """List chat sessions with limit/offset pagination."""
    sessions = service.list_sessions(limit=limit, offset=offset)
    return [ChatSessionResponse.model_validate(item) for item in sessions]


@router.get(
    "/sessions/{session_id}",
    response_model=ChatSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Get chat session",
    description="Retrieve metadata for a specific chat session by UUID.",
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Chat session not found",
        }
    },
)
def get_chat_session(
    session_id: uuid.UUID,
    service: ChatService = Depends(get_chat_service),
) -> ChatSessionResponse:
    """Retrieve a specific chat session by UUID."""
    session = service.get_session(session_id)
    return ChatSessionResponse.model_validate(session)


@router.get(
    "/sessions/{session_id}/messages",
    response_model=list[ChatMessageResponse],
    status_code=status.HTTP_200_OK,
    summary="Get chat session messages",
    description=(
        "Retrieve messages for a chat session in chronological order. "
        "When `limit` is provided, returns the most recent `limit` messages "
        "ordered oldest-to-newest."
    ),
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Chat session not found",
        }
    },
)
def get_chat_session_messages(
    session_id: uuid.UUID,
    limit: int | None = Query(default=None, ge=1, le=500),
    service: ChatService = Depends(get_chat_service),
) -> list[ChatMessageResponse]:
    """Retrieve chronological messages for a chat session."""
    messages = service.get_messages(session_id, limit=limit)
    return [ChatMessageResponse.model_validate(msg) for msg in messages]


@router.post(
    "/sessions/{session_id}/messages",
    response_model=ChatTurnResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Send a chat message",
    description=(
        "Persist a user message, generate a reply via the configured AI provider, "
        "and persist the assistant message. Requires the assistant to be active."
    ),
    responses={
        status.HTTP_400_BAD_REQUEST: {
            "model": ErrorResponse,
            "description": "Empty or invalid message content",
        },
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Chat session not found",
        },
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "Assistant is currently inactive",
        },
        status.HTTP_502_BAD_GATEWAY: {
            "model": ErrorResponse,
            "description": "AI provider returned an error or invalid response",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "AI provider is unavailable or timed out",
        },
    },
)
async def send_chat_message(
    session_id: uuid.UUID,
    payload: ChatMessageCreateRequest,
    user_id: str = Depends(get_current_user_id),
    service: ChatService = Depends(get_chat_service),
) -> ChatTurnResponse:
    """Send a user message and return both persisted messages."""
    result = await service.send_message(
        session_id,
        payload.content,
        user_id=user_id,
        model=payload.model,
    )
    return ChatTurnResponse(
        session=ChatSessionResponse.model_validate(result.session),
        user_message=ChatMessageResponse.model_validate(result.user_message),
        assistant_message=ChatMessageResponse.model_validate(result.assistant_message),
        provider=result.provider,
        model=result.model,
        latency_ms=result.latency_ms,
    )
