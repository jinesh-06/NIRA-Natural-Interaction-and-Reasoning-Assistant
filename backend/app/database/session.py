"""Lazy SQLAlchemy engine and session management."""

from collections.abc import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger("nira.database")

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def create_db_engine(database_url: str, *, settings: Settings | None = None) -> Engine:
    """Create a configured SQLAlchemy Engine for PostgreSQL or SQLite."""
    active_settings = settings or get_settings()
    if database_url.startswith("sqlite"):
        return create_engine(
            database_url,
            echo=active_settings.db_echo,
            connect_args={"check_same_thread": False},
        )

    return create_engine(
        database_url,
        echo=active_settings.db_echo,
        pool_size=active_settings.db_pool_size,
        max_overflow=active_settings.db_max_overflow,
        pool_pre_ping=active_settings.db_pool_pre_ping,
    )


def get_engine() -> Engine:
    """Return the lazily initialized singleton SQLAlchemy Engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        database_url = settings.get_sqlalchemy_database_url()
        if not database_url:
            raise RuntimeError(
                "Database URL is not configured. Set NIRA_DATABASE_URL to connect."
            )
        _engine = create_db_engine(database_url, settings=settings)
        logger.info("SQLAlchemy engine initialized (dialect=%s)", _engine.dialect.name)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the lazily initialized SQLAlchemy sessionmaker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _session_factory


def SessionLocal() -> Session:
    """Create a new database Session from the centralized session factory."""
    return get_session_factory()()


def dispose_engine() -> None:
    """Dispose the active SQLAlchemy engine and reset session state."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
        logger.info("SQLAlchemy engine disposed")
    _engine = None
    _session_factory = None


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session with guaranteed cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

