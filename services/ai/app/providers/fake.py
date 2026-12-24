"""Deterministic in-memory provider used by tests and local development."""

from app.providers.base import (
    CompletionRequest,
    CompletionResult,
    ProviderNotReadyError,
)


class FakeProvider:
    """An AI provider double that never performs network I/O."""

    name = "fake"

    def __init__(self, response: str = "fake completion", *, ready: bool = True) -> None:
        self.response = response
        self.ready = ready
        self.requests: list[CompletionRequest] = []
        self.closed = False

    async def is_ready(self) -> bool:
        """Return the explicitly configured fake readiness state."""

        return self.ready and not self.closed

    async def complete(self, request: CompletionRequest) -> CompletionResult:
        """Record a request and return a deterministic result."""

        self.requests.append(request)
        if not await self.is_ready():
            raise ProviderNotReadyError("Fake provider is not ready")
        return CompletionResult(
            text=self.response,
            model=request.model or "fake-model",
            provider=self.name,
        )

    async def aclose(self) -> None:
        """Mark the fake adapter closed; there are no external resources."""

        self.closed = True


FakeAIProvider = FakeProvider
