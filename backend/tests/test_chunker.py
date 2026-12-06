"""Unit and integration tests for code chunking and line-number metadata."""

import logging

import pytest

from app.services.chunker import chunk_files
from app.services.file_filter import SourceFile, collect_source_files
from app.services.ingestor import cloned_repo


def _assert_chunks_match_original_lines(original_content: str, docs: list) -> None:
    """Verify every chunk's text appears inside original_lines[start_line-1:end_line]."""
    normalized = original_content.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")

    for expected_idx, doc in enumerate(docs):
        meta = doc.metadata
        assert set(meta.keys()) == {
            "file_path",
            "language",
            "chunk_index",
            "start_line",
            "end_line",
            "repo_id",
        }
        assert meta["chunk_index"] == expected_idx
        assert 1 <= meta["start_line"] <= meta["end_line"] <= len(lines)
        assert doc.page_content.strip() != ""
        assert len(doc.page_content) <= 1200

        line_slice = "\n".join(lines[meta["start_line"] - 1 : meta["end_line"]])
        assert doc.page_content in line_slice


def test_python_file_chunking_and_line_numbers() -> None:
    """Python files should use language-aware splitting with exact 1-based line bounds."""
    blocks = [
        f"def func_{i}(x: int) -> int:\n"
        f'    """Compute value for step {i}."""\n'
        f"    total = x + {i}\n"
        f"    for n in range(5):\n"
        f"        total += n * {i + 1}\n"
        f"    return total\n"
        for i in range(15)
    ]
    content = "\n\n".join(blocks)
    src = SourceFile(
        path="src/math_utils.py",
        language="Python",
        size_bytes=len(content.encode("utf-8")),
        content=content,
    )

    docs = chunk_files([src], repo_id="repo-123")
    assert len(docs) >= 2
    assert all(d.metadata["file_path"] == "src/math_utils.py" for d in docs)
    assert all(d.metadata["language"] == "Python" for d in docs)
    assert all(d.metadata["repo_id"] == "repo-123" for d in docs)
    _assert_chunks_match_original_lines(content, docs)


def test_typescript_file_chunking_and_line_numbers() -> None:
    """TypeScript files should split cleanly and preserve exact line numbers."""
    blocks = [
        f"export interface Item{i} {{\n"
        f"  id: number;\n"
        f"  label: string;\n"
        f"}}\n\n"
        f"export function formatItem{i}(item: Item{i}): string {{\n"
        f"  const prefix = 'item-{i}';\n"
        f"  return `${{prefix}}:${{item.id}}:${{item.label}}`;\n"
        f"}}\n"
        for i in range(15)
    ]
    content = "\n".join(blocks)
    src = SourceFile(
        path="frontend/src/items.ts",
        language="TypeScript",
        size_bytes=len(content.encode("utf-8")),
        content=content,
    )

    docs = chunk_files([src])
    assert len(docs) >= 2
    assert all(d.metadata["language"] == "TypeScript" for d in docs)
    assert all(d.metadata["repo_id"] == "" for d in docs)
    _assert_chunks_match_original_lines(content, docs)


def test_crlf_line_endings_preserve_exact_lines() -> None:
    """Windows CRLF line endings must not shift start_line or end_line."""
    lf_content = "\n".join(
        [f"def handler_{i}():\n    return 'value_{i}'\n" for i in range(40)]
    )
    crlf_content = lf_content.replace("\n", "\r\n")
    src = SourceFile(
        path="app/handlers.py",
        language="Python",
        size_bytes=len(crlf_content.encode("utf-8")),
        content=crlf_content,
    )

    docs = chunk_files([src])
    assert len(docs) >= 2
    _assert_chunks_match_original_lines(crlf_content, docs)


def test_repeated_identical_blocks_advance_line_numbers() -> None:
    """Repeated identical blocks should resolve to advancing line numbers, not the first match."""
    repeated_block = "\n".join(
        [
            "def repeated_helper():",
            "    value = 0",
            "    for step in range(10):",
            "        value += step",
            "    return value",
        ]
    )
    # Pad between identical blocks so each lands in its own chunk.
    padding = "\n".join([f"# padding line {i} " + ("x" * 60) for i in range(14)])
    content = f"{repeated_block}\n\n{padding}\n\n{repeated_block}\n\n{padding}\n\n{repeated_block}\n"

    src = SourceFile(
        path="app/repeated.py",
        language="Python",
        size_bytes=len(content.encode("utf-8")),
        content=content,
    )

    docs = chunk_files([src])
    assert len(docs) >= 3
    _assert_chunks_match_original_lines(content, docs)

    start_lines = [d.metadata["start_line"] for d in docs]
    assert start_lines == sorted(start_lines)
    assert start_lines[-1] > start_lines[0]


def test_empty_files_skipped_and_single_file_error_isolated(caplog) -> None:
    """Whitespace-only files produce no chunks, and a broken file does not stop others."""
    empty_src = SourceFile(path="empty.py", language="Python", size_bytes=4, content="  \n\t ")
    broken_src = SourceFile(path="broken.py", language="Python", size_bytes=1, content=None)  # type: ignore[arg-type]
    valid_src = SourceFile(
        path="ok.json",
        language="JSON",
        size_bytes=20,
        content='{"name": "demo"}',
    )

    with caplog.at_level(logging.ERROR):
        docs = chunk_files([empty_src, broken_src, valid_src])

    assert len(docs) == 1
    assert docs[0].metadata["file_path"] == "ok.json"
    assert docs[0].metadata["language"] == "JSON"
    assert "Failed to chunk file: broken.py" in caplog.text


@pytest.mark.network
def test_chunk_real_small_repo_and_print_stats() -> None:
    """Clone and chunk a real small repository, printing stats and verifying chunk sizes."""
    repo_url = "https://github.com/pallets/itsdangerous"
    with cloned_repo(repo_url) as (repo_dir, _commit_sha):
        filter_result = collect_source_files(repo_dir)
        docs = chunk_files(filter_result.files, repo_id="itsdangerous")

    assert len(docs) > 0
    sizes = [len(d.page_content) for d in docs]
    avg_size = sum(sizes) / len(sizes)

    print(f"\n[Real Repo Chunking] Repo: {repo_url}")
    print(f"Total files: {filter_result.stats.total_files}")
    print(f"Total chunks: {len(docs)}")
    print(f"Average chunk size: {avg_size:.1f} chars")
    for i, sample in enumerate(docs[:3], start=1):
        print(f"Sample {i} metadata: {sample.metadata}")
        print(f"Sample {i} preview: {sample.page_content[:80].replace(chr(10), ' ')}...")

    for doc in docs:
        assert doc.page_content.strip() != ""
        assert len(doc.page_content) <= 1200
        assert doc.metadata["start_line"] >= 1
        assert doc.metadata["end_line"] >= doc.metadata["start_line"]
