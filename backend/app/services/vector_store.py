"""Local HuggingFace embeddings and per-repository FAISS vector store."""

from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import time
from typing import Any

from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings

from app.config import get_settings

logger = logging.getLogger(__name__)

EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_BATCH_SIZE = 64

# Strict hex-only pattern (12 lowercase hex chars) to prevent path traversal.
_REPO_ID_RE = re.compile(r"^[0-9a-f]{12}$")

_embeddings_lock = threading.Lock()
_embeddings_singleton: HuggingFaceEmbeddings | None = None


class IndexNotFound(Exception):
    """Raised when a repository's FAISS index or metadata is missing or corrupted."""


class SourceNotStoredError(Exception):
    """Raised when a repository was indexed before source storage was enabled."""


class InvalidSourcePathError(ValueError):
    """Raised when a requested source file path fails allow-list or traversal checks."""


def is_embedding_loaded() -> bool:
    """Return True if the embedding model singleton has already been loaded."""
    return _embeddings_singleton is not None


def get_embeddings() -> HuggingFaceEmbeddings:
    """Return a module-level lazy singleton for all-MiniLM-L6-v2 embeddings."""
    global _embeddings_singleton
    if _embeddings_singleton is not None:
        return _embeddings_singleton

    with _embeddings_lock:
        if _embeddings_singleton is None:
            start = time.perf_counter()
            _embeddings_singleton = HuggingFaceEmbeddings(
                model=EMBEDDING_MODEL_NAME,
                encode_kwargs={"normalize_embeddings": True},
            )
            elapsed = time.perf_counter() - start
            logger.info("Loaded embedding model %s in %.2fs", EMBEDDING_MODEL_NAME, elapsed)
    return _embeddings_singleton


def make_repo_id(canonical_url: str) -> str:
    """Return a deterministic 12-char lowercase hex ID for a canonical repo URL."""
    normalized = canonical_url.strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12]


def _validate_repo_id(repo_id: str) -> str:
    """Validate repo_id against strict hex regex to block path traversal."""
    if not isinstance(repo_id, str) or not _REPO_ID_RE.fullmatch(repo_id):
        raise ValueError(
            "Invalid repo_id: must be exactly 12 lowercase hexadecimal characters."
        )
    return repo_id


def _index_base_dir() -> Path:
    """Return the resolved base directory for persisted FAISS indexes."""
    return Path(get_settings().faiss_index_dir).resolve()


def _repo_dir(repo_id: str) -> Path:
    """Build and verify the directory path for a single repository index."""
    safe_id = _validate_repo_id(repo_id)
    base_dir = _index_base_dir()
    target = (base_dir / safe_id).resolve()
    if not target.is_relative_to(base_dir):
        raise ValueError("Resolved index path escapes base directory.")
    return target


def index_exists(repo_id: str) -> bool:
    """Return True if both FAISS index files and meta.json exist for repo_id."""
    repo_path = _repo_dir(repo_id)
    return (
        (repo_path / "index.faiss").is_file()
        and (repo_path / "index.pkl").is_file()
        and (repo_path / "meta.json").is_file()
    )


def build_index(
    repo_id: str,
    documents: list[Document],
    meta: dict[str, Any],
    batch_size: int = DEFAULT_BATCH_SIZE,
    source_files: list[Any] | None = None,
) -> Path:
    """Embed documents in batches, save FAISS index and meta.json atomically."""
    safe_id = _validate_repo_id(repo_id)
    if not documents:
        raise ValueError("Cannot build an index from an empty document list.")
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1.")

    base_dir = _index_base_dir()
    base_dir.mkdir(parents=True, exist_ok=True)
    target_dir = _repo_dir(safe_id)

    embeddings = get_embeddings()
    embed_start = time.perf_counter()

    first_batch = documents[:batch_size]
    store = FAISS.from_documents(first_batch, embeddings)
    for idx in range(batch_size, len(documents), batch_size):
        batch = documents[idx : idx + batch_size]
        store.add_documents(batch)

    embed_elapsed = time.perf_counter() - embed_start
    logger.info(
        "Embedded %d chunks for repo %s in %.2fs",
        len(documents),
        safe_id,
        embed_elapsed,
    )

    meta_payload = {
        "repo_id": safe_id,
        "repo_url": meta.get("repo_url", ""),
        "repo_name": meta.get("repo_name", ""),
        "commit_sha": meta.get("commit_sha", ""),
        "created_at": meta.get("created_at")
        or datetime.now(timezone.utc).isoformat(),
        "stats": meta.get("stats", {}),
        "files": meta.get("files", []),
    }

    # Write to a temp directory on the same filesystem, then rename into place
    # so a crash or error never leaves a half-written index.
    tmp_dir = Path(tempfile.mkdtemp(prefix=f".tmp_{safe_id}_", dir=base_dir))
    backup_dir: Path | None = None
    try:
        store.save_local(str(tmp_dir))
        (tmp_dir / "meta.json").write_text(
            json.dumps(meta_payload, indent=2),
            encoding="utf-8",
        )
        if source_files is not None:
            source_root = (tmp_dir / "source").resolve()
            source_root.mkdir(parents=True, exist_ok=True)
            for src in source_files:
                rel_path = str(getattr(src, "path", "")).replace("\\", "/").lstrip("/")
                if not rel_path or ".." in rel_path.split("/"):
                    continue
                dest = (source_root / rel_path).resolve()
                if not dest.is_relative_to(source_root):
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(str(getattr(src, "content", "")), encoding="utf-8")

        if target_dir.exists():
            backup_dir = Path(
                tempfile.mkdtemp(prefix=f".bak_{safe_id}_", dir=base_dir)
            )
            backup_dir.rmdir()
            os.replace(target_dir, backup_dir)

        os.replace(tmp_dir, target_dir)
        if backup_dir is not None and backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)
    except Exception:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        if backup_dir is not None and backup_dir.exists() and not target_dir.exists():
            os.replace(backup_dir, target_dir)
        raise

    return target_dir


def load_index(repo_id: str) -> FAISS:
    """Load a persisted FAISS index for repo_id, raising IndexNotFound on errors."""
    safe_id = _validate_repo_id(repo_id)
    repo_path = _repo_dir(safe_id)
    if not index_exists(safe_id):
        raise IndexNotFound(f"No valid index found for repo_id '{safe_id}'.")

    embeddings = get_embeddings()
    try:
        # allow_dangerous_deserialization=True is required by LangChain's FAISS
        # wrapper because index.pkl uses pickle. This is acceptable ONLY because
        # index files are generated locally by this server and never uploaded by users.
        return FAISS.load_local(
            str(repo_path),
            embeddings,
            allow_dangerous_deserialization=True,
        )
    except Exception as exc:
        raise IndexNotFound(
            f"Index for repo_id '{safe_id}' is missing or corrupted."
        ) from exc


def get_meta(repo_id: str) -> dict[str, Any]:
    """Read and return meta.json for repo_id, raising IndexNotFound if missing/corrupt."""
    safe_id = _validate_repo_id(repo_id)
    meta_path = _repo_dir(safe_id) / "meta.json"
    if not meta_path.is_file():
        raise IndexNotFound(f"Metadata not found for repo_id '{safe_id}'.")
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise IndexNotFound(
            f"Metadata for repo_id '{safe_id}' is corrupted."
        ) from exc
    if not isinstance(data, dict):
        raise IndexNotFound(f"Metadata for repo_id '{safe_id}' has invalid format.")
    return data


def list_repos() -> list[dict[str, Any]]:
    """Return metadata dicts for all valid indexed repositories."""
    base_dir = _index_base_dir()
    if not base_dir.is_dir():
        return []

    repos: list[dict[str, Any]] = []
    for entry in base_dir.iterdir():
        if not entry.is_dir():
            continue
        if not _REPO_ID_RE.fullmatch(entry.name):
            continue
        if not index_exists(entry.name):
            continue
        try:
            repos.append(get_meta(entry.name))
        except IndexNotFound:
            continue

    repos.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return repos


def delete_index(repo_id: str) -> bool:
    """Delete the persisted index directory for repo_id. Returns True if removed."""
    repo_path = _repo_dir(repo_id)
    if not repo_path.exists():
        return False
    shutil.rmtree(repo_path)
    return True


def is_cached(repo_id: str, commit_sha: str) -> bool:
    """Return True if a valid index exists for repo_id with the exact commit_sha."""
    safe_id = _validate_repo_id(repo_id)
    if not commit_sha or not index_exists(safe_id):
        return False
    try:
        meta = get_meta(safe_id)
    except IndexNotFound:
        return False
    return meta.get("commit_sha") == commit_sha


def has_stored_sources(repo_id: str) -> bool:
    """Return True if stored source files exist for repo_id."""
    return (_repo_dir(repo_id) / "source").is_dir()


def search(
    repo_id: str,
    query: str,
    k: int = 5,
) -> list[tuple[Document, float]]:
    """Search the repository's FAISS index and return (Document, score) pairs."""
    if not query or not query.strip():
        return []
    store = load_index(repo_id)
    return store.similarity_search_with_score(query, k=k)


def get_repo_files(repo_id: str) -> list[dict[str, Any]]:
    """Return [{path, language, size}] from meta.json for an indexed repository."""
    meta = get_meta(repo_id)
    raw_files = meta.get("files", [])
    if not isinstance(raw_files, list):
        return []
    result: list[dict[str, Any]] = []
    for entry in raw_files:
        if isinstance(entry, dict) and isinstance(entry.get("path"), str):
            result.append(
                {
                    "path": entry["path"],
                    "language": str(entry.get("language", "Unknown")),
                    "size": int(entry.get("size", 0)),
                }
            )
        elif isinstance(entry, str):
            result.append({"path": entry, "language": "Unknown", "size": 0})
    return result


def get_repo_file_content(repo_id: str, requested_path: str) -> dict[str, Any]:
    """Read a stored source file ONLY if requested_path exactly matches the repo allow-list."""
    if (
        not requested_path
        or "\x00" in requested_path
        or "\\" in requested_path
        or "%" in requested_path
        or requested_path.startswith("/")
        or ".." in requested_path.split("/")
    ):
        raise InvalidSourcePathError("Invalid source file path.")

    files = get_repo_files(repo_id)
    allow_map = {item["path"]: item for item in files}
    entry = allow_map.get(requested_path)
    if entry is None:
        raise InvalidSourcePathError(
            "Requested path is not in the indexed repository file list."
        )

    source_root = (_repo_dir(repo_id) / "source").resolve()
    if not source_root.is_dir():
        raise SourceNotStoredError(
            "Re-index this repository to enable source viewing."
        )

    target = (source_root / requested_path).resolve()
    if not target.is_relative_to(source_root) or not target.is_file():
        raise SourceNotStoredError(
            "Re-index this repository to enable source viewing."
        )

    content = target.read_text(encoding="utf-8", errors="replace")
    line_count = len(content.splitlines()) if content else 0
    return {
        "path": entry["path"],
        "language": entry["language"],
        "content": content,
        "line_count": line_count,
    }
