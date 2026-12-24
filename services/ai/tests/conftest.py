"""Shared fixtures; all adapters used here are local fakes."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.providers.fake import FakeProvider


@pytest.fixture
def settings() -> Settings:
    """Return explicit test settings independent of the developer's environment."""

    return Settings(
        _env_file=None,
        app_name="ProtokollPal AI test",
        environment="test",
        log_level="CRITICAL",
        api_v1_prefix="/api/v1",
        mistral={
            "api_key": "test-key",
            "base_url": "https://api.mistral.ai/v1",
            "model": "test-model",
            "timeout_seconds": 1.0,
        },
        postgres={
            "dsn": "postgresql://postgres:postgres@localhost:5432/protokollpal_test",
            "pool_size": 1,
        },
        rustfs={
            "endpoint": "http://localhost:9000",
            "access_key": "test-access-key",
            "secret_key": "test-secret-key",
            "bucket": "test-bucket",
            "region": "us-east-1",
        },
    )


@pytest.fixture
def provider() -> FakeProvider:
    """Return a new fake for each test."""

    return FakeProvider(response="test completion")


@pytest.fixture
def app(settings: Settings, provider: FakeProvider) -> FastAPI:
    """Build an application with no real provider client."""

    return create_app(settings=settings, provider=provider)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Run the application lifespan around each test client."""

    with TestClient(app) as test_client:
        yield test_client
