"""Health, readiness, routing, and correlation-ID behavior."""

import re

import pytest
from fastapi.testclient import TestClient

from app import __version__
from app.config import Settings
from app.main import create_app
from app.providers.fake import FakeProvider


def test_health_returns_liveness(client: TestClient, settings: Settings) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": settings.app_name,
        "version": __version__,
    }
    assert response.headers["X-Correlation-ID"]


def test_ready_reports_ready_fake_provider(client: TestClient) -> None:
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"provider": True}}


def test_ready_returns_503_when_provider_is_not_ready(settings: Settings) -> None:
    app = create_app(settings=settings, provider=FakeProvider(ready=False))

    with TestClient(app) as client:
        response = client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "checks": {"provider": False}}


def test_correlation_id_is_preserved(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Correlation-ID": "meeting-123"})

    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "meeting-123"


def test_correlation_id_is_generated_when_missing(client: TestClient) -> None:
    response = client.get("/health")

    assert re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        response.headers["X-Correlation-ID"],
    )


@pytest.mark.parametrize("path", ["/api/v1", "/api/v1/"])
def test_api_v1_placeholder(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 200
    assert response.json() == {
        "name": "ProtokollPal AI API",
        "version": "v1",
        "status": "placeholder",
    }
