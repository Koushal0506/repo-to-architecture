"""Thread-safe in-memory job store and concurrency controls for ingestion."""

from dataclasses import dataclass, field
import threading
import time
from typing import Any
import uuid

from app.config import get_settings
from app.schemas import JobStatus


@dataclass
class JobRecord:
    """Tracks the lifecycle and result of one repository ingestion job."""

    job_id: str
    status: JobStatus = "queued"
    progress_message: str = "Queued for ingestion."
    repo_id: str | None = None
    stats: dict[str, Any] | None = None
    error: dict[str, str] | None = None
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None


_jobs_lock = threading.Lock()
_jobs: dict[str, JobRecord] = {}

_repo_locks_guard = threading.Lock()
_repo_locks: dict[str, threading.Lock] = {}

_semaphore_guard = threading.Lock()
_ingest_semaphore: threading.Semaphore | None = None


def get_ingest_semaphore() -> threading.Semaphore:
    """Return the shared semaphore limiting concurrent repository ingests."""
    global _ingest_semaphore
    if _ingest_semaphore is None:
        with _semaphore_guard:
            if _ingest_semaphore is None:
                limit = get_settings().max_concurrent_ingests
                _ingest_semaphore = threading.Semaphore(max(1, limit))
    return _ingest_semaphore


def get_repo_lock(repo_id: str) -> threading.Lock:
    """Return a per-repo lock so the same repository is never indexed twice at once."""
    with _repo_locks_guard:
        lock = _repo_locks.get(repo_id)
        if lock is None:
            lock = threading.Lock()
            _repo_locks[repo_id] = lock
        return lock


def cleanup_expired_jobs(now: float | None = None) -> int:
    """Delete finished jobs older than job_ttl_seconds from memory."""
    ttl = get_settings().job_ttl_seconds
    current_time = time.time() if now is None else now
    removed = 0

    with _jobs_lock:
        expired_ids = [
            jid
            for jid, job in _jobs.items()
            if job.status in ("done", "error")
            and job.finished_at is not None
            and (current_time - job.finished_at) > ttl
        ]
        for jid in expired_ids:
            del _jobs[jid]
            removed += 1

    return removed


def create_job(repo_id: str | None = None) -> str:
    """Create a new queued job and return its unique job_id."""
    cleanup_expired_jobs()
    job_id = uuid.uuid4().hex
    record = JobRecord(job_id=job_id, repo_id=repo_id)
    with _jobs_lock:
        _jobs[job_id] = record
    return job_id


def update_job(
    job_id: str,
    *,
    status: JobStatus | None = None,
    progress_message: str | None = None,
    repo_id: str | None = None,
    stats: dict[str, Any] | None = None,
    error: dict[str, str] | None = None,
    finished: bool = False,
) -> None:
    """Update fields on an existing JobRecord in a thread-safe way."""
    with _jobs_lock:
        job = _jobs.get(job_id)
        if job is None:
            return
        if status is not None:
            job.status = status
        if progress_message is not None:
            job.progress_message = progress_message
        if repo_id is not None:
            job.repo_id = repo_id
        if stats is not None:
            job.stats = stats
        if error is not None:
            job.error = error
        if finished:
            job.finished_at = time.time()


def get_job(job_id: str) -> JobRecord | None:
    """Return a snapshot copy of a JobRecord, or None if not found/expired."""
    cleanup_expired_jobs()
    with _jobs_lock:
        job = _jobs.get(job_id)
        if job is None:
            return None
        return JobRecord(
            job_id=job.job_id,
            status=job.status,
            progress_message=job.progress_message,
            repo_id=job.repo_id,
            stats=dict(job.stats) if job.stats is not None else None,
            error=dict(job.error) if job.error is not None else None,
            created_at=job.created_at,
            finished_at=job.finished_at,
        )
