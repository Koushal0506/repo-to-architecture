"""API routes for repository ingestion, job polling, and indexed repo listing."""

import logging
import os
import subprocess
import time
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Body, Request, status
import git

from app.config import get_settings
from app.middleware import limiter

from app.schemas import (
    CheckUpdateResponse,
    DeleteRepoResponse,
    IngestAcceptedResponse,
    IngestJobResponse,
    IngestRequest,
    ReindexRequest,
    RepoFileContentResponse,
    RepoFileItem,
    RepoListItem,
)
from app.services.chunker import chunk_files
from app.services.file_filter import NoSourceFilesFound, collect_source_files
from app.services.ingestor import (
    CloneFailed,
    CloneTimeout,
    RepoNotFound,
    RepoTooLarge,
    cloned_repo,
)
from app.services.jobs import (
    create_job,
    get_ingest_semaphore,
    get_job,
    get_repo_lock,
    update_job,
)
from app.services.url_validator import InvalidRepoURL, parse_github_url
from app.services.vector_store import (
    IndexNotFound,
    InvalidSourcePathError,
    SourceNotStoredError,
    build_index,
    delete_index,
    get_meta,
    get_repo_file_content,
    get_repo_files,
    has_stored_sources,
    is_cached,
    list_repos,
    make_repo_id,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["Ingestion"])


class APIError(Exception):
    """Structured API error rendered into {"error": {"code", "message"}}."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def _fetch_remote_head_sha(canonical_url: str) -> str | None:
    """Best-effort lightweight check of the remote HEAD commit SHA via ls-remote."""
    try:
        env = dict(os.environ)
        env["GIT_TERMINAL_PROMPT"] = "0"
        proc = subprocess.run(
            ["git", "ls-remote", canonical_url, "HEAD"],
            capture_output=True,
            text=True,
            timeout=5.0,
            env=env,
            check=True,
        )
        output = proc.stdout
    except Exception:
        return None

    for line in output.splitlines():
        parts = line.strip().split()
        if parts:
            return parts[0]
    return None


def _build_cached_stats(
    meta: dict[str, Any],
    commit_sha: str,
    elapsed_seconds: float,
) -> dict[str, Any]:
    """Construct IngestStats payload from cached meta.json."""
    saved_stats = meta.get("stats", {})
    return {
        "total_files": int(saved_stats.get("total_files", len(meta.get("files", [])))),
        "total_chunks": int(saved_stats.get("total_chunks", 0)),
        "languages": dict(saved_stats.get("languages", {})),
        "ingestion_seconds": round(elapsed_seconds, 3),
        "commit_sha": commit_sha,
        "truncated": bool(saved_stats.get("truncated", False)),
        "cached": True,
    }


def _run_ingest_pipeline(
    job_id: str,
    owner: str,
    repo_name: str,
    canonical_url: str,
    repo_id: str,
    force: bool = False,
) -> None:
    """Execute the full ingestion pipeline inside a worker thread."""
    started_at = time.perf_counter()
    semaphore = get_ingest_semaphore()
    repo_lock = get_repo_lock(repo_id)

    try:
        with semaphore, repo_lock:
            # Fast cache check using remote HEAD SHA before cloning anything.
            remote_sha = _fetch_remote_head_sha(canonical_url)
            if (
                not force
                and remote_sha
                and is_cached(repo_id, remote_sha)
                and has_stored_sources(repo_id)
            ):
                meta = get_meta(repo_id)
                elapsed = time.perf_counter() - started_at
                update_job(
                    job_id,
                    status="done",
                    progress_message="Loaded indexed repository from cache.",
                    repo_id=repo_id,
                    stats=_build_cached_stats(meta, remote_sha, elapsed),
                    finished=True,
                )
                return

            update_job(
                job_id,
                status="cloning",
                progress_message=f"Cloning {owner}/{repo_name}...",
            )
            with cloned_repo(canonical_url) as (repo_dir, commit_sha):
                if not force and is_cached(repo_id, commit_sha) and has_stored_sources(repo_id):
                    meta = get_meta(repo_id)
                    elapsed = time.perf_counter() - started_at
                    update_job(
                        job_id,
                        status="done",
                        progress_message="Loaded indexed repository from cache.",
                        repo_id=repo_id,
                        stats=_build_cached_stats(meta, commit_sha, elapsed),
                        finished=True,
                    )
                    return

                update_job(
                    job_id,
                    status="filtering",
                    progress_message="Filtering repository source files...",
                )
                filter_result = collect_source_files(repo_dir)

                update_job(
                    job_id,
                    status="chunking",
                    progress_message=f"Chunking {filter_result.stats.total_files} source files...",
                )
                docs = chunk_files(filter_result.files, repo_id=repo_id)
                if not docs:
                    raise NoSourceFilesFound(
                        "No non-empty source code chunks could be extracted."
                    )

                update_job(
                    job_id,
                    status="embedding",
                    progress_message=f"Embedding {len(docs)} code chunks...",
                )
                elapsed = round(time.perf_counter() - started_at, 3)
                stats_payload = {
                    "total_files": filter_result.stats.total_files,
                    "total_chunks": len(docs),
                    "languages": filter_result.stats.languages,
                    "ingestion_seconds": elapsed,
                    "commit_sha": commit_sha,
                    "truncated": filter_result.stats.truncated,
                    "cached": False,
                }
                meta_payload = {
                    "repo_url": canonical_url,
                    "repo_name": f"{owner}/{repo_name}",
                    "commit_sha": commit_sha,
                    "stats": stats_payload,
                    "files": [
                        {
                            "path": f.path,
                            "language": f.language,
                            "size": f.size_bytes,
                        }
                        for f in filter_result.files
                    ],
                }
                build_index(
                    repo_id,
                    docs,
                    meta_payload,
                    source_files=filter_result.files,
                )

            final_elapsed = round(time.perf_counter() - started_at, 3)
            stats_payload["ingestion_seconds"] = final_elapsed
            update_job(
                job_id,
                status="done",
                progress_message="Repository indexed successfully.",
                repo_id=repo_id,
                stats=stats_payload,
                finished=True,
            )
    except InvalidRepoURL as exc:
        update_job(
            job_id,
            status="error",
            progress_message="Invalid repository URL.",
            error={"code": "INVALID_URL", "message": str(exc)},
            finished=True,
        )
    except RepoNotFound as exc:
        update_job(
            job_id,
            status="error",
            progress_message="Repository not found.",
            error={"code": "REPO_NOT_FOUND", "message": str(exc)},
            finished=True,
        )
    except RepoTooLarge as exc:
        update_job(
            job_id,
            status="error",
            progress_message="Repository exceeds size limit.",
            error={"code": "REPO_TOO_LARGE", "message": str(exc)},
            finished=True,
        )
    except NoSourceFilesFound as exc:
        update_job(
            job_id,
            status="error",
            progress_message="No supported source files found.",
            error={"code": "NO_SOURCE_FILES", "message": str(exc)},
            finished=True,
        )
    except CloneTimeout as exc:
        update_job(
            job_id,
            status="error",
            progress_message="Repository clone timed out.",
            error={"code": "CLONE_TIMEOUT", "message": str(exc)},
            finished=True,
        )
    except CloneFailed as exc:
        logger.warning("Clone failed for job %s (%s): %s", job_id, canonical_url, exc)
        update_job(
            job_id,
            status="error",
            progress_message="Failed to clone repository.",
            error={"code": "INTERNAL", "message": str(exc)},
            finished=True,
        )
    except Exception:
        logger.exception("Unexpected error during ingestion job %s", job_id)
        update_job(
            job_id,
            status="error",
            progress_message="Internal error during ingestion.",
            error={
                "code": "INTERNAL",
                "message": "An unexpected internal error occurred during ingestion.",
            },
            finished=True,
        )


@router.post(
    "/ingest",
    response_model=IngestAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
@limiter.limit(lambda: get_settings().rate_limit_ingest)
def start_ingest(
    request: Request,
    payload: IngestRequest,
    background_tasks: BackgroundTasks,
) -> IngestAcceptedResponse:
    """Validate a GitHub URL and queue repository ingestion in a background thread."""
    try:
        owner, repo_name, canonical_url = parse_github_url(payload.url)
    except InvalidRepoURL as exc:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_URL",
            message=str(exc),
        ) from exc

    repo_id = make_repo_id(canonical_url)
    job_id = create_job(repo_id=repo_id)
    background_tasks.add_task(
        _run_ingest_pipeline,
        job_id,
        owner,
        repo_name,
        canonical_url,
        repo_id,
    )
    return IngestAcceptedResponse(job_id=job_id)


@router.get("/ingest/{job_id}", response_model=IngestJobResponse)
def get_ingest_status(job_id: str) -> IngestJobResponse:
    """Return current progress, stats, or error for an ingestion job."""
    job = get_job(job_id)
    if job is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="REPO_NOT_FOUND",
            message="Ingestion job not found or expired.",
        )

    return IngestJobResponse(
        status=job.status,
        progress_message=job.progress_message,
        repo_id=job.repo_id,
        stats=job.stats,
        error=job.error,
    )


@router.get("/repos", response_model=list[RepoListItem])
def get_indexed_repos() -> list[RepoListItem]:
    """List all persisted repository indexes."""
    items: list[RepoListItem] = []
    for meta in list_repos():
        items.append(
            RepoListItem(
                repo_id=meta.get("repo_id", ""),
                repo_name=meta.get("repo_name", ""),
                url=meta.get("repo_url", ""),
                stats=meta.get("stats", {}),
                created_at=meta.get("created_at", ""),
            )
        )
    return items


@router.get("/repos/{repo_id}")
def get_indexed_repo_meta(repo_id: str) -> dict[str, Any]:
    """Return full metadata for a single indexed repository."""
    try:
        return get_meta(repo_id)
    except ValueError as exc:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_URL",
            message=str(exc),
        ) from exc
    except IndexNotFound as exc:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="REPO_NOT_FOUND",
            message=str(exc),
        ) from exc


@router.get("/repos/{repo_id}/files", response_model=list[RepoFileItem])
def get_indexed_repo_files(repo_id: str) -> list[RepoFileItem]:
    """Return the indexed file list [{path, language, size}] for a repository."""
    try:
        return [RepoFileItem(**item) for item in get_repo_files(repo_id)]
    except ValueError as exc:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_URL",
            message=str(exc),
        ) from exc
    except IndexNotFound as exc:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="REPO_NOT_FOUND",
            message=str(exc),
        ) from exc


@router.get("/repos/{repo_id}/file", response_model=RepoFileContentResponse)
def get_indexed_repo_file(repo_id: str, path: str) -> RepoFileContentResponse:
    """Return a stored source file's content if path matches the repo allow-list."""
    try:
        return RepoFileContentResponse(**get_repo_file_content(repo_id, path))
    except InvalidSourcePathError as exc:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_PATH",
            message=str(exc),
        ) from exc
    except ValueError as exc:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_URL",
            message=str(exc),
        ) from exc
    except IndexNotFound as exc:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="REPO_NOT_FOUND",
            message=str(exc),
        ) from exc
    except SourceNotStoredError as exc:
        raise APIError(
            status_code=status.HTTP_409_CONFLICT,
            code="SOURCE_NOT_AVAILABLE",
            message=str(exc),
        ) from exc


@router.get("/repos/{repo_id}/check-update", response_model=CheckUpdateResponse)
def check_repo_update(repo_id: str) -> CheckUpdateResponse:
    """Compare stored commit SHA against remote GitHub HEAD without cloning."""
    try:
        meta = get_meta(repo_id)
    except ValueError as exc:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_URL",
            message=str(exc),
        ) from exc
    except IndexNotFound as exc:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="REPO_NOT_FOUND",
            message=str(exc),
        ) from exc

    stored_url = str(meta.get("repo_url", ""))
    try:
        _owner, _repo, canonical_url = parse_github_url(stored_url)
    except InvalidRepoURL as exc:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_URL",
            message=str(exc),
        ) from exc

    indexed_sha = str(meta.get("commit_sha", ""))
    remote_sha = _fetch_remote_head_sha(canonical_url)
    up_to_date = bool(remote_sha and indexed_sha and remote_sha == indexed_sha)
    return CheckUpdateResponse(
        up_to_date=up_to_date,
        indexed_sha=indexed_sha,
        remote_sha=remote_sha,
    )


@router.post(
    "/repos/{repo_id}/reindex",
    response_model=IngestAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
@limiter.limit(lambda: get_settings().rate_limit_ingest)
def reindex_repo(
    request: Request,
    repo_id: str,
    background_tasks: BackgroundTasks,
    payload: ReindexRequest | None = Body(default=None),
) -> IngestAcceptedResponse:
    """Queue a background re-index job for an existing indexed repository."""
    try:
        meta = get_meta(repo_id)
    except ValueError as exc:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_URL",
            message=str(exc),
        ) from exc
    except IndexNotFound as exc:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="REPO_NOT_FOUND",
            message=str(exc),
        ) from exc

    stored_url = str(meta.get("repo_url", ""))
    try:
        owner, repo_name, canonical_url = parse_github_url(stored_url)
    except InvalidRepoURL as exc:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_URL",
            message=str(exc),
        ) from exc

    force = bool(payload.force) if payload is not None else False
    job_id = create_job(repo_id=repo_id)
    background_tasks.add_task(
        _run_ingest_pipeline,
        job_id,
        owner,
        repo_name,
        canonical_url,
        repo_id,
        force,
    )
    return IngestAcceptedResponse(job_id=job_id)


@router.delete("/repos/{repo_id}", response_model=DeleteRepoResponse)
def delete_indexed_repo(repo_id: str) -> DeleteRepoResponse:
    """Delete a persisted repository index and stored source files."""
    try:
        removed = delete_index(repo_id)
    except ValueError as exc:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_URL",
            message=str(exc),
        ) from exc

    if not removed:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="REPO_NOT_FOUND",
            message=f"No valid index found for repo_id '{repo_id}'.",
        )

    return DeleteRepoResponse(deleted=True, repo_id=repo_id)
