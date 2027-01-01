"""Unit tests for AIProvider abstraction, OllamaProvider, and provider factory."""

import asyncio
from collections.abc import Iterator
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    BadRequestException,
    ExternalServiceException,
    ServiceUnavailableException,
)
from app.main import create_app
from app.services.ai import (
    AIMessage,
    AIRole,
    OllamaProvider,
    create_ai_provider,
)


@pytest.fixture(autouse=True)
def reset_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Isolate tests from local backend/.env database and settings state."""
    get_settings.cache_clear()
    monkeypatch.setenv("NIRA_DATABASE_URL", "")
    yield
    get_settings.cache_clear()


def test_ollama_successful_generation_and_message_payload() -> None:
    """Verify POST /api/chat sends stream=False, roles, and model and parses content."""
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "model": "qwen2.5:1.5b",
                "message": {"role": "assistant", "content": "Hello from NIRA."},
                "done": True,
            },
        )

    async def _run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = OllamaProvider(client=client)
            response = await provider.generate(
                [
                    AIMessage(role=AIRole.SYSTEM, content="You are NIRA."),
                    AIMessage(role=AIRole.USER, content="Hi"),
                    AIMessage(role=AIRole.ASSISTANT, content="Hello!"),
                    AIMessage(role=AIRole.USER, content="Who are you?"),
                ]
            )

        assert captured["method"] == "POST"
        assert captured["url"] == "http://127.0.0.1:11434/api/chat"
        assert captured["body"] == {
            "model": "qwen2.5:1.5b",
            "stream": False,
            "messages": [
                {"role": "system", "content": "You are NIRA."},
                {"role": "user", "content": "Hi"},
                {"role": "assistant", "content": "Hello!"},
                {"role": "user", "content": "Who are you?"},
            ],
        }
        assert response.content == "Hello from NIRA."
        assert response.model == "qwen2.5:1.5b"
        assert response.provider == "ollama"
        assert response.latency_ms is not None and response.latency_ms >= 0

    asyncio.run(_run())


def test_ollama_model_override_and_empty_messages() -> None:
    """Verify explicit model override works and empty messages raise BadRequestException."""
    seen_models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        seen_models.append(body["model"])
        return httpx.Response(
            200,
            json={"model": body["model"], "message": {"role": "assistant", "content": "ok"}},
        )

    async def _run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = OllamaProvider(model="qwen2.5:1.5b", client=client)
            res = await provider.generate(
                [AIMessage(role=AIRole.USER, content="Test")],
                model="custom-model:latest",
            )
            assert res.model == "custom-model:latest"
            assert seen_models == ["custom-model:latest"]

            with pytest.raises(BadRequestException) as exc_info:
                await provider.generate([])
            assert exc_info.value.error_code == "EMPTY_AI_MESSAGES"

    asyncio.run(_run())


def test_ollama_connection_failure_hides_internal_endpoint() -> None:
    """Verify ConnectError maps to safe 503 ServiceUnavailableException."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused to 127.0.0.1:11434", request=request)

    async def _run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = OllamaProvider(
                base_url="http://127.0.0.1:11434",
                client=client,
            )
            with pytest.raises(ServiceUnavailableException) as exc_info:
                await provider.generate([AIMessage(role=AIRole.USER, content="Hello")])

        assert exc_info.value.status_code == 503
        assert exc_info.value.error_code == "AI_PROVIDER_UNAVAILABLE"
        assert "11434" not in exc_info.value.message
        assert "127.0.0.1" not in exc_info.value.message

    asyncio.run(_run())


def test_ollama_timeout_maps_to_safe_503() -> None:
    """Verify ReadTimeout maps to safe 503 AI_PROVIDER_TIMEOUT."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out waiting on http://127.0.0.1:11434", request=request)

    async def _run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = OllamaProvider(timeout_seconds=1.5, client=client)
            with pytest.raises(ServiceUnavailableException) as exc_info:
                await provider.generate([AIMessage(role=AIRole.USER, content="Slow prompt")])

        assert exc_info.value.status_code == 503
        assert exc_info.value.error_code == "AI_PROVIDER_TIMEOUT"
        assert "11434" not in exc_info.value.message

    asyncio.run(_run())


@pytest.mark.parametrize(
    ("response_factory", "expected_code"),
    [
        (
            lambda: httpx.Response(500, text="internal upstream secret stacktrace"),
            "AI_PROVIDER_ERROR",
        ),
        (
            lambda: httpx.Response(200, text="not-valid-json"),
            "AI_PROVIDER_INVALID_RESPONSE",
        ),
        (
            lambda: httpx.Response(200, json={"model": "qwen2.5:1.5b", "message": {}}),
            "AI_PROVIDER_INVALID_RESPONSE",
        ),
        (
            lambda: httpx.Response(
                200,
                json={"model": "qwen2.5:1.5b", "message": {"content": "   "}},
            ),
            "AI_PROVIDER_INVALID_RESPONSE",
        ),
    ],
)
def test_ollama_invalid_upstream_responses_are_sanitized(
    response_factory: object,
    expected_code: str,
) -> None:
    """Verify HTTP errors, bad JSON, and empty content never leak upstream internals."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return response_factory()  # type: ignore[operator]

    async def _run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = OllamaProvider(client=client)
            with pytest.raises(ExternalServiceException) as exc_info:
                await provider.generate([AIMessage(role=AIRole.USER, content="Hi")])

        assert exc_info.value.status_code == 502
        assert exc_info.value.error_code == expected_code
        assert "internal upstream secret stacktrace" not in exc_info.value.message

    asyncio.run(_run())


def test_ai_provider_factory_and_settings_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify factory uses Settings overrides and rejects unsupported providers."""
    monkeypatch.setenv("NIRA_AI_PROVIDER", "ollama")
    monkeypatch.setenv("NIRA_OLLAMA_BASE_URL", "http://127.0.0.1:11434/")
    monkeypatch.setenv("NIRA_OLLAMA_MODEL", "qwen2.5:1.5b")
    monkeypatch.setenv("NIRA_AI_TIMEOUT_SECONDS", "45")

    settings = get_settings()
    assert settings.ai_provider == "ollama"
    assert settings.ollama_base_url == "http://127.0.0.1:11434"
    assert settings.ollama_model == "qwen2.5:1.5b"
    assert settings.ai_timeout_seconds == 45.0

    provider = create_ai_provider(settings)
    assert isinstance(provider, OllamaProvider)
    assert provider.default_model == "qwen2.5:1.5b"

    asyncio.run(provider.aclose())

    unsupported = Settings(_env_file=None, ai_provider="unknown-provider")
    with pytest.raises(ValueError, match="Unsupported AI provider"):
        create_ai_provider(unsupported)


def test_app_lifespan_initializes_and_closes_ai_provider() -> None:
    """Verify FastAPI lifespan manages shared AIProvider lifecycle cleanly."""
    application = create_app()
    with TestClient(application) as client:
        assert isinstance(application.state.ai_provider, OllamaProvider)
        assert client.get("/health").status_code == 200
    assert application.state.ai_provider is None
