"""Provider contracts and adapters."""

from app.providers.base import (
    AIProvider,
    CompletionRequest,
    CompletionResult,
    ProviderError,
    ProviderNotReadyError,
)
from app.providers.fake import FakeAIProvider, FakeProvider
from app.providers.mistral import HttpxMistralClient, MistralClient, MistralProvider

Provider = AIProvider

__all__ = [
    "AIProvider",
    "CompletionRequest",
    "CompletionResult",
    "FakeAIProvider",
    "FakeProvider",
    "HttpxMistralClient",
    "MistralClient",
    "MistralProvider",
    "Provider",
    "ProviderError",
    "ProviderNotReadyError",
]
