"""Configuration loading tests."""

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_service_specific_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MISTRAL_API_KEY", "secret-from-env")
    monkeypatch.setenv("MISTRAL_MODEL", "env-model")
    monkeypatch.setenv("POSTGRES_DSN", "postgresql://localhost/protokollpal_env")
    monkeypatch.setenv("RUSTFS_ENDPOINT", "http://rustfs:9000")
    monkeypatch.setenv("RUSTFS_ACCESS_KEY", "access")
    monkeypatch.setenv("RUSTFS_SECRET_KEY", "secret")

    settings = Settings(_env_file=None)

    assert settings.mistral.api_key.get_secret_value() == "secret-from-env"
    assert settings.mistral.model == "env-model"
    assert str(settings.postgres.dsn).startswith("postgresql://localhost/")
    assert str(settings.rustfs.endpoint) == "http://rustfs:9000/"
    assert settings.rustfs.is_configured


def test_nested_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("POSTGRES_DSN", raising=False)
    monkeypatch.delenv("RUSTFS_ENDPOINT", raising=False)
    monkeypatch.setenv("MISTRAL__API_KEY", "nested-secret")
    monkeypatch.setenv("POSTGRES__DSN", "postgresql://localhost/nested")
    monkeypatch.setenv("RUSTFS__ENDPOINT", "http://nested-rustfs:9000")

    settings = Settings(_env_file=None)

    assert settings.mistral.is_configured
    assert str(settings.postgres.dsn).startswith("postgresql://localhost/")
    assert settings.rustfs.endpoint.host == "nested-rustfs"


def test_api_prefix_must_not_be_root() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_v1_prefix="/")
