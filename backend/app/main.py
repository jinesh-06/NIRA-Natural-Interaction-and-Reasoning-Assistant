"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.assistant import router as assistant_router
from app.api.routes.chat import router as chat_router
from app.api.routes.health import router as health_router
from app.api.routes.memories import router as memories_router
from app.core.assistant_state import AssistantState
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.database.session import dispose_engine
from app.services.ai.factory import create_ai_provider


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle events."""
    settings = application.state.settings
    configure_logging(settings)
    if getattr(application.state, "ai_provider", None) is None:
        application.state.ai_provider = create_ai_provider(settings)
    logger = get_logger("nira.app")
    logger.info(
        "Application started (app=%s, version=%s, env=%s)",
        settings.app_name,
        settings.app_version,
        settings.environment,
    )
    try:
        yield
    finally:
        ai_provider = getattr(application.state, "ai_provider", None)
        if ai_provider is not None:
            await ai_provider.aclose()
            application.state.ai_provider = None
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
            allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
            allow_headers=["Accept", "Content-Type", "X-NIRA-User-ID"],
        )

    # Keep health check at root (/health) independent of versioned API prefix.
    application.include_router(health_router)
    application.include_router(assistant_router, prefix=settings.api_prefix)
    application.include_router(chat_router, prefix=settings.api_prefix)
    application.include_router(memories_router, prefix=settings.api_prefix)
    return application


app = create_app()
