"""Request logging, request ID assignment, and IP rate-limiting middleware."""

import logging
import time
import uuid

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import get_settings

logger = logging.getLogger(__name__)

# headers_enabled=False avoids requiring a `response: Response` parameter on
# Pydantic-returning endpoints; Retry-After is attached in the 429 handler.
limiter = Limiter(
    key_func=get_remote_address,
    headers_enabled=False,
    enabled=get_settings().rate_limit_enabled,
)


def _compute_retry_after(exc: RateLimitExceeded) -> str:
    """Return a Retry-After header value in seconds derived from the limit window."""
    try:
        granularity = exc.limit.limit.granularity
        # granularity is (seconds, unit_name) in `limits`
        seconds = int(granularity[0]) if isinstance(granularity, tuple) else 60
        return str(max(1, seconds))
    except Exception:
        return "60"


async def rate_limit_exceeded_handler(
    request: Request, exc: RateLimitExceeded
) -> JSONResponse:
    """Return 429 RATE_LIMITED with Retry-After in the unified error envelope."""
    retry_after = _compute_retry_after(exc)
    request_id = getattr(request.state, "request_id", "-")
    logger.warning(
        "Rate limit exceeded request_id=%s method=%s path=%s retry_after=%ss",
        request_id,
        request.method,
        request.url.path,
        retry_after,
    )
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={
            "error": {
                "code": "RATE_LIMITED",
                "message": "Too many requests. Please wait before trying again.",
            }
        },
        headers={"Retry-After": retry_after},
    )


async def request_logging_middleware(request: Request, call_next) -> Response:
    """Assign a request_id, measure duration, and log metadata (never secrets/code)."""
    request_id = uuid.uuid4().hex[:12]
    request.state.request_id = request_id
    start = time.perf_counter()

    response = await call_next(request)

    duration_ms = (time.perf_counter() - start) * 1000.0
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "request_id=%s method=%s path=%s status=%d duration_ms=%.1f",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response
