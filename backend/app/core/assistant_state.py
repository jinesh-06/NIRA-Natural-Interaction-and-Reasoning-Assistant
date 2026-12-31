"""Application-level assistant state management.

This module supports both a PostgreSQL/SQLAlchemy-backed singleton store
(`DatabaseAssistantStateStore`) for persistent multi-worker state and an
in-memory store (`InMemoryAssistantState`, aliased as `AssistantState`) for
isolated unit tests or environments without `NIRA_DATABASE_URL` configured.
"""

from collections.abc import Generator
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from threading import RLock
from typing import Protocol

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models.assistant_state import (
    ASSISTANT_STATE_SINGLETON_ID,
    AssistantStateRecord,
)
from app.database.session import SessionLocal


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


def _ensure_utc(value: datetime) -> datetime:
    """Normalize naive datetimes (e.g. from SQLite) to UTC-aware datetimes."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _snapshot_from_values(
    *,
    is_active: bool,
    updated_at: datetime,
    changed: bool,
) -> AssistantStateSnapshot:
    return AssistantStateSnapshot(
        is_active=is_active,
        status=(
            AssistantStatusValue.ACTIVE
            if is_active
            else AssistantStatusValue.INACTIVE
        ),
        updated_at=_ensure_utc(updated_at),
        changed=changed,
    )


class InMemoryAssistantState:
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
            return _snapshot_from_values(
                is_active=self._is_active,
                updated_at=self._updated_at,
                changed=False,
            )

    def activate(self) -> AssistantStateSnapshot:
        """Transition assistant to active if currently inactive."""
        with self._lock:
            if self._is_active:
                return _snapshot_from_values(
                    is_active=True,
                    updated_at=self._updated_at,
                    changed=False,
                )
            self._is_active = True
            self._updated_at = datetime.now(UTC)
            return _snapshot_from_values(
                is_active=True,
                updated_at=self._updated_at,
                changed=True,
            )

    def deactivate(self) -> AssistantStateSnapshot:
        """Transition assistant to inactive if currently active."""
        with self._lock:
            if not self._is_active:
                return _snapshot_from_values(
                    is_active=False,
                    updated_at=self._updated_at,
                    changed=False,
                )
            self._is_active = False
            self._updated_at = datetime.now(UTC)
            return _snapshot_from_values(
                is_active=False,
                updated_at=self._updated_at,
                changed=True,
            )


# Preserve existing class name for backward compatibility.
AssistantState = InMemoryAssistantState


class DatabaseAssistantStateStore:
    """SQLAlchemy-backed singleton assistant state store.

    Uses row-level locking (`SELECT ... FOR UPDATE`) and conflict-safe
    singleton insertion on PostgreSQL so concurrent activate/deactivate
    requests remain consistent across multiple workers and app restarts.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def _dialect_name(self) -> str:
        bind = self._session.get_bind()
        return bind.dialect.name if bind is not None else ""

    def _select_record(self, *, for_update: bool) -> AssistantStateRecord | None:
        stmt = select(AssistantStateRecord).where(
            AssistantStateRecord.id == ASSISTANT_STATE_SINGLETON_ID
        )
        if for_update and self._dialect_name() == "postgresql":
            stmt = stmt.with_for_update()
        return self._session.execute(stmt).scalar_one_or_none()

    def _ensure_singleton_record(self, *, for_update: bool) -> tuple[AssistantStateRecord, bool]:
        """Return the singleton record and whether it was newly created."""
        record = self._select_record(for_update=for_update)
        if record is not None:
            return record, False

        now = datetime.now(UTC)
        if self._dialect_name() == "postgresql":
            insert_stmt = (
                pg_insert(AssistantStateRecord)
                .values(
                    id=ASSISTANT_STATE_SINGLETON_ID,
                    is_active=False,
                    created_at=now,
                    updated_at=now,
                )
                .on_conflict_do_nothing(index_elements=["id"])
            )
            result = self._session.execute(insert_stmt)
            self._session.flush()
            record = self._select_record(for_update=for_update)
            if record is None:
                raise RuntimeError("Failed to initialize singleton assistant_state record.")
            return record, bool(result.rowcount)

        new_record = AssistantStateRecord(
            id=ASSISTANT_STATE_SINGLETON_ID,
            is_active=False,
            created_at=now,
            updated_at=now,
        )
        self._session.add(new_record)
        try:
            self._session.flush()
            return new_record, True
        except IntegrityError:
            self._session.rollback()
            existing = self._select_record(for_update=for_update)
            if existing is None:
                raise
            return existing, False

    def get_status(self) -> AssistantStateSnapshot:
        """Retrieve persisted assistant status without altering updated_at."""
        try:
            record, created = self._ensure_singleton_record(for_update=False)
            snapshot = _snapshot_from_values(
                is_active=record.is_active,
                updated_at=record.updated_at,
                changed=False,
            )
            if created:
                self._session.commit()
            return snapshot
        except Exception:
            self._session.rollback()
            raise

    def _transition(self, target_active: bool) -> AssistantStateSnapshot:
        try:
            record, created = self._ensure_singleton_record(for_update=True)
            if record.is_active == target_active:
                snapshot = _snapshot_from_values(
                    is_active=record.is_active,
                    updated_at=record.updated_at,
                    changed=False,
                )
                if created:
                    self._session.commit()
                return snapshot

            record.is_active = target_active
            record.updated_at = datetime.now(UTC)
            self._session.commit()
            self._session.refresh(record)
            return _snapshot_from_values(
                is_active=record.is_active,
                updated_at=record.updated_at,
                changed=True,
            )
        except Exception:
            self._session.rollback()
            raise

    def activate(self) -> AssistantStateSnapshot:
        """Persist active state if currently inactive; idempotent otherwise."""
        return self._transition(True)

    def deactivate(self) -> AssistantStateSnapshot:
        """Persist inactive state if currently active; idempotent otherwise."""
        return self._transition(False)


def get_assistant_state(
    request: Request,
) -> Generator[AssistantStateStore, None, None]:
    """Yield a DB-backed store when NIRA_DATABASE_URL is configured, else in-memory.

    Always closes any SQLAlchemy session created for the request.
    """
    settings = get_settings()
    if settings.get_sqlalchemy_database_url():
        session = SessionLocal()
        try:
            yield DatabaseAssistantStateStore(session)
        finally:
            session.close()
        return

    state = getattr(request.app.state, "assistant_state", None)
    if state is None:
        state = InMemoryAssistantState()
        request.app.state.assistant_state = state
    yield state
