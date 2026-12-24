"""ASGI entry point and application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.api.v1 import ApiV1Response, api_v1_placeholder
from app.api.v1 import router as api_v1_router
from app.config import Settings, get_settings
from app.logging_config import configure_logging
from app.middleware import CorrelationIdMiddleware
from app.providers.base import AIProvider
from app.providers.mistral import MistralProvider
from app.system import router as system_router


def create_app(
    settings: Settings | None = None,
    provider: AIProvider | None = None,
) -> FastAPI:
    """Build an application with explicit settings and provider injection."""

    config = settings if settings is not None else get_settings()
    selected_provider = provider if provider is not None else MistralProvider(config.mistral)
    configure_logging(config.log_level)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await application.state.provider.aclose()

    application = FastAPI(
        title=config.app_name,
        version=__version__,
        lifespan=lifespan,
    )
    application.state.settings = config
    application.state.provider = selected_provider
    application.add_middleware(CorrelationIdMiddleware)
    application.include_router(system_router)
    application.include_router(api_v1_router, prefix=config.api_v1_prefix)
    application.add_api_route(
        config.api_v1_prefix,
        api_v1_placeholder,
        methods=["GET"],
        response_model=ApiV1Response,
        include_in_schema=False,
    )
    return application


app = create_app()

__all__ = ["app", "create_app"]
