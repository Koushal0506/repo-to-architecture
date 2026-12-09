"""API route for generating Mermaid architecture diagrams."""

import logging

from fastapi import APIRouter, Request, status

from app.config import get_settings
from app.middleware import limiter
from app.routers.ingest import APIError
from app.schemas import (
    DiagramRequest,
    DiagramResponse,
    FixMermaidRequest,
    FixMermaidResponse,
)
from app.services.diagram_chain import (
    InsufficientContextError,
    generate_diagram,
    repair_mermaid,
)
from app.services.llm import ConfigError
from app.services.mermaid_utils import (
    auto_fix_common_mistakes,
    check_structure,
    sanitize_mermaid,
)
from app.services.rag_chain import is_rate_limit_error
from app.services.vector_store import IndexNotFound

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["Diagrams"])


@router.post("/generate-diagram", response_model=DiagramResponse)
@limiter.limit(lambda: get_settings().rate_limit_diagram)
def create_diagram(request: Request, payload: DiagramRequest) -> DiagramResponse:
    """Generate raw Mermaid diagram code for an indexed repository."""
    if payload.mode == "sequence" and not (payload.focus or "").strip():
        raise APIError(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="MISSING_FOCUS",
            message="A non-empty 'focus' description is required for sequence diagrams.",
        )

    try:
        result = generate_diagram(
            repo_id=payload.repo_id,
            mode=payload.mode,
            focus=payload.focus,
        )
        return DiagramResponse(
            mode=result["mode"],
            mermaid=result["mermaid"],
            sources=result["sources"],
            generation_seconds=result["generation_seconds"],
            repaired=result["repaired"],
            warnings=result["warnings"],
            accuracy_percent=result["accuracy_percent"],
            accuracy_breakdown=result["accuracy_breakdown"],
        )
    except InsufficientContextError as exc:
        raise APIError(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="INSUFFICIENT_CONTEXT",
            message=exc.message,
        ) from exc
    except (ValueError, IndexNotFound) as exc:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="REPO_NOT_FOUND",
            message=str(exc),
        ) from exc
    except ConfigError as exc:
        raise APIError(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="INTERNAL",
            message=str(exc),
        ) from exc
    except Exception as exc:
        if is_rate_limit_error(exc):
            logger.warning("LLM rate limit hit for diagram %s on repo %s", payload.mode, payload.repo_id)
            raise APIError(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                code="RATE_LIMITED",
                message="LLM rate limit reached. Please wait a moment and try again.",
            ) from exc

        logger.exception(
            "LLM failure during /api/generate-diagram (%s) for repo %s",
            payload.mode,
            payload.repo_id,
        )
        raise APIError(
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="LLM_ERROR",
            message="The language model failed to respond. Please try again.",
        ) from exc


@router.post("/fix-mermaid", response_model=FixMermaidResponse)
@limiter.limit(lambda: get_settings().rate_limit_diagram)
def fix_mermaid(request: Request, payload: FixMermaidRequest) -> FixMermaidResponse:
    """Sanitize and repair broken Mermaid syntax using structural checks and LLM."""
    cleaned = auto_fix_common_mistakes(
        sanitize_mermaid(payload.mermaid, payload.mode),
        payload.mode,
    )
    problems = check_structure(cleaned, payload.mode)
    has_parser_error = bool((payload.error or "").strip())

    if not problems and not has_parser_error:
        return FixMermaidResponse(
            mermaid=cleaned,
            repaired=(cleaned != payload.mermaid.strip()),
        )

    try:
        fixed, _remaining = repair_mermaid(
            code=cleaned,
            mode=payload.mode,
            error_text=payload.error,
            problems=problems,
        )
        return FixMermaidResponse(
            mermaid=fixed,
            repaired=(fixed != payload.mermaid.strip()),
        )
    except ConfigError as exc:
        raise APIError(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="INTERNAL",
            message=str(exc),
        ) from exc
    except Exception as exc:
        if is_rate_limit_error(exc):
            logger.warning("LLM rate limit hit during /api/fix-mermaid (%s)", payload.mode)
            raise APIError(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                code="RATE_LIMITED",
                message="LLM rate limit reached. Please wait a moment and try again.",
            ) from exc

        logger.exception("LLM failure during /api/fix-mermaid (%s)", payload.mode)
        raise APIError(
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="LLM_ERROR",
            message="The language model failed to respond. Please try again.",
        ) from exc
