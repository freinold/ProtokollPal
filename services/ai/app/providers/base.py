"""Small, transport-independent provider contract.

The initial contract covers text completion only. Audio preprocessing and
local diarization are deliberately outside this scaffold.
"""

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


class CompletionRequest(BaseModel):
    """Input accepted by an AI provider."""

    model_config = ConfigDict(str_strip_whitespace=True)

    prompt: str = Field(min_length=1, max_length=32_000)
    model: str | None = Field(default=None, min_length=1)


class CompletionResult(BaseModel):
    """Normalized output returned by every provider adapter."""

    text: str
    model: str = Field(min_length=1)
    provider: str = Field(min_length=1)


class ProviderError(RuntimeError):
    """Base error for provider adapter failures."""


class ProviderNotReadyError(ProviderError):
    """Raised when an operation is attempted on an unconfigured provider."""


@runtime_checkable
class AIProvider(Protocol):
    """Contract implemented by real and fake AI providers."""

    name: str

    async def is_ready(self) -> bool:
        """Return local readiness without performing remote I/O."""

        ...

    async def complete(self, request: CompletionRequest) -> CompletionResult:
        """Complete a prompt using the provider's configured model."""

        ...

    async def aclose(self) -> None:
        """Release resources owned by the adapter."""

        ...
