"""Ollama AI provider adapter using the local /api/chat HTTP endpoint."""

from collections.abc import Sequence
from time import perf_counter

import httpx

from app.core.exceptions import (
    BadRequestException,
    ExternalServiceException,
    ServiceUnavailableException,
)
from app.core.logging import get_logger
from app.services.ai.base import AIMessage, AIResponse

logger = get_logger("nira.ai.ollama")

DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "qwen2.5:1.5b"
DEFAULT_OLLAMA_TIMEOUT_SECONDS = 60.0


def build_ollama_timeout(timeout_seconds: float) -> httpx.Timeout:
    """Build connect/read/write/pool timeouts bounded by timeout_seconds."""
    connect_timeout = min(5.0, timeout_seconds)
    return httpx.Timeout(
        connect=connect_timeout,
        read=timeout_seconds,
        write=timeout_seconds,
        pool=connect_timeout,
    )


class OllamaProvider:
    """Asynchronous adapter for a locally running Ollama server."""

    provider_name = "ollama"

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_OLLAMA_BASE_URL,
        model: str = DEFAULT_OLLAMA_MODEL,
        timeout_seconds: float = DEFAULT_OLLAMA_TIMEOUT_SECONDS,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.strip().rstrip("/")
        if not self._base_url:
            raise ValueError("Ollama base URL cannot be empty.")
        self._model = model.strip()
        if not self._model:
            raise ValueError("Ollama model name cannot be empty.")
        if timeout_seconds <= 0:
            raise ValueError("Ollama timeout must be greater than zero.")

        self._timeout = build_ollama_timeout(timeout_seconds)
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=self._timeout)

    @property
    def default_model(self) -> str:
        """Return the configured default Ollama model name."""
        return self._model

    async def generate(
        self,
        messages: Sequence[AIMessage],
        *,
        model: str | None = None,
    ) -> AIResponse:
        """Send chat messages to Ollama POST /api/chat with stream=False."""
        if not messages:
            raise BadRequestException(
                "At least one message is required to generate an AI response.",
                error_code="EMPTY_AI_MESSAGES",
            )

        selected_model = model.strip() if model and model.strip() else self._model
        payload = {
            "model": selected_model,
            "messages": [msg.to_payload() for msg in messages],
            "stream": False,
        }
        endpoint = f"{self._base_url}/api/chat"
        started = perf_counter()

        try:
            response = await self._client.post(
                endpoint,
                json=payload,
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            logger.warning(
                "Ollama request timed out (model=%s, message_count=%d)",
                selected_model,
                len(messages),
            )
            raise ServiceUnavailableException(
                "The AI assistant timed out while generating a response.",
                error_code="AI_PROVIDER_TIMEOUT",
            ) from exc
        except httpx.RequestError as exc:
            logger.warning(
                "Ollama connection error (model=%s, error_type=%s)",
                selected_model,
                type(exc).__name__,
            )
            raise ServiceUnavailableException(
                "The AI assistant is currently unavailable.",
                error_code="AI_PROVIDER_UNAVAILABLE",
            ) from exc

        elapsed_ms = (perf_counter() - started) * 1000.0

        if not response.is_success:
            logger.warning(
                "Ollama returned non-success status (model=%s, status=%d)",
                selected_model,
                response.status_code,
            )
            raise ExternalServiceException(
                "The AI assistant failed to generate a response.",
                error_code="AI_PROVIDER_ERROR",
            )

        try:
            data = response.json()
        except ValueError as exc:
            logger.warning(
                "Ollama returned invalid JSON (model=%s, status=%d)",
                selected_model,
                response.status_code,
            )
            raise ExternalServiceException(
                "The AI assistant returned an invalid response.",
                error_code="AI_PROVIDER_INVALID_RESPONSE",
            ) from exc

        if not isinstance(data, dict):
            logger.warning("Ollama response root was not a JSON object (model=%s)", selected_model)
            raise ExternalServiceException(
                "The AI assistant returned an invalid response.",
                error_code="AI_PROVIDER_INVALID_RESPONSE",
            )

        message_obj = data.get("message")
        content = message_obj.get("content") if isinstance(message_obj, dict) else None
        if not isinstance(content, str) or not content.strip():
            logger.warning(
                "Ollama response missing valid message.content (model=%s)",
                selected_model,
            )
            raise ExternalServiceException(
                "The AI assistant returned an invalid response.",
                error_code="AI_PROVIDER_INVALID_RESPONSE",
            )

        returned_model = data.get("model")
        resolved_model = (
            returned_model
            if isinstance(returned_model, str) and returned_model.strip()
            else selected_model
        )

        logger.debug(
            "Ollama generation succeeded (model=%s, latency_ms=%.1f)",
            resolved_model,
            elapsed_ms,
        )
        return AIResponse(
            content=content,
            model=resolved_model,
            provider=self.provider_name,
            latency_ms=elapsed_ms,
        )

    async def aclose(self) -> None:
        """Close the underlying AsyncClient if owned by this provider instance."""
        if self._owns_client:
            await self._client.aclose()
