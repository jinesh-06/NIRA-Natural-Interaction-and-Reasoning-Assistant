"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.assistant import router as assistant_router
from app.api.routes.health import router as health_router
from app.core.assistant_state import AssistantState
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.database.session import dispose_engine


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle events."""
    settings = application.state.settings
    configure_logging(settings)
    logger = get_logger("nira.app")
    logger.info(
        "Application started (app=%s, version=%s, env=%s)",
        settings.app_name,
        settings.app_version,
        settings.environment,
    )
    yield
    dispose_engine()
    logger.info("Application shutting down (app=%s)", settings.app_name)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    configure_logging(settings)

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
    )
    application.state.settings = settings
    application.state.assistant_state = AssistantState()

    register_exception_handlers(application)

    if settings.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Accept", "Content-Type"],
        )

    # Keep health check at root (/health) independent of versioned API prefix.
    application.include_router(health_router)
    application.include_router(assistant_router, prefix=settings.api_prefix)
    return application


app = create_app()
