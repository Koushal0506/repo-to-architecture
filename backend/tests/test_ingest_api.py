"""API integration tests for /api/ingest, /api/repos, Swagger, and error handling."""

import json
from pathlib import Path
import time

from fastapi.testclient import TestClient
import pytest

from app.config import get_settings
from app.main import app
from app.services.jobs import cleanup_expired_jobs, create_job, update_job


@pytest.fixture
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Use a temporary FAISS_INDEX_DIR for each test."""
    index_dir = tmp_path / "faiss_indexes"
    monkeypatch.setenv("FAISS_INDEX_DIR", str(index_dir))
    get_settings.cache_clear()
    yield index_dir
    get_settings.cache_clear()


def _poll_until_terminal(client: TestClient, job_id: str, timeout: float = 120.0) -> dict:
    """Poll GET /api/ingest/{job_id} until status is 'done' or 'error'."""
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        resp = client.get(f"/api/ingest/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in ("done", "error"):
            return data
        time.sleep(0.25)
    raise TimeoutError(f"Job {job_id} did not finish within {timeout}s")


def test_swagger_docs_and_health(isolated_env: Path) -> None:
    """Swagger UI (/docs), OpenAPI JSON, and /api/health must return 200."""
    client = TestClient(app)
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    health = client.get("/api/health")
    assert health.status_code == 200
    health_data = health.json()
    assert health_data["status"] == "ok"
    assert health_data["version"] == "0.1.0"
    assert isinstance(health_data["embedding_loaded"], bool)
    assert health_data["llm_provider"] in ("groq", "gemini")
    assert isinstance(health_data["llm_configured"], bool)


def test_invalid_url_and_strict_body_validation(isolated_env: Path) -> None:
    """Invalid URLs, extra fields, and oversized bodies must return unified error shape."""
    client = TestClient(app)

    bad_url_resp = client.post("/api/ingest", json={"url": "http://localhost/evil/repo"})
    assert bad_url_resp.status_code == 400
    body = bad_url_resp.json()
    assert body["error"]["code"] == "INVALID_URL"
    print(f"\n[Invalid URL JSON] {json.dumps(body)}")

    extra_field_resp = client.post(
        "/api/ingest",
        json={"url": "https://github.com/octocat/Hello-World", "unexpected": True},
    )
    assert extra_field_resp.status_code == 400
    assert extra_field_resp.json()["error"]["code"] == "INVALID_URL"

    oversized_body = {"url": "https://github.com/octocat/" + ("a" * 9000)}
    too_big_resp = client.post("/api/ingest", json=oversized_body)
    assert too_big_resp.status_code == 413
    assert too_big_resp.json()["error"]["code"] == "INVALID_URL"


def test_unknown_job_and_repo_return_unified_error(isolated_env: Path) -> None:
    """Unknown job_id or repo_id must return 404 in the unified error shape."""
    client = TestClient(app)

    job_resp = client.get("/api/ingest/nonexistentjob123")
    assert job_resp.status_code == 404
    assert job_resp.json()["error"]["code"] == "REPO_NOT_FOUND"

    repo_resp = client.get("/api/repos/0123456789ab")
    assert repo_resp.status_code == 404
    assert repo_resp.json()["error"]["code"] == "REPO_NOT_FOUND"

    bad_repo_resp = client.get("/api/repos/not-hex")
    assert bad_repo_resp.status_code == 400
    assert bad_repo_resp.json()["error"]["code"] == "INVALID_URL"


def test_job_ttl_cleanup(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Finished jobs older than job_ttl_seconds are removed from memory."""
    monkeypatch.setenv("JOB_TTL_SECONDS", "10")
    get_settings.cache_clear()

    jid = create_job(repo_id="0123456789ab")
    update_job(jid, status="done", progress_message="ok", finished=True)
    removed = cleanup_expired_jobs(now=time.time() + 20)
    assert removed >= 1


def test_oversized_repo_returns_repo_too_large(
    isolated_env: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Repos exceeding MAX_REPO_SIZE_MB must fail with REPO_TOO_LARGE."""
    monkeypatch.setenv("MAX_REPO_SIZE_MB", "0")
    get_settings.cache_clear()

    client = TestClient(app)
    resp = client.post("/api/ingest", json={"url": "https://github.com/pallets/itsdangerous"})
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    result = _poll_until_terminal(client, job_id)
    print(f"\n[Oversized Repo JSON] {json.dumps(result)}")
    assert result["status"] == "error"
    assert result["error"]["code"] == "REPO_TOO_LARGE"


@pytest.mark.network
def test_nonexistent_repo_returns_repo_not_found(isolated_env: Path) -> None:
    """A nonexistent GitHub repo must fail with REPO_NOT_FOUND."""
    client = TestClient(app)
    resp = client.post(
        "/api/ingest",
        json={"url": "https://github.com/octocat/this-repo-does-not-exist-999999"},
    )
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    result = _poll_until_terminal(client, job_id)
    print(f"\n[Nonexistent Repo JSON] {json.dumps(result)}")
    assert result["status"] == "error"
    assert result["error"]["code"] == "REPO_NOT_FOUND"


@pytest.mark.network
def test_valid_small_repo_ingest_and_cache_hit(isolated_env: Path) -> None:
    """Ingest a real small repo (<150 files), verify stats, then re-ingest for cache hit."""
    client = TestClient(app)
    repo_url = "https://github.com/pallets/itsdangerous"

    # First ingest (cold)
    t0 = time.perf_counter()
    post_resp = client.post("/api/ingest", json={"url": repo_url})
    assert post_resp.status_code == 202
    job_id_1 = post_resp.json()["job_id"]

    result_1 = _poll_until_terminal(client, job_id_1)
    cold_wall = time.perf_counter() - t0
    print(f"\n[Cold Ingest JSON] ({cold_wall:.2f}s) {json.dumps(result_1)}")

    assert result_1["status"] == "done"
    assert result_1["repo_id"] is not None
    stats_1 = result_1["stats"]
    assert stats_1["total_files"] > 0
    assert stats_1["total_files"] < 150
    assert stats_1["total_chunks"] > 0
    assert stats_1["cached"] is False
    assert stats_1["ingestion_seconds"] > 0
    assert len(stats_1["commit_sha"]) == 40

    # Verify /api/repos and /api/repos/{repo_id}
    repos_resp = client.get("/api/repos")
    assert repos_resp.status_code == 200
    repos = repos_resp.json()
    assert len(repos) == 1
    assert repos[0]["repo_id"] == result_1["repo_id"]

    meta_resp = client.get(f"/api/repos/{result_1['repo_id']}")
    assert meta_resp.status_code == 200
    assert meta_resp.json()["commit_sha"] == stats_1["commit_sha"]

    # Second ingest (same URL & commit -> cache hit)
    t1 = time.perf_counter()
    post_resp_2 = client.post("/api/ingest", json={"url": repo_url})
    assert post_resp_2.status_code == 202
    job_id_2 = post_resp_2.json()["job_id"]

    result_2 = _poll_until_terminal(client, job_id_2)
    warm_wall = time.perf_counter() - t1
    print(f"[Cache Hit JSON] ({warm_wall:.2f}s) {json.dumps(result_2)}")

    assert result_2["status"] == "done"
    assert result_2["stats"]["cached"] is True
    assert result_2["stats"]["commit_sha"] == stats_1["commit_sha"]
    assert warm_wall < cold_wall
