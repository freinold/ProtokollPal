"""Request correlation and request-completion logging middleware."""

import re
from contextvars import ContextVar
from time import perf_counter
from uuid import uuid4

import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_CORRELATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)
_logger = structlog.get_logger(__name__)


def get_correlation_id() -> str | None:
    """Return the correlation ID for the current request, if any."""

    return _correlation_id.get()


def _new_or_valid_correlation_id(headers: Headers) -> str:
    candidate = headers.get("X-Correlation-ID") or headers.get("X-Request-ID")
    if candidate and _CORRELATION_ID_PATTERN.fullmatch(candidate):
        return candidate
    return str(uuid4())


class CorrelationIdMiddleware:
    """Propagate a safe correlation ID and emit one structured request log."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        correlation_id = _new_or_valid_correlation_id(Headers(scope=scope))
        token = _correlation_id.set(correlation_id)
        structlog.contextvars.bind_contextvars(correlation_id=correlation_id)
        started = perf_counter()
        status_code = 500

        async def send_with_correlation_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                response_headers = MutableHeaders(scope=message)
                response_headers["X-Correlation-ID"] = correlation_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_correlation_id)
        except Exception:
            _logger.exception(
                "request_failed",
                method=scope["method"],
                path=scope["path"],
                correlation_id=correlation_id,
                duration_ms=round((perf_counter() - started) * 1000, 3),
            )
            raise
        else:
            _logger.info(
                "request_completed",
                method=scope["method"],
                path=scope["path"],
                status_code=status_code,
                correlation_id=correlation_id,
                duration_ms=round((perf_counter() - started) * 1000, 3),
            )
        finally:
            structlog.contextvars.clear_contextvars()
            _correlation_id.reset(token)
