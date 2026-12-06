"""API routes for citation-backed RAG Q&A (sync and SSE streaming)."""

import json
import logging

from fastapi import APIRouter, Request, status
from fastapi.responses import StreamingResponse

from app.config import get_settings
from app.middleware import limiter
from app.routers.ingest import APIError
from app.schemas import ChatRequest, ChatResponse, ChatStreamRequest
from app.services.llm import ConfigError
from app.services.rag_chain import (
    answer_question,
    is_rate_limit_error,
    stream_answer_question,
)
from app.services.vector_store import IndexNotFound

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["Chat"])


@router.post("/chat", response_model=ChatResponse)
@limiter.limit(lambda: get_settings().rate_limit_chat)
def chat_with_repo(request: Request, payload: ChatRequest) -> ChatResponse:
    """Answer a question grounded in the indexed repository's code chunks."""
    if not payload.question.strip():
        raise APIError(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="INVALID_URL",
            message="Question must not be empty.",
        )

    try:
        result = answer_question(payload.repo_id, payload.question)
        return ChatResponse(**result)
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
            logger.warning("LLM rate limit hit for repo %s", payload.repo_id)
            raise APIError(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                code="RATE_LIMITED",
                message="LLM rate limit reached. Please wait a moment and try again.",
            ) from exc

        logger.exception("LLM failure during /api/chat for repo %s", payload.repo_id)
        raise APIError(
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="LLM_ERROR",
            message="The language model failed to respond. Please try again.",
        ) from exc


@router.post("/chat/stream")
@limiter.limit(lambda: get_settings().rate_limit_chat)
async def chat_with_repo_stream(
    request: Request,
    payload: ChatStreamRequest,
) -> StreamingResponse:
    """Stream sources, answer tokens, and verified citations over SSE."""
    if not payload.question.strip():
        raise APIError(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="INVALID_URL",
            message="Question must not be empty.",
        )

    history_dicts = [
        {"role": msg.role, "content": msg.content} for msg in payload.history
    ]

    async def event_generator():
        async for event in stream_answer_question(
            repo_id=payload.repo_id,
            question=payload.question,
            history=history_dicts,
            is_disconnected=request.is_disconnected,
        ):
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
