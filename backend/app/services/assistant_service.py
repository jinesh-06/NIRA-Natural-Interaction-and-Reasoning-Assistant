"""Application service for assistant activation and status retrieval."""

from fastapi import Depends

from app.core.assistant_state import (
    AssistantStateSnapshot,
    AssistantStateStore,
    get_assistant_state,
)
from app.core.logging import get_logger
from app.schemas.assistant import AssistantStatusResponse

logger = get_logger("nira.assistant")


class AssistantService:
    """Coordinates application-level assistant ON/OFF state transitions."""

    def __init__(self, state_store: AssistantStateStore) -> None:
        self._state_store = state_store

    @staticmethod
    def _to_response(snapshot: AssistantStateSnapshot) -> AssistantStatusResponse:
        message = (
            "NIRA assistant is active"
            if snapshot.is_active
            else "NIRA assistant is inactive"
        )
        return AssistantStatusResponse(
            is_active=snapshot.is_active,
            status=snapshot.status,
            message=message,
            updated_at=snapshot.updated_at,
        )

    def get_status(self) -> AssistantStatusResponse:
        """Retrieve the current application-level assistant status."""
        snapshot = self._state_store.get_status()
        return self._to_response(snapshot)

    def activate(self) -> AssistantStatusResponse:
        """Activate the assistant at the application level."""
        snapshot = self._state_store.activate()
        if snapshot.changed:
            logger.info(
                "Assistant application state transitioned to active (updated_at=%s)",
                snapshot.updated_at.isoformat(),
            )
        else:
            logger.debug("Assistant application state already active")
        return self._to_response(snapshot)

    def deactivate(self) -> AssistantStatusResponse:
        """Deactivate the assistant at the application level."""
        snapshot = self._state_store.deactivate()
        if snapshot.changed:
            logger.info(
                "Assistant application state transitioned to inactive (updated_at=%s)",
                snapshot.updated_at.isoformat(),
            )
        else:
            logger.debug("Assistant application state already inactive")
        return self._to_response(snapshot)


def get_assistant_service(
    state_store: AssistantStateStore = Depends(get_assistant_state),
) -> AssistantService:
    """FastAPI dependency returning an AssistantService bound to app state."""
    return AssistantService(state_store=state_store)

