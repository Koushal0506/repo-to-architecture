"""Tests for SSE streaming chat, history condensation, and citation verification."""

from collections.abc import Iterator
import json
from pathlib import Path
import time

from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk
import pytest

from app.config import get_settings
from app.main import app
from app.services.rag_chain import NOT_FOUND_ANSWER, verify_citations
from app.services.vector_store import build_index, make_repo_id


@pytest.fixture
def isolated_stream_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Use a temporary FAISS_INDEX_DIR for isolated streaming tests."""
    index_dir = tmp_path / "faiss_indexes"
    monkeypatch.setenv("FAISS_INDEX_DIR", str(index_dir))
    get_settings.cache_clear()
    yield index_dir
    get_settings.cache_clear()


def _parse_sse_events(raw_text: str) -> list[dict]:
    """Parse raw SSE 'data: {...}\\n\\n' text into a list of dicts."""
    events: list[dict] = []
    for line in raw_text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[len("data: ") :]))
    return events


def _seed_db_repo() -> str:
    """Create a small indexed repo about database config and usage."""
    repo_id = make_repo_id("https://github.com/example/db-demo")
    docs = [
        Document(
            page_content=(
                "from pydantic_settings import BaseSettings\n"
                "class Settings(BaseSettings):\n"
                "    database_url: str = 'postgresql://localhost/app'\n"
            ),
            metadata={
                "file_path": "app/config.py",
                "language": "Python",
                "chunk_index": 0,
                "start_line": 1,
                "end_line": 10,
                "repo_id": repo_id,
            },
        ),
        Document(
            page_content=(
                "from app.config import Settings\n"
                "def get_db_connection(settings: Settings):\n"
                "    return connect(settings.database_url)\n"
            ),
            metadata={
                "file_path": "app/db.py",
                "language": "Python",
                "chunk_index": 0,
                "start_line": 15,
                "end_line": 25,
                "repo_id": repo_id,
            },
        ),
    ]
    build_index(
        repo_id,
        docs,
        {
            "repo_url": "https://github.com/example/db-demo",
            "repo_name": "example/db-demo",
            "commit_sha": "aaa111",
            "stats": {"total_files": 2, "total_chunks": 2},
            "files": [],
        },
    )
    return repo_id


def test_verify_citations_drops_fabricated_and_out_of_range() -> None:
    """Fabricated paths and non-overlapping line ranges must be dropped."""
    docs = [
        Document(
            page_content="def hello(): pass",
            metadata={"file_path": "app/db.py", "start_line": 15, "end_line": 25},
        )
    ]
    fake_answer = (
        "Connection is opened in [app/db.py:15-25] and [app/db.py:18-20], "
        "not in [fake/hallucinated.py:1-5] or [app/db.py:90-100]. "
        "Duplicate [app/db.py:15-25]."
    )
    verified = verify_citations(fake_answer, docs)
    assert verified == [
        {"file_path": "app/db.py", "start_line": 15, "end_line": 25},
        {"file_path": "app/db.py", "start_line": 18, "end_line": 20},
    ]


def test_stream_bad_repo_id_emits_error_event(isolated_stream_env: Path) -> None:
    """An unknown or invalid repo_id must stream an SSE error event instead of done."""
    client = TestClient(app)
    resp = client.post(
        "/api/chat/stream",
        json={"repo_id": "../bad", "question": "Where is config?"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    assert resp.headers["cache-control"] == "no-cache"
    assert resp.headers["x-accel-buffering"] == "no"

    events = _parse_sse_events(resp.text)
    assert len(events) == 1
    assert events[0]["type"] == "error"
    assert events[0]["code"] == "REPO_NOT_FOUND"
    print(f"\n[Bad Repo SSE] {resp.text.strip()}")


def test_stream_relevance_guard_emits_not_found_without_llm(
    isolated_stream_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Below-threshold query streams sources:[], token:Not found, done:cited:[]."""
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()
    repo_id = _seed_db_repo()

    client = TestClient(app)
    resp = client.post(
        "/api/chat/stream",
        json={"repo_id": repo_id, "question": "What is the capital of France?"},
    )
    assert resp.status_code == 200
    events = _parse_sse_events(resp.text)
    assert events == [
        {"type": "sources", "sources": []},
        {"type": "token", "text": NOT_FOUND_ANSWER},
        {"type": "done", "cited": []},
    ]


class _StreamingFakeChatModel(GenericFakeChatModel):
    """Test-only fake chat model that streams word-by-word chunks."""

    def _stream(self, messages, stop=None, run_manager=None, **kwargs) -> Iterator:
        response = self._generate(messages, stop=stop, run_manager=run_manager, **kwargs)
        text = response.generations[0].message.content
        for part in text.split(" "):
            yield ChatGenerationChunk(message=AIMessageChunk(content=part + " "))


def test_stream_two_turn_history_and_citation_filtering(
    isolated_stream_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify sources-first order, token streaming, two-turn condense, and citation check."""
    repo_id = _seed_db_repo()

    fake_responses = iter(
        [
            # Turn 1 answer (includes one real citation and one fabricated citation)
            AIMessage(content="Database URL is configured in [app/config.py:1-10] and not [fake/nope.py:1-3]."),
            # Turn 2 condense_question rewrite
            AIMessage(content="How is database_url used by get_db_connection in app/db.py?"),
            # Turn 2 answer
            AIMessage(content="get_db_connection reads database_url in [app/db.py:15-25]."),
        ]
    )
    monkeypatch.setattr(
        "app.services.rag_chain.get_llm",
        lambda: _StreamingFakeChatModel(messages=fake_responses),
    )

    client = TestClient(app)

    # Turn 1 (empty history -> no condense step)
    t0 = time.perf_counter()
    r1 = client.post(
        "/api/chat/stream",
        json={"repo_id": repo_id, "question": "Where is the database configured?"},
    )
    t1_elapsed = time.perf_counter() - t0
    assert r1.status_code == 200
    events_1 = _parse_sse_events(r1.text)
    assert events_1[0]["type"] == "sources"
    assert len(events_1[0]["sources"]) >= 1
    token_events_1 = [e for e in events_1 if e["type"] == "token"]
    assert len(token_events_1) > 1
    assert events_1[-1]["type"] == "done"
    # Fabricated [fake/nope.py:1-3] must be dropped from done.cited
    assert events_1[-1]["cited"] == [
        {"file_path": "app/config.py", "start_line": 1, "end_line": 10}
    ]

    # Turn 2 (non-empty history -> triggers condense_question)
    history = [
        {"role": "user", "content": "Where is the database configured?"},
        {
            "role": "assistant",
            "content": "Database URL is configured in [app/config.py:1-10].",
        },
    ]
    t1 = time.perf_counter()
    r2 = client.post(
        "/api/chat/stream",
        json={
            "repo_id": repo_id,
            "question": "And how is that connection used?",
            "history": history,
        },
    )
    t2_elapsed = time.perf_counter() - t1
    assert r2.status_code == 200
    events_2 = _parse_sse_events(r2.text)
    assert events_2[0]["type"] == "sources"
    assert events_2[-1] == {
        "type": "done",
        "cited": [{"file_path": "app/db.py", "start_line": 15, "end_line": 25}],
    }
    print(f"\n[SSE Timing (offline fake LLM)] turn1={t1_elapsed:.3f}s turn2={t2_elapsed:.3f}s")
    print(f"[Raw SSE Sample]\n{r1.text.strip()}")
