"""Liveness and readiness endpoints."""

from typing import Annotated, Literal

import structlog
from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from app import __version__
from app.config import Settings
from app.dependencies import get_provider, get_settings
from app.providers.base import AIProvider

router = APIRouter(tags=["system"])
_logger = structlog.get_logger(__name__)


class HealthResponse(BaseModel):
    """Process liveness response."""

    status: Literal["ok"] = "ok"
    service: str
    version: str = __version__


class ReadinessResponse(BaseModel):
    """Local provider readiness response."""

    status: Literal["ready", "not_ready"]
    checks: dict[str, bool]


@router.get("/health", response_model=HealthResponse)
async def health(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Return liveness without checking external dependencies."""

    return HealthResponse(service=settings.app_name)


@router.get("/ready", response_model=ReadinessResponse)
async def ready(
    response: Response,
    provider: Annotated[AIProvider, Depends(get_provider)],
) -> ReadinessResponse:
    """Return 200 only when the configured provider reports local readiness.

    This check intentionally performs no network I/O. Infrastructure
    connectivity checks can be added when those adapters are implemented.
    """

    try:
        provider_ready = await provider.is_ready()
    except Exception:
        # A broken adapter must result in a 503, not a failed readiness probe.
        _logger.exception("provider_readiness_check_failed", provider=provider.name)
        provider_ready = False

    response.status_code = (
        status.HTTP_200_OK if provider_ready else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return ReadinessResponse(
        status="ready" if provider_ready else "not_ready",
        checks={"provider": provider_ready},
    )
