"""Tests for Phase 14: stored source files, /files, /file allow-list, and traversal blocking."""

from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from langchain_core.documents import Document
import pytest

from app.config import get_settings
from app.main import app
from app.services.vector_store import build_index


@pytest.fixture
def isolated_source_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Use a temporary FAISS_INDEX_DIR for isolated source-file tests."""
    index_dir = tmp_path / "faiss_indexes"
    monkeypatch.setenv("FAISS_INDEX_DIR", str(index_dir))
    get_settings.cache_clear()
    yield index_dir
    get_settings.cache_clear()


def _seed_repo(repo_id: str, with_sources: bool = True) -> None:
    docs = [
        Document(
            page_content="def hello():\n    return 'world'\n",
            metadata={"file_path": "src/main.py", "start_line": 1, "end_line": 2, "language": "Python"},
        )
    ]
    meta = {
        "repo_url": "https://github.com/octocat/demo",
        "repo_name": "octocat/demo",
        "commit_sha": "abc1234",
        "stats": {"total_files": 2, "total_chunks": 1, "languages": {"Python": 1, "Markdown": 1}},
        "files": [
            {"path": "src/main.py", "language": "Python", "size": 31},
            {"path": "README.md", "language": "Markdown", "size": 12},
        ],
    }
    source_files = None
    if with_sources:
        source_files = [
            SimpleNamespace(path="src/main.py", language="Python", content="def hello():\n    return 'world'\n"),
            SimpleNamespace(path="README.md", language="Markdown", content="# Demo Repo\n"),
        ]
    build_index(repo_id, docs, meta, source_files=source_files)


def test_list_files_and_read_allowed_file(isolated_source_env: Path) -> None:
    repo_id = "0123456789ab"
    _seed_repo(repo_id, with_sources=True)
    client = TestClient(app)

    files_resp = client.get(f"/api/repos/{repo_id}/files")
    assert files_resp.status_code == 200
    assert files_resp.json() == [
        {"path": "src/main.py", "language": "Python", "size": 31},
        {"path": "README.md", "language": "Markdown", "size": 12},
    ]

    file_resp = client.get(f"/api/repos/{repo_id}/file", params={"path": "src/main.py"})
    assert file_resp.status_code == 200
    assert file_resp.json() == {
        "path": "src/main.py",
        "language": "Python",
        "content": "def hello():\n    return 'world'\n",
        "line_count": 2,
    }


@pytest.mark.parametrize(
    "bad_path",
    [
        "../../etc/passwd",
        "../../../windows/win.ini",
        "/etc/passwd",
        "src/../../secret.txt",
        r"src\main.py",
        r"..\..\etc\passwd",
        "%2e%2e%2fetc%2fpasswd",
        "src/%2e%2e/main.py",
        "not_in_allow_list.py",
        "",
    ],
)
def test_path_traversal_and_unlisted_paths_blocked(
    isolated_source_env: Path,
    bad_path: str,
) -> None:
    repo_id = "0123456789ab"
    _seed_repo(repo_id, with_sources=True)
    client = TestClient(app)

    resp = client.get(f"/api/repos/{repo_id}/file", params={"path": bad_path})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "INVALID_PATH"


def test_pre_phase14_index_without_stored_sources_returns_friendly_message(
    isolated_source_env: Path,
) -> None:
    repo_id = "abcdef012345"
    _seed_repo(repo_id, with_sources=False)
    client = TestClient(app)

    resp = client.get(f"/api/repos/{repo_id}/file", params={"path": "src/main.py"})
    assert resp.status_code == 409
    assert resp.json()["error"] == {
        "code": "SOURCE_NOT_AVAILABLE",
        "message": "Re-index this repository to enable source viewing.",
    }
