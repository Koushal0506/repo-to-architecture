"""FastAPI application entry point for Repo-to-Architecture."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import get_settings
from app.middleware import (
    limiter,
    rate_limit_exceeded_handler,
    request_logging_middleware,
)
from app.routers.chat import router as chat_router
from app.routers.diagram import router as diagram_router
from app.routers.ingest import APIError, router as ingest_router
from app.schemas import HealthResponse
from app.services.llm import is_llm_configured
from app.services.vector_store import get_embeddings, is_embedding_loaded

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Preload the local embedding model once on startup so first requests are fast."""
    try:
        get_embeddings()
    except Exception:
        logger.exception("Failed to preload embedding model on startup")
    yield


app = FastAPI(
    title="Repo-to-Architecture API",
    version="0.1.0",
    description="Backend API for Repo-to-Architecture.",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.middleware("http")(request_logging_middleware)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Attach standard security headers to every backend HTTP response."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault(
        "Referrer-Policy", "strict-origin-when-cross-origin"
    )
    return response

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def limit_request_body_size(request: Request, call_next):
    """Reject oversized request bodies before parsing JSON."""
    max_bytes = (
        32768
        if request.url.path == "/api/fix-mermaid"
        else get_settings().max_request_body_bytes
    )
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > max_bytes:
                return JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content={
                        "error": {
                            "code": "INVALID_URL",
                            "message": "Request body exceeds maximum allowed size.",
                        }
                    },
                )
        except ValueError:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "error": {
                        "code": "INVALID_URL",
                        "message": "Invalid Content-Length header.",
                    }
                },
            )

    body = await request.body()
    if len(body) > max_bytes:
        return JSONResponse(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            content={
                "error": {
                    "code": "INVALID_URL",
                    "message": "Request body exceeds maximum allowed size.",
                }
            },
        )
    return await call_next(request)


@app.exception_handler(APIError)
async def api_error_handler(_request: Request, exc: APIError) -> JSONResponse:
    """Return structured APIError responses in the unified envelope."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Map Pydantic request validation errors to the unified error envelope."""
    first_err = exc.errors()[0] if exc.errors() else {}
    msg = first_err.get("msg", "Invalid request payload.")
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"error": {"code": "INVALID_URL", "message": msg}},
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    _request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """Map Starlette/FastAPI HTTP exceptions to the unified error envelope."""
    code = "REPO_NOT_FOUND" if exc.status_code == 404 else "INTERNAL"
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": code, "message": str(exc.detail)}},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request, _exc: Exception
) -> JSONResponse:
    """Catch-all handler that never leaks stack traces or server paths."""
    request_id = getattr(request.state, "request_id", "-")
    logger.exception("Unhandled server exception request_id=%s", request_id)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": {
                "code": "INTERNAL",
                "message": "An unexpected internal error occurred.",
            }
        },
    )


@app.get("/api/health", response_model=HealthResponse, tags=["Health"])
def health_check() -> HealthResponse:
    """Health check reporting embedding model status and active LLM provider (never keys)."""
    current = get_settings()
    return HealthResponse(
        status="ok",
        version="0.1.0",
        embedding_loaded=is_embedding_loaded(),
        llm_provider=current.llm_provider,
        llm_configured=is_llm_configured(),
    )


app.include_router(ingest_router)
app.include_router(chat_router)
app.include_router(diagram_router)
