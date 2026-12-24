"""Provider contract tests using only in-memory fakes and mock transports."""

import json

import httpx
import pytest

from app.config import MistralSettings
from app.providers.base import (
    AIProvider,
    CompletionRequest,
    ProviderNotReadyError,
)
from app.providers.fake import FakeProvider
from app.providers.mistral import HttpxMistralClient, MistralProvider


class FakeMistralClient:
    """A Mistral client double that records calls instead of performing I/O."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.closed = False

    async def complete(self, *, model: str, prompt: str) -> str:
        self.calls.append((model, prompt))
        return "fake mistral completion"

    async def aclose(self) -> None:
        self.closed = True


def test_fake_provider_satisfies_runtime_contract() -> None:
    assert isinstance(FakeProvider(), AIProvider)
    assert isinstance(MistralProvider(MistralSettings(_env_file=None)), AIProvider)


@pytest.mark.asyncio
async def test_fake_provider_returns_normalized_result() -> None:
    provider = FakeProvider(response="normalized text")
    request = CompletionRequest(prompt="Summarize this meeting")

    result = await provider.complete(request)

    assert result.text == "normalized text"
    assert result.model == "fake-model"
    assert result.provider == "fake"
    assert provider.requests == [request]


@pytest.mark.asyncio
async def test_fake_provider_rejects_operations_when_not_ready() -> None:
    provider = FakeProvider(ready=False)

    with pytest.raises(ProviderNotReadyError):
        await provider.complete(CompletionRequest(prompt="hello"))


@pytest.mark.asyncio
async def test_mistral_provider_uses_injected_client_boundary() -> None:
    settings = MistralSettings(
        _env_file=None,
        api_key="test-key",
        model="mistral-test",
    )
    client = FakeMistralClient()
    provider = MistralProvider(settings, client=client)

    assert await provider.is_ready()
    result = await provider.complete(CompletionRequest(prompt="Hello"))

    assert result.text == "fake mistral completion"
    assert result.model == "mistral-test"
    assert result.provider == "mistral"
    assert client.calls == [("mistral-test", "Hello")]

    await provider.aclose()
    assert client.closed


@pytest.mark.asyncio
async def test_mistral_provider_without_key_never_calls_client() -> None:
    client = FakeMistralClient()
    provider = MistralProvider(
        MistralSettings(_env_file=None, api_key=""),
        client=client,
    )

    assert not await provider.is_ready()
    with pytest.raises(ProviderNotReadyError):
        await provider.complete(CompletionRequest(prompt="Hello"))
    assert client.calls == []


@pytest.mark.asyncio
async def test_httpx_mistral_boundary_uses_mock_transport() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["authorization"] = request.headers.get("Authorization")
        seen["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "mocked response"}}]},
        )

    http_client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://api.mistral.ai/v1/",
    )
    client = HttpxMistralClient(
        MistralSettings(_env_file=None, api_key="test-key"),
        client=http_client,
    )

    assert await client.complete(model="mistral-test", prompt="Hello") == "mocked response"
    await client.aclose()

    assert seen == {
        "url": "https://api.mistral.ai/v1/chat/completions",
        "authorization": "Bearer test-key",
        "payload": {
            "model": "mistral-test",
            "messages": [{"role": "user", "content": "Hello"}],
        },
    }
