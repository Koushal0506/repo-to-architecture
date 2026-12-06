"""Tests for Phase 19: check-update, atomic re-index, and delete repository."""

from pathlib import Path
from types import SimpleNamespace
import time

from fastapi.testclient import TestClient
from langchain_core.documents import Document
import pytest

from app.config import get_settings
from app.main import app
from app.middleware import limiter
from app.routers import ingest as ingest_router
from app.services.ingestor import CloneFailed
from app.services.vector_store import build_index, get_meta, index_exists


@pytest.fixture
def isolated_lifecycle_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    index_dir = tmp_path / "faiss_indexes"
    monkeypatch.setenv("FAISS_INDEX_DIR", str(index_dir))
    get_settings.cache_clear()
    limiter.reset()
    yield index_dir
    limiter.reset()
    get_settings.cache_clear()


def _seed_repo(repo_id: str, commit_sha: str = "1111111") -> None:
    docs = [
        Document(
            page_content="def v1(): return 1\n",
            metadata={"file_path": "app.py", "start_line": 1, "end_line": 1, "language": "Python"},
        )
    ]
    meta = {
        "repo_url": "https://github.com/octocat/Hello-World",
        "repo_name": "octocat/Hello-World",
        "commit_sha": commit_sha,
        "stats": {"total_files": 1, "total_chunks": 1, "languages": {"Python": 1}, "ingestion_seconds": 0.5, "commit_sha": commit_sha, "truncated": False, "cached": False},
        "files": [{"path": "app.py", "language": "Python", "size": 20}],
    }
    sources = [SimpleNamespace(path="app.py", language="Python", content="def v1(): return 1\n")]
    build_index(repo_id, docs, meta, source_files=sources)


def _poll(client: TestClient, job_id: str) -> dict:
    for _ in range(40):
        resp = client.get(f"/api/ingest/{job_id}").json()
        if resp["status"] in ("done", "error"):
            return resp
        time.sleep(0.1)
    raise TimeoutError("Job did not finish")


def test_check_update_compares_indexed_and_remote_sha(
    isolated_lifecycle_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_id = "0123456789ab"
    _seed_repo(repo_id, commit_sha="1111111")
    client = TestClient(app)

    monkeypatch.setattr(ingest_router, "_fetch_remote_head_sha", lambda _u: "1111111")
    r_same = client.get(f"/api/repos/{repo_id}/check-update")
    assert r_same.status_code == 200
    assert r_same.json() == {
        "up_to_date": True,
        "indexed_sha": "1111111",
        "remote_sha": "1111111",
    }

    monkeypatch.setattr(ingest_router, "_fetch_remote_head_sha", lambda _u: "2222222")
    r_diff = client.get(f"/api/repos/{repo_id}/check-update")
    assert r_diff.status_code == 200
    assert r_diff.json() == {
        "up_to_date": False,
        "indexed_sha": "1111111",
        "remote_sha": "2222222",
    }


def test_reindex_unchanged_and_atomic_preservation_on_failure(
    isolated_lifecycle_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_id = "0123456789ab"
    _seed_repo(repo_id, commit_sha="1111111")
    client = TestClient(app)

    # Unchanged SHA with force=false returns immediately from cache.
    monkeypatch.setattr(ingest_router, "_fetch_remote_head_sha", lambda _u: "1111111")
    r1 = client.post(f"/api/repos/{repo_id}/reindex", json={"force": False})
    assert r1.status_code == 202
    j1 = _poll(client, r1.json()["job_id"])
    assert j1["status"] == "done"
    assert j1["stats"]["cached"] is True

    # Failed reindex (force=true) must keep old index intact.
    def _fail_clone(_url: str):
        raise CloneFailed("Simulated clone failure")

    monkeypatch.setattr(ingest_router, "cloned_repo", _fail_clone)
    r2 = client.post(f"/api/repos/{repo_id}/reindex", json={"force": True})
    assert r2.status_code == 202
    j2 = _poll(client, r2.json()["job_id"])
    assert j2["status"] == "error"
    assert index_exists(repo_id)
    assert get_meta(repo_id)["commit_sha"] == "1111111"


def test_delete_repo_removes_index_and_returns_404_when_missing(
    isolated_lifecycle_env: Path,
) -> None:
    repo_id = "0123456789ab"
    _seed_repo(repo_id)
    client = TestClient(app)

    d1 = client.delete(f"/api/repos/{repo_id}")
    assert d1.status_code == 200
    assert d1.json() == {"deleted": True, "repo_id": repo_id}
    assert not index_exists(repo_id)

    d2 = client.delete(f"/api/repos/{repo_id}")
    assert d2.status_code == 404
    assert d2.json()["error"]["code"] == "REPO_NOT_FOUND"
