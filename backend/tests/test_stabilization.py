"""Tests for Phase 11: rate limiting, error sanitization, health, lifespan, and LLM retry."""

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
import pytest

from app.config import get_settings
from app.main import app
from app.middleware import limiter
from app.services.llm import invoke_with_retry


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    """Reset in-memory slowapi counters before and after each stabilization test."""
    limiter.reset()
    yield
    limiter.reset()
    get_settings.cache_clear()


def test_health_reports_embedding_and_provider_without_secrets() -> None:
    """GET /api/health reports embedding_loaded and llm_provider, never API keys."""
    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["embedding_loaded"] is True
        assert data["llm_provider"] in ("groq", "gemini")
        assert isinstance(data["llm_configured"], bool)
        assert "groq_api_key" not in data
        assert "gemini_api_key" not in data
        assert "X-Request-ID" in resp.headers


def test_invalid_json_returns_unified_error_envelope() -> None:
    """Malformed JSON returns 400 in {"error": {"code", "message"}} without stack traces."""
    client = TestClient(app)
    resp = client.post(
        "/api/ingest",
        content="{not-valid-json",
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 400
    body = resp.json()
    assert "error" in body
    assert "code" in body["error"]
    assert "message" in body["error"]


def test_unhandled_exception_never_leaks_stack_trace_or_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unhandled exceptions return 500 INTERNAL with no traceback or file paths."""
    from app.routers import ingest as ingest_router

    def _boom(_url: str):
        raise RuntimeError(r"Secret internal crash at D:\KOUSHAL\secret\path.py")

    monkeypatch.setattr(ingest_router, "parse_github_url", _boom)

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post("/api/ingest", json={"url": "https://github.com/octocat/Hello-World"})
    assert resp.status_code == 500
    body = resp.json()
    assert body == {
        "error": {
            "code": "INTERNAL",
            "message": "An unexpected internal error occurred.",
        }
    }
    assert "Traceback" not in resp.text
    assert "KOUSHAL" not in resp.text


def test_rate_limiting_returns_429_with_retry_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rapid repeated requests beyond the configured limit return 429 RATE_LIMITED + Retry-After."""
    monkeypatch.setenv("RATE_LIMIT_CHAT", "2/minute")
    get_settings.cache_clear()

    client = TestClient(app)
    payload = {"repo_id": "0123456789ab", "question": "   "}
    r1 = client.post("/api/chat", json=payload)
    r2 = client.post("/api/chat", json=payload)
    r3 = client.post("/api/chat", json=payload)

    assert r1.status_code == 422
    assert r2.status_code == 422
    assert r3.status_code == 429
    assert r3.json()["error"]["code"] == "RATE_LIMITED"
    assert "Retry-After" in r3.headers


def test_history_size_limit_enforced() -> None:
    """ChatStreamRequest rejects history longer than 10 messages."""
    client = TestClient(app)
    too_many = [{"role": "user", "content": f"msg {i}"} for i in range(11)]
    resp = client.post(
        "/api/chat/stream",
        json={
            "repo_id": "0123456789ab",
            "question": "What does main do?",
            "history": too_many,
        },
    )
    assert resp.status_code == 400
    assert "error" in resp.json()


def test_invoke_with_retry_retries_once_on_transient_timeout() -> None:
    """Transient timeout triggers exactly one retry and succeeds if the retry succeeds."""
    attempts = {"count": 0}

    class _FlakyChain:
        def invoke(self, _inputs):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise TimeoutError("Request timed out")
            return AIMessage(content="ok")

    res = invoke_with_retry(_FlakyChain(), "hi", max_retries=1, backoff_seconds=0.01)
    assert attempts["count"] == 2
    assert res.content == "ok"


def test_invoke_with_retry_does_not_retry_rate_limit() -> None:
    """429 rate-limit errors must not be retried by invoke_with_retry."""
    attempts = {"count": 0}

    class _RateLimitedChain:
        def invoke(self, _inputs):
            attempts["count"] += 1
            raise RuntimeError("429 Too Many Requests")

    with pytest.raises(RuntimeError, match="429"):
        invoke_with_retry(_RateLimitedChain(), "hi", max_retries=1, backoff_seconds=0.01)
    assert attempts["count"] == 1
