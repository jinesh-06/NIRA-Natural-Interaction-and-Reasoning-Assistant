"""Personal memory management API endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.identity import get_current_user_id
from app.database.models.user_memory import MemoryCategory
from app.schemas.error import ErrorResponse
from app.schemas.memory import UserMemoryResponse, UserMemoryUpsertRequest
from app.services.memory_service import (
    DEFAULT_LIST_MEMORIES_LIMIT,
    MemoryService,
    get_memory_service,
)

router = APIRouter(
    prefix="/memories",
    tags=["memories"],
    responses={
        status.HTTP_500_INTERNAL_SERVER_ERROR: {
            "model": ErrorResponse,
            "description": "Unexpected internal server error",
        }
    },
)


@router.get(
    "",
    response_model=list[UserMemoryResponse],
    status_code=status.HTTP_200_OK,
    summary="List personal memories",
    description="Return saved long-term memories strictly scoped to the current user.",
)
def list_memories(
    category: MemoryCategory | None = Query(default=None),
    limit: int = Query(default=DEFAULT_LIST_MEMORIES_LIMIT, ge=1, le=200),
    user_id: str = Depends(get_current_user_id),
    service: MemoryService = Depends(get_memory_service),
) -> list[UserMemoryResponse]:
    """List saved memories for the current user."""
    memories = service.list_memories(user_id=user_id, category=category, limit=limit)
    return [UserMemoryResponse.model_validate(item) for item in memories]


@router.post(
    "",
    response_model=UserMemoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create or update a personal memory",
    description=(
        "Explicitly save a personal memory for the current user. "
        "If the same memory_key already exists for this user, its value is updated."
    ),
    responses={
        status.HTTP_400_BAD_REQUEST: {
            "model": ErrorResponse,
            "description": "Invalid memory key/value or sensitive content rejected",
        }
    },
)
def upsert_memory(
    payload: UserMemoryUpsertRequest,
    user_id: str = Depends(get_current_user_id),
    service: MemoryService = Depends(get_memory_service),
) -> UserMemoryResponse:
    """Create or update a memory for the current user."""
    memory = service.upsert_memory(
        user_id=user_id,
        memory_key=payload.memory_key,
        memory_value=payload.memory_value,
        category=payload.category,
        source_session_id=payload.source_session_id,
    )
    return UserMemoryResponse.model_validate(memory)


@router.delete(
    "/{memory_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a personal memory",
    description="Delete a specific memory owned by the current user.",
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Memory not found for the current user",
        }
    },
)
def delete_memory(
    memory_id: uuid.UUID,
    user_id: str = Depends(get_current_user_id),
    service: MemoryService = Depends(get_memory_service),
) -> Response:
    """Delete a memory owned by the current user."""
    service.delete_memory(user_id=user_id, memory_id=memory_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
