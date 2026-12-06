"""Tests for HuggingFace embeddings, FAISS persistence, caching, and safety."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time

from langchain_core.documents import Document
import pytest

from app.config import get_settings
from app.services.chunker import chunk_files
from app.services.file_filter import collect_source_files
from app.services.ingestor import cloned_repo
from app.services.vector_store import (
    IndexNotFound,
    build_index,
    delete_index,
    get_embeddings,
    get_meta,
    index_exists,
    is_cached,
    list_repos,
    load_index,
    make_repo_id,
    search,
)


@pytest.fixture
def temp_index_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point FAISS_INDEX_DIR to a temporary directory for isolated tests."""
    index_dir = tmp_path / "faiss_indexes"
    monkeypatch.setenv("FAISS_INDEX_DIR", str(index_dir))
    get_settings.cache_clear()
    yield index_dir
    get_settings.cache_clear()


def _sample_20_chunks(repo_id: str) -> list[Document]:
    """Create 20 realistic code chunks covering auth, database, routing, and utils."""
    snippets = [
        ("app/db/connection.py", "Python", 1, 12, "import psycopg2\n\ndef get_db_connection(dsn: str):\n    \"\"\"Open a PostgreSQL database connection pool.\"\"\"\n    return psycopg2.connect(dsn)\n"),
        ("app/db/session.py", "Python", 1, 10, "from sqlalchemy import create_engine\n\ndef create_db_session(database_url: str):\n    engine = create_engine(database_url, pool_pre_ping=True)\n    return engine.connect()\n"),
        ("app/auth/login.py", "Python", 1, 14, "def authenticate_user(username: str, password: str) -> dict:\n    \"\"\"Verify user login credentials and issue a session token.\"\"\"\n    if not username or not password:\n        raise ValueError('Missing credentials')\n    return {'user': username, 'token': 'jwt-token'}\n"),
        ("app/auth/jwt.py", "Python", 1, 10, "def verify_access_token(token: str) -> bool:\n    \"\"\"Validate bearer JWT signature and expiration.\"\"\"\n    return token.startswith('Bearer ')\n"),
        ("app/routes/users.py", "Python", 1, 10, "def get_user_profile(user_id: int) -> dict:\n    return {'id': user_id, 'role': 'student'}\n"),
        ("app/routes/health.py", "Python", 1, 8, "def health_check() -> dict:\n    return {'status': 'ok'}\n"),
        ("app/services/mailer.py", "Python", 1, 9, "def send_welcome_email(to_addr: str) -> None:\n    print(f'Sending welcome email to {to_addr}')\n"),
        ("app/services/cache.py", "Python", 1, 9, "def get_cached_value(key: str, store: dict):\n    return store.get(key)\n"),
        ("app/models/user.py", "Python", 1, 10, "class UserModel:\n    def __init__(self, email: str, password_hash: str):\n        self.email = email\n        self.password_hash = password_hash\n"),
        ("app/models/project.py", "Python", 1, 9, "class ProjectModel:\n    def __init__(self, title: str, owner_id: int):\n        self.title = title\n        self.owner_id = owner_id\n"),
        ("app/utils/hashing.py", "Python", 1, 8, "import hashlib\n\ndef sha256_hex(text: str) -> str:\n    return hashlib.sha256(text.encode()).hexdigest()\n"),
        ("app/utils/dates.py", "Python", 1, 8, "from datetime import datetime, timezone\n\ndef utc_now_iso() -> str:\n    return datetime.now(timezone.utc).isoformat()\n"),
        ("frontend/src/api.ts", "TypeScript", 1, 8, "export async function fetchHealth(): Promise<{ status: string }> {\n  const res = await fetch('/api/health');\n  return res.json();\n}\n"),
        ("frontend/src/LoginForm.tsx", "TypeScript", 1, 10, "export function LoginForm() {\n  // User login form submitting email and password\n  return '<form>Login</form>';\n}\n"),
        ("frontend/src/Dashboard.tsx", "TypeScript", 1, 8, "export function Dashboard() {\n  return '<main>Architecture Dashboard</main>';\n}\n"),
        ("frontend/src/Sidebar.tsx", "TypeScript", 1, 8, "export function Sidebar() {\n  return '<aside>Indexed Files</aside>';\n}\n"),
        ("migrations/001_init.sql", "SQL", 1, 6, "CREATE TABLE users (\n  id SERIAL PRIMARY KEY,\n  email TEXT UNIQUE NOT NULL\n);\n"),
        ("migrations/002_projects.sql", "SQL", 1, 6, "CREATE TABLE projects (\n  id SERIAL PRIMARY KEY,\n  owner_id INTEGER REFERENCES users(id)\n);\n"),
        ("README.md", "Markdown", 1, 6, "# Demo App\n\nBackend API with PostgreSQL database connection and user login.\n"),
        ("config/settings.yaml", "YAML", 1, 5, "server:\n  port: 8000\n  debug: false\n"),
    ]
    return [
        Document(
            page_content=content,
            metadata={
                "file_path": path,
                "language": lang,
                "chunk_index": 0,
                "start_line": s_line,
                "end_line": e_line,
                "repo_id": repo_id,
            },
        )
        for path, lang, s_line, e_line, content in snippets
    ]


def test_embeddings_singleton() -> None:
    """get_embeddings() must load the model once and return the same instance."""
    first = get_embeddings()
    second = get_embeddings()
    assert first is second


def test_build_search_and_reload_in_fresh_process(temp_index_dir: Path) -> None:
    """Build from 20 chunks, search, and verify identical results in a fresh Python process."""
    repo_url = "https://github.com/example/demo-app"
    repo_id = make_repo_id(repo_url)
    docs = _sample_20_chunks(repo_id)
    meta = {
        "repo_url": repo_url,
        "repo_name": "example/demo-app",
        "commit_sha": "abc123def456",
        "stats": {"total_files": 20, "total_chunks": len(docs)},
        "files": [
            {
                "path": d.metadata["file_path"],
                "language": d.metadata["language"],
                "size": len(d.page_content),
            }
            for d in docs
        ],
    }

    saved_dir = build_index(repo_id, docs, meta, batch_size=8)
    assert saved_dir.is_dir()
    assert index_exists(repo_id)
    assert (saved_dir / "meta.json").is_file()

    db_results = search(repo_id, "database connection", k=3)
    login_results = search(repo_id, "user login", k=3)

    assert len(db_results) == 3
    assert len(login_results) == 3

    print("\n[Search: 'database connection']")
    for doc, score in db_results:
        print(f"  score={score:.4f} file={doc.metadata['file_path']}")

    print("[Search: 'user login']")
    for doc, score in login_results:
        print(f"  score={score:.4f} file={doc.metadata['file_path']}")

    assert "connection" in db_results[0][0].metadata["file_path"] or "db" in db_results[0][0].metadata["file_path"]
    assert "login" in login_results[0][0].metadata["file_path"].lower() or "auth" in login_results[0][0].metadata["file_path"].lower()

    # Reload in a brand-new Python process and confirm identical search results.
    backend_root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["FAISS_INDEX_DIR"] = str(temp_index_dir)
    script = (
        "import json; "
        "from app.services.vector_store import search; "
        f"r1 = [(d.metadata['file_path'], round(float(s), 6)) for d, s in search('{repo_id}', 'database connection', k=3)]; "
        f"r2 = [(d.metadata['file_path'], round(float(s), 6)) for d, s in search('{repo_id}', 'user login', k=3)]; "
        "print(json.dumps({'db': r1, 'login': r2}))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(backend_root),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    reloaded = json.loads(proc.stdout.strip().splitlines()[-1])
    expected_db = [[d.metadata["file_path"], round(float(s), 6)] for d, s in db_results]
    expected_login = [[d.metadata["file_path"], round(float(s), 6)] for d, s in login_results]
    assert reloaded["db"] == expected_db
    assert reloaded["login"] == expected_login


def test_cache_metadata_list_and_delete(temp_index_dir: Path) -> None:
    """Verify is_cached hit/miss, get_meta, list_repos, delete_index, and IndexNotFound."""
    repo_id = make_repo_id("https://github.com/example/cache-test")
    docs = _sample_20_chunks(repo_id)[:4]
    build_index(
        repo_id,
        docs,
        {
            "repo_url": "https://github.com/example/cache-test",
            "repo_name": "example/cache-test",
            "commit_sha": "deadbeef1111",
            "stats": {"total_chunks": 4},
            "files": [],
        },
    )

    assert is_cached(repo_id, "deadbeef1111") is True
    assert is_cached(repo_id, "different_sha") is False
    assert is_cached(repo_id, "") is False

    loaded_meta = get_meta(repo_id)
    assert loaded_meta["commit_sha"] == "deadbeef1111"
    assert len(list_repos()) == 1

    assert delete_index(repo_id) is True
    assert delete_index(repo_id) is False
    assert index_exists(repo_id) is False

    with pytest.raises(IndexNotFound):
        load_index(repo_id)
    with pytest.raises(IndexNotFound):
        get_meta(repo_id)


def test_corrupted_index_raises_index_not_found(temp_index_dir: Path) -> None:
    """Corrupted index.faiss/index.pkl should raise IndexNotFound cleanly."""
    repo_id = make_repo_id("https://github.com/example/corrupt")
    target = temp_index_dir / repo_id
    target.mkdir(parents=True)
    (target / "index.faiss").write_bytes(b"not-a-valid-faiss-index")
    (target / "index.pkl").write_bytes(b"not-a-valid-pickle")
    (target / "meta.json").write_text('{"commit_sha": "123"}', encoding="utf-8")

    with pytest.raises(IndexNotFound):
        load_index(repo_id)


@pytest.mark.parametrize(
    "bad_id",
    [
        "../x",
        "../../etc",
        "0123456789ab/..",
        "0123456789ab\\x",
        "",
        "short",
        "0123456789abcdef",
        "ABCDEF012345",
        "zzzzzzzzzzzz",
    ],
)
def test_invalid_repo_id_rejected(temp_index_dir: Path, bad_id: str) -> None:
    """Strict hex regex must block path traversal and malformed repo_ids everywhere."""
    dummy_doc = [Document(page_content="x", metadata={})]
    for fn in (
        lambda: index_exists(bad_id),
        lambda: load_index(bad_id),
        lambda: get_meta(bad_id),
        lambda: delete_index(bad_id),
        lambda: is_cached(bad_id, "abc"),
        lambda: search(bad_id, "query"),
        lambda: build_index(bad_id, dummy_doc, {}),
    ):
        with pytest.raises(ValueError):
            fn()


@pytest.mark.network
def test_real_100_plus_file_repo_end_to_end_timing(temp_index_dir: Path) -> None:
    """Time clone, filter, chunk, embed, and save on a real 100+ file repo."""
    repo_url = "https://github.com/pallets/flask"
    repo_id = make_repo_id(repo_url)

    # Warm the embedding model singleton first so embedding timing reflects indexing work,
    # while also recording total end-to-end duration.
    get_embeddings()

    t0 = time.perf_counter()
    with cloned_repo(repo_url) as (repo_dir, commit_sha):
        t_clone = time.perf_counter()
        filter_result = collect_source_files(repo_dir)
        t_filter = time.perf_counter()
        docs = chunk_files(filter_result.files, repo_id=repo_id)
        t_chunk = time.perf_counter()

    assert filter_result.stats.total_files >= 100

    meta = {
        "repo_url": repo_url,
        "repo_name": "encode/httpx",
        "commit_sha": commit_sha,
        "stats": {
            "total_files": filter_result.stats.total_files,
            "total_chunks": len(docs),
            "languages": filter_result.stats.languages,
        },
        "files": [
            {"path": f.path, "language": f.language, "size": f.size_bytes}
            for f in filter_result.files
        ],
    }
    build_index(repo_id, docs, meta)
    t_end = time.perf_counter()

    print(f"\n[Real 100+ File Repo Timing] {repo_url}")
    print(f"  Files kept: {filter_result.stats.total_files}")
    print(f"  Total chunks: {len(docs)}")
    print(f"  Clone:  {t_clone - t0:.2f}s")
    print(f"  Filter: {t_filter - t_clone:.2f}s")
    print(f"  Chunk:  {t_chunk - t_filter:.2f}s")
    print(f"  Embed+Save: {t_end - t_chunk:.2f}s")
    print(f"  Total:  {t_end - t0:.2f}s")

    assert is_cached(repo_id, commit_sha) is True
    results = search(repo_id, "application factory blueprint routing", k=3)
    assert len(results) == 3
