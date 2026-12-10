"""Application-level assistant state management.

This module tracks whether NIRA is toggled active or inactive at the
application layer. It does not manage live telephony sessions yet and is
abstracted behind a protocol so future persistent or telephony-backed
implementations can replace the in-memory store cleanly.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from threading import RLock
from typing import Protocol

from fastapi import Request


class AssistantStatusValue(StrEnum):
    """Supported application-level assistant states."""

    ACTIVE = "active"
    INACTIVE = "inactive"


@dataclass(frozen=True, slots=True)
class AssistantStateSnapshot:
    """Immutable snapshot of the assistant state and last transition timestamp."""

    is_active: bool
    status: AssistantStatusValue
    updated_at: datetime
    changed: bool = False


class AssistantStateStore(Protocol):
    """Protocol for extensible assistant state backends."""

    def get_status(self) -> AssistantStateSnapshot:
        """Return the current assistant state snapshot."""
        ...

    def activate(self) -> AssistantStateSnapshot:
        """Activate the assistant and return the resulting state snapshot."""
        ...

    def deactivate(self) -> AssistantStateSnapshot:
        """Deactivate the assistant and return the resulting state snapshot."""
        ...


class AssistantState:
    """Thread-safe in-memory application-level assistant state manager."""

    def __init__(self, *, initial_active: bool = False) -> None:
        self._lock = RLock()
        self._is_active = initial_active
        self._updated_at = datetime.now(UTC)

    @property
    def is_active(self) -> bool:
        """Return whether the assistant is currently active."""
        with self._lock:
            return self._is_active

    @property
    def updated_at(self) -> datetime:
        """Return the timestamp of the initial state or last transition."""
        with self._lock:
            return self._updated_at

    def get_status(self) -> AssistantStateSnapshot:
        """Return the current state snapshot without mutating timestamps."""
        with self._lock:
            return AssistantStateSnapshot(
                is_active=self._is_active,
                status=(
                    AssistantStatusValue.ACTIVE
                    if self._is_active
                    else AssistantStatusValue.INACTIVE
                ),
                updated_at=self._updated_at,
                changed=False,
            )

    def activate(self) -> AssistantStateSnapshot:
        """Transition assistant to active if currently inactive."""
        with self._lock:
            if self._is_active:
                return AssistantStateSnapshot(
                    is_active=True,
                    status=AssistantStatusValue.ACTIVE,
                    updated_at=self._updated_at,
                    changed=False,
                )
            self._is_active = True
            self._updated_at = datetime.now(UTC)
            return AssistantStateSnapshot(
                is_active=True,
                status=AssistantStatusValue.ACTIVE,
                updated_at=self._updated_at,
                changed=True,
            )

    def deactivate(self) -> AssistantStateSnapshot:
        """Transition assistant to inactive if currently active."""
        with self._lock:
            if not self._is_active:
                return AssistantStateSnapshot(
                    is_active=False,
                    status=AssistantStatusValue.INACTIVE,
                    updated_at=self._updated_at,
                    changed=False,
                )
            self._is_active = False
            self._updated_at = datetime.now(UTC)
            return AssistantStateSnapshot(
                is_active=False,
                status=AssistantStatusValue.INACTIVE,
                updated_at=self._updated_at,
                changed=True,
            )


def get_assistant_state(request: Request) -> AssistantStateStore:
    """Resolve the per-application AssistantStateStore from FastAPI app state."""
    state = getattr(request.app.state, "assistant_state", None)
    if state is None:
        state = AssistantState()
        request.app.state.assistant_state = state
    return state

