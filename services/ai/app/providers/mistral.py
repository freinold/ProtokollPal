"""Mistral client boundary and provider adapter.

The HTTP implementation is deliberately behind ``MistralClient`` so tests can
inject a fake and never contact the remote service. The client is created
lazily by ``MistralProvider``; constructing an application performs no I/O.
"""

from typing import Protocol

import httpx

from app.config import MistralSettings
from app.providers.base import (
    CompletionRequest,
    CompletionResult,
    ProviderError,
    ProviderNotReadyError,
)


class MistralClient(Protocol):
    """The only Mistral operations used by the provider adapter."""

    async def complete(self, *, model: str, prompt: str) -> str:
        """Return text for a single user prompt."""

        ...

    async def aclose(self) -> None:
        """Release client resources."""

        ...


class HttpxMistralClient:
    """Minimal typed HTTPX boundary for Mistral's chat-completions API."""

    def __init__(
        self,
        settings: MistralSettings,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self._client = client or httpx.AsyncClient(
            base_url=f"{str(settings.base_url).rstrip('/')}/",
            timeout=httpx.Timeout(settings.timeout_seconds),
        )

    async def complete(self, *, model: str, prompt: str) -> str:
        """Request one completion, translating transport/API failures."""

        api_key = self.settings.api_key.get_secret_value()
        if not api_key:
            raise ProviderNotReadyError("Mistral API key is not configured")

        try:
            response = await self._client.post(
                "chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            response.raise_for_status()
            payload = response.json()
            content = payload["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise ProviderError("Mistral completion request failed") from exc

        if not isinstance(content, str):
            raise ProviderError("Mistral returned an invalid completion payload")
        return content

    async def aclose(self) -> None:
        """Close the underlying HTTPX client."""

        await self._client.aclose()


class MistralProvider:
    """AI provider adapter with an injectable Mistral client boundary."""

    name = "mistral"

    def __init__(
        self,
        settings: MistralSettings,
        *,
        client: MistralClient | None = None,
    ) -> None:
        self.settings = settings
        self._client = client
        self._closed = False

    async def is_ready(self) -> bool:
        """Check local configuration only; never call the remote service."""

        return not self._closed and self.settings.is_configured

    async def complete(self, request: CompletionRequest) -> CompletionResult:
        """Complete a prompt through the injected or lazily created client."""

        if not await self.is_ready():
            raise ProviderNotReadyError("Mistral provider is not configured")

        model = request.model or self.settings.model
        if self._client is None:
            self._client = HttpxMistralClient(self.settings)
        text = await self._client.complete(model=model, prompt=request.prompt)
        return CompletionResult(text=text, model=model, provider=self.name)

    async def aclose(self) -> None:
        """Close the owned client and prevent further operations."""

        self._closed = True
        if self._client is not None:
            client = self._client
            self._client = None
            await client.aclose()


MistralAIProvider = MistralProvider
