"""AI provider factory and FastAPI dependency injection."""

import httpx
from fastapi import Request

from app.core.config import Settings, get_settings
from app.services.ai.base import AIProvider
from app.services.ai.ollama_provider import OllamaProvider

SUPPORTED_AI_PROVIDERS = ("ollama",)


def create_ai_provider(
    settings: Settings | None = None,
    *,
    client: httpx.AsyncClient | None = None,
) -> AIProvider:
    """Create the configured AIProvider adapter without coupling callers to Ollama."""
    active_settings = settings or get_settings()
    provider_name = (active_settings.ai_provider or "ollama").strip().lower()

    if provider_name == "ollama":
        return OllamaProvider(
            base_url=active_settings.ollama_base_url,
            model=active_settings.ollama_model,
            timeout_seconds=active_settings.ai_timeout_seconds,
            client=client,
        )

    supported = ", ".join(SUPPORTED_AI_PROVIDERS)
    raise ValueError(
        f"Unsupported AI provider '{provider_name}'. Supported providers: {supported}."
    )


def get_ai_provider(request: Request) -> AIProvider:
    """Resolve the shared per-application AIProvider from FastAPI app state."""
    provider: AIProvider | None = getattr(request.app.state, "ai_provider", None)
    if provider is None:
        settings: Settings = getattr(request.app.state, "settings", None) or get_settings()
        provider = create_ai_provider(settings)
        request.app.state.ai_provider = provider
    return provider
