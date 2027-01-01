"""Provider-independent AI message, response, and protocol definitions."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class AIRole(StrEnum):
    """Supported message roles for conversational AI requests."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


@dataclass(frozen=True, slots=True)
class AIMessage:
    """Normalized chat message passed to an AI provider."""

    role: AIRole
    content: str

    def to_payload(self) -> dict[str, str]:
        """Serialize message into a role/content dictionary."""
        return {"role": str(self.role), "content": self.content}


@dataclass(frozen=True, slots=True)
class AIResponse:
    """Normalized completion returned by an AI provider."""

    content: str
    model: str
    provider: str
    latency_ms: float | None = None


class AIProvider(Protocol):
    """Protocol implemented by all conversational AI provider adapters."""

    async def generate(
        self,
        messages: Sequence[AIMessage],
        *,
        model: str | None = None,
    ) -> AIResponse:
        """Generate an assistant response for the supplied conversation messages."""
        ...

    async def aclose(self) -> None:
        """Release any underlying HTTP clients or network resources."""
        ...
