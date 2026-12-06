"""Safe shallow-cloning and cleanup for untrusted public GitHub repos."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile

import git
import httpx

from app.config import get_settings
from app.services.url_validator import parse_github_url


class RepoIngestionError(Exception):
    """Base error for repository ingestion failures."""


class RepoNotFound(RepoIngestionError):
    """Raised when the repository does not exist or is private."""


class RepoTooLarge(RepoIngestionError):
    """Raised when the repository exceeds the configured size limit."""


class CloneTimeout(RepoIngestionError):
    """Raised when git clone exceeds the configured timeout."""


class CloneFailed(RepoIngestionError):
    """Raised when git clone fails for any other reason."""


def _handle_remove_readonly(func, path: str, _exc_info) -> None:
    """Clear read-only attributes on Windows (.git pack/index files) and retry."""
    os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    func(path)


def cleanup_dir(path: str | Path) -> None:
    """Robustly delete a temporary directory, including read-only .git files."""
    if not path:
        return
    target = str(path)
    if not os.path.exists(target):
        return

    if sys.version_info >= (3, 12):
        shutil.rmtree(target, onexc=_handle_remove_readonly)
    else:
        shutil.rmtree(target, onerror=_handle_remove_readonly)


def _check_repo_size_api(
    owner: str,
    repo: str,
    max_size_mb: int,
    timeout_seconds: float,
) -> None:
    """Best-effort size pre-check via the hardcoded GitHub REST API host.

    Rejects early if the repo is missing/private (404) or exceeds max_size_mb.
    If the API fails or is rate-limited, returns silently so the post-clone
    disk check enforces the limit.
    """
    api_url = f"https://api.github.com/repos/{owner}/{repo}"
    try:
        response = httpx.get(
            api_url,
            timeout=timeout_seconds,
            headers={"Accept": "application/vnd.github+json"},
            follow_redirects=False,
        )
    except httpx.HTTPError:
        return

    if response.status_code == 404:
        raise RepoNotFound("Repository not found or is private.")

    if response.status_code != 200:
        # Rate-limited (403/429) or transient error: fall back to post-clone check.
        return

    try:
        data = response.json()
    except ValueError:
        return

    size_kb = data.get("size")
    if isinstance(size_kb, (int, float)) and size_kb > max_size_mb * 1024:
        raise RepoTooLarge(
            f"Repository size ({size_kb / 1024:.1f} MB) exceeds the "
            f"{max_size_mb} MB limit."
        )


def _check_cloned_size(repo_path: str, max_size_mb: int) -> None:
    """Sum file sizes outside .git (without following symlinks) and enforce limit."""
    max_bytes = max_size_mb * 1024 * 1024
    total_bytes = 0

    for root, dirs, files in os.walk(repo_path, followlinks=False):
        # Exclude .git metadata from source size calculation.
        dirs[:] = [d for d in dirs if d != ".git"]
        for filename in files:
            file_path = os.path.join(root, filename)
            if os.path.islink(file_path):
                continue
            total_bytes += os.path.getsize(file_path)
            if total_bytes > max_bytes:
                raise RepoTooLarge(
                    f"Cloned repository exceeds the {max_size_mb} MB limit."
                )


def _classify_git_error(exc: git.exc.GitCommandError) -> RepoIngestionError:
    """Map a GitPython command error to a user-friendly ingestion exception."""
    detail = f"{exc.stderr or ''} {exc.stdout or ''} {exc}".lower()

    if "timed out" in detail or "kill" in detail or exc.status in (-9, 137):
        return CloneTimeout("Cloning repository timed out. Please try a smaller repo.")

    if (
        "repository not found" in detail
        or "could not read username" in detail
        or "authentication failed" in detail
        or "returned error: 404" in detail
        or "returned error: 403" in detail
    ):
        return RepoNotFound("Repository not found or is private.")

    return CloneFailed("Failed to clone repository. Please verify the URL and try again.")


def clone_repo(url: str) -> tuple[str, str]:
    """Validate and shallow-clone a public GitHub repo into a temp directory.

    Returns (temp_dir_path, head_commit_sha). The caller is responsible for
    calling cleanup_dir(temp_dir_path), or using the cloned_repo() context manager.
    """
    settings = get_settings()
    owner, repo_name, canonical_url = parse_github_url(url)

    _check_repo_size_api(
        owner=owner,
        repo=repo_name,
        max_size_mb=settings.max_repo_size_mb,
        timeout_seconds=settings.github_api_timeout_seconds,
    )

    temp_dir = tempfile.mkdtemp(prefix="repo_arch_")
    repo: git.Repo | None = None
    try:
        clone_kwargs: dict = {
            "depth": 1,
            "single_branch": True,
            "no_recurse_submodules": True,
            "env": {"GIT_TERMINAL_PROMPT": "0"},
        }
        if sys.platform != "win32":
            # GitPython's kill_after_timeout is only supported on POSIX systems.
            clone_kwargs["kill_after_timeout"] = settings.clone_timeout_seconds
            repo = git.Repo.clone_from(canonical_url, temp_dir, **clone_kwargs)
        else:
            # On Windows, enforce timeout with a worker thread around Repo.clone_from.
            executor = ThreadPoolExecutor(max_workers=1)
            future = executor.submit(
                git.Repo.clone_from, canonical_url, temp_dir, **clone_kwargs
            )
            try:
                repo = future.result(timeout=settings.clone_timeout_seconds)
                executor.shutdown(wait=True)
            except FuturesTimeoutError as exc:
                executor.shutdown(wait=False, cancel_futures=True)
                raise CloneTimeout(
                    "Cloning repository timed out. Please try a smaller repo."
                ) from exc

        commit_sha = repo.head.commit.hexsha
        # Close GitPython handles before size check / potential cleanup on Windows.
        repo.close()
        repo = None

        _check_cloned_size(temp_dir, settings.max_repo_size_mb)
        return temp_dir, commit_sha
    except git.exc.GitCommandError as exc:
        if repo is not None:
            repo.close()
        cleanup_dir(temp_dir)
        raise _classify_git_error(exc) from exc
    except RepoIngestionError:
        if repo is not None:
            repo.close()
        cleanup_dir(temp_dir)
        raise
    except Exception as exc:
        if repo is not None:
            repo.close()
        cleanup_dir(temp_dir)
        raise CloneFailed("Unexpected error while cloning repository.") from exc


@contextmanager
def cloned_repo(url: str) -> Iterator[tuple[str, str]]:
    """Context manager that clones a repository and always deletes the temp dir."""
    path, commit_sha = clone_repo(url)
    try:
        yield path, commit_sha
    finally:
        cleanup_dir(path)
