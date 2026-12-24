"""FastAPI dependencies backed by application state."""

from typing import cast

from fastapi import Request

from app.config import Settings
from app.providers.base import AIProvider


def get_settings(request: Request) -> Settings:
    """Return the settings instance owned by the current application."""

    return cast(Settings, request.app.state.settings)


def get_provider(request: Request) -> AIProvider:
    """Return the provider adapter owned by the current application."""

    return cast(AIProvider, request.app.state.provider)
