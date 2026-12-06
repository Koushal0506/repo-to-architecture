"""Tests for safe shallow-cloning, size limits, and guaranteed cleanup."""

import os
from pathlib import Path
import re
import stat
import tempfile
from unittest.mock import MagicMock

import httpx
import pytest

from app.services import ingestor
from app.services.ingestor import (
    RepoNotFound,
    RepoTooLarge,
    cleanup_dir,
    clone_repo,
    cloned_repo,
)


def test_api_precheck_rejects_large_repo(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {"size": 100 * 1024}  # 100 MB in KB

    monkeypatch.setattr(ingestor.httpx, "get", lambda *a, **kw: fake_resp)

    with pytest.raises(RepoTooLarge):
        ingestor._check_repo_size_api("octocat", "Hello-World", max_size_mb=50, timeout_seconds=2.0)


def test_api_precheck_rejects_404(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_resp = MagicMock()
    fake_resp.status_code = 404

    monkeypatch.setattr(ingestor.httpx, "get", lambda *a, **kw: fake_resp)

    with pytest.raises(RepoNotFound):
        ingestor._check_repo_size_api("octocat", "does-not-exist", max_size_mb=50, timeout_seconds=2.0)


def test_api_precheck_ignores_rate_limit_and_network_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rate_limited = MagicMock()
    rate_limited.status_code = 403
    monkeypatch.setattr(ingestor.httpx, "get", lambda *a, **kw: rate_limited)
    ingestor._check_repo_size_api("octocat", "Hello-World", max_size_mb=50, timeout_seconds=2.0)

    def raise_connect_error(*_args, **_kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(ingestor.httpx, "get", raise_connect_error)
    ingestor._check_repo_size_api("octocat", "Hello-World", max_size_mb=50, timeout_seconds=2.0)


def test_post_clone_size_limit_and_cleanup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ingestor, "_check_repo_size_api", lambda **_kw: None)

    class FakeSettings:
        max_repo_size_mb = 1
        clone_timeout_seconds = 10
        github_api_timeout_seconds = 2.0

    monkeypatch.setattr(ingestor, "get_settings", lambda: FakeSettings())

    captured_dir: dict[str, str] = {}

    def fake_clone_from(_url: str, to_path: str, **_kwargs):
        captured_dir["path"] = to_path
        # Create a 2 MB file outside .git (exceeds 1 MB limit).
        Path(to_path, "big.bin").write_bytes(b"x" * (2 * 1024 * 1024))
        fake_repo = MagicMock()
        fake_repo.head.commit.hexsha = "a" * 40
        return fake_repo

    monkeypatch.setattr(ingestor.git.Repo, "clone_from", fake_clone_from)

    with pytest.raises(RepoTooLarge):
        clone_repo("https://github.com/octocat/Hello-World")

    # Temp directory must be cleaned up after RepoTooLarge.
    assert not os.path.exists(captured_dir["path"])


def test_cleanup_dir_handles_readonly_files() -> None:
    temp_dir = tempfile.mkdtemp(prefix="repo_arch_test_")
    git_dir = Path(temp_dir, ".git", "objects")
    git_dir.mkdir(parents=True)
    ro_file = git_dir / "pack.idx"
    ro_file.write_text("readonly-content", encoding="utf-8")
    os.chmod(ro_file, stat.S_IREAD)

    cleanup_dir(temp_dir)
    assert not os.path.exists(temp_dir)


def test_cloned_repo_cleans_up_on_forced_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    temp_dir = tempfile.mkdtemp(prefix="repo_arch_ctx_")
    monkeypatch.setattr(ingestor, "clone_repo", lambda _url: (temp_dir, "b" * 40))

    with pytest.raises(RuntimeError, match="forced failure"):
        with cloned_repo("https://github.com/octocat/Hello-World") as (path, sha):
            assert path == temp_dir
            assert sha == "b" * 40
            assert os.path.exists(path)
            raise RuntimeError("forced failure")

    assert not os.path.exists(temp_dir)


@pytest.mark.network
def test_real_shallow_clone_and_cleanup_with_exception() -> None:
    test_url = "https://github.com/octocat/Hello-World"

    with cloned_repo(test_url) as (repo_path, commit_sha):
        assert os.path.isdir(repo_path)
        assert re.fullmatch(r"[0-9a-f]{40}", commit_sha) is not None
        saved_path = repo_path

    assert not os.path.exists(saved_path)

    # Also verify real .git temp dir cleanup when an exception occurs inside the block.
    with pytest.raises(RuntimeError, match="forced post-clone error"):
        with cloned_repo(test_url) as (repo_path, _commit_sha):
            saved_err_path = repo_path
            assert os.path.isdir(saved_err_path)
            raise RuntimeError("forced post-clone error")

    assert not os.path.exists(saved_err_path)
