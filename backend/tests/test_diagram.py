"""Unit and API tests for Phase 9: Mermaid diagram generation engine."""

from pathlib import Path

from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
import pytest

from app.config import get_settings
from app.main import app
from app.services import diagram_chain


@pytest.fixture
def isolated_diagram_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Use a temporary FAISS_INDEX_DIR for isolated diagram tests."""
    index_dir = tmp_path / "faiss_indexes"
    monkeypatch.setenv("FAISS_INDEX_DIR", str(index_dir))
    get_settings.cache_clear()
    yield index_dir
    get_settings.cache_clear()


class _FakeStore:
    """Minimal FAISS store stand-in returning predetermined (Document, score) pairs."""

    def __init__(self, pairs: list[tuple[Document, float]]) -> None:
        self._pairs = pairs
        self.queries_seen: list[str] = []

    def similarity_search_with_score(
        self, query: str, k: int = 6
    ) -> list[tuple[Document, float]]:
        self.queries_seen.append(query)
        ranked = sorted(self._pairs, key=lambda item: item[1])
        return ranked[:k]


def _make_doc(file_path: str, start_line: int, end_line: int, content: str) -> Document:
    """Helper to build a LangChain Document with chunk metadata."""
    return Document(
        page_content=content,
        metadata={
            "file_path": file_path,
            "start_line": start_line,
            "end_line": end_line,
            "language": "Python",
        },
    )


def test_sequence_without_focus_returns_422(isolated_diagram_env: Path) -> None:
    """Sequence mode without a non-empty focus must return 422."""
    client = TestClient(app)

    resp_missing = client.post(
        "/api/generate-diagram",
        json={"repo_id": "0123456789ab", "mode": "sequence"},
    )
    assert resp_missing.status_code == 422
    assert resp_missing.json()["error"]["code"] == "MISSING_FOCUS"

    resp_blank = client.post(
        "/api/generate-diagram",
        json={"repo_id": "0123456789ab", "mode": "sequence", "focus": "   "},
    )
    assert resp_blank.status_code == 422
    assert resp_blank.json()["error"]["code"] == "MISSING_FOCUS"


def test_unknown_repo_returns_404(isolated_diagram_env: Path) -> None:
    """Missing or invalid repo_id returns 404 REPO_NOT_FOUND."""
    client = TestClient(app)

    resp = client.post(
        "/api/generate-diagram",
        json={"repo_id": "0123456789ab", "mode": "architecture"},
    )
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "REPO_NOT_FOUND"


def test_retrieval_boosts_matching_paths_and_caps_chunks_and_chars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mode-specific retrieval deduplicates, boosts matching paths, and caps at 12/9000."""
    # Create 15 docs: 14 non-model docs with slightly better raw distance (0.80),
    # and 1 models.py doc at 0.82 (within top k=6) that should be boosted (0.82 - 0.35 = 0.47).
    pairs: list[tuple[Document, float]] = [
        (
            _make_doc(f"src/utils_{i}.py", 1, 20, "x" * 1000),
            0.80 + i * 0.01,
        )
        for i in range(14)
    ]
    pairs.append((_make_doc("app/models.py", 1, 30, "class User: pass"), 0.82))

    fake_store = _FakeStore(pairs)
    monkeypatch.setattr(diagram_chain, "load_index", lambda _repo_id: fake_store)

    docs = diagram_chain.retrieve_for_diagram("0123456789ab", "er")

    assert len(fake_store.queries_seen) == 4
    assert docs[0].metadata["file_path"] == "app/models.py"
    assert len(docs) <= diagram_chain.MAX_CHUNKS
    total_chars = sum(len(d.page_content) for d in docs)
    assert total_chars <= diagram_chain.MAX_CONTEXT_CHARS


@pytest.mark.parametrize(
    ("mode", "focus", "expected_mermaid"),
    [
        ("architecture", None, "flowchart TD\n    Main[\"main.py\"] --> Router[\"api.py\"]"),
        (
            "sequence",
            "user login",
            "sequenceDiagram\n    Client->>AuthRoute: POST /login\n    AuthRoute-->>Client: 200 OK",
        ),
        ("er", None, "erDiagram\n    USER {\n        int id PK\n        string email\n    }"),
        ("usecase", None, "flowchart LR\n    User[\"User\"] --> Login[\"POST /login\"]"),
    ],
)
def test_all_four_diagram_modes_succeed(
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    focus: str | None,
    expected_mermaid: str,
) -> None:
    """All four diagram modes return valid response payloads with sources and timing."""
    fake_store = _FakeStore(
        [
            (_make_doc("app/main.py", 1, 25, "app = FastAPI()"), 0.5),
            (_make_doc("app/models.py", 10, 40, "class User: id: int"), 0.6),
        ]
    )
    monkeypatch.setattr(diagram_chain, "load_index", lambda _repo_id: fake_store)
    monkeypatch.setattr(
        diagram_chain,
        "get_llm",
        lambda: RunnableLambda(lambda _msgs: AIMessage(content=expected_mermaid)),
    )

    client = TestClient(app)
    payload: dict[str, str] = {"repo_id": "0123456789ab", "mode": mode}
    if focus is not None:
        payload["focus"] = focus

    resp = client.post("/api/generate-diagram", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["mode"] == mode
    assert body["mermaid"] == expected_mermaid
    assert isinstance(body["generation_seconds"], float)
    assert body["generation_seconds"] >= 0
    assert len(body["sources"]) == 2
    expected_first_path = "app/models.py" if mode == "er" else "app/main.py"
    assert body["sources"][0]["file_path"] == expected_first_path


def test_insufficient_context_returns_422(monkeypatch: pytest.MonkeyPatch) -> None:
    """When LLM outputs NOT_ENOUGH_CONTEXT, API returns 422 INSUFFICIENT_CONTEXT."""
    fake_store = _FakeStore(
        [(_make_doc("README.md", 1, 10, "A simple CLI tool"), 0.5)]
    )
    monkeypatch.setattr(diagram_chain, "load_index", lambda _repo_id: fake_store)
    monkeypatch.setattr(
        diagram_chain,
        "get_llm",
        lambda: RunnableLambda(lambda _msgs: AIMessage(content="NOT_ENOUGH_CONTEXT")),
    )

    client = TestClient(app)
    resp = client.post(
        "/api/generate-diagram",
        json={"repo_id": "0123456789ab", "mode": "er"},
    )
    assert resp.status_code == 422
    assert resp.json()["error"] == {
        "code": "INSUFFICIENT_CONTEXT",
        "message": "No database models were found in the indexed repository.",
    }
