"""Tests for repository file filtering, binary/symlink safety, and language detection."""

import os
from pathlib import Path

import pytest

from app.services.file_filter import NoSourceFilesFound, collect_source_files
from app.services.ingestor import RepoIngestionError, cloned_repo


def test_collect_source_files_filters_noise_and_detects_languages(tmp_path: Path) -> None:
    # Ignored directories
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")

    (tmp_path / "node_modules" / "dep").mkdir(parents=True)
    (tmp_path / "node_modules" / "dep" / "index.js").write_text("module.exports = 1;\n", encoding="utf-8")

    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "out.js").write_text("console.log(1);\n", encoding="utf-8")

    # Skipped files: lockfile, source map, minified, oversized, binary, non-utf8, unsupported
    (tmp_path / "package-lock.json").write_text("{}", encoding="utf-8")
    (tmp_path / "app.js.map").write_text("{}", encoding="utf-8")
    (tmp_path / "app.min.js").write_text("console.log('min');\n", encoding="utf-8")
    (tmp_path / "bundled.js").write_text("var a=1;" * 200, encoding="utf-8")
    (tmp_path / "huge.py").write_text("x = 1\n" * 40000, encoding="utf-8")  # > 200 KB
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    (tmp_path / "null_bytes.py").write_bytes(b"print('hi')\x00\x01\x02")
    (tmp_path / "bad_utf8.py").write_bytes(b"\xff\xfe\xfa\xfb")
    (tmp_path / "notes.txt").write_text("plain text\n", encoding="utf-8")

    # Valid source files
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("def hello():\n    return 'hi'\n", encoding="utf-8")
    (tmp_path / "src" / "app.ts").write_text("export const x: number = 1;\n", encoding="utf-8")
    (tmp_path / "src" / "Main.java").write_text("class Main {}\n", encoding="utf-8")
    (tmp_path / "Dockerfile").write_text("FROM python:3.11-slim\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")

    # Symlink (if OS user has symlink privileges, test a real symlink too)
    outside_file = tmp_path.parent / "outside_secret.py"
    outside_file.write_text("SECRET = 'nope'\n", encoding="utf-8")
    symlink_path = tmp_path / "leak.py"
    symlink_created = False
    try:
        os.symlink(outside_file, symlink_path)
        symlink_created = True
    except OSError:
        symlink_created = False

    result = collect_source_files(tmp_path)

    paths_and_langs = {f.path: f.language for f in result.files}
    assert paths_and_langs == {
        "Dockerfile": "Dockerfile",
        "README.md": "Markdown",
        "src/Main.java": "Java",
        "src/app.ts": "TypeScript",
        "src/main.py": "Python",
    }
    # Ensure forward slashes on all platforms
    for f in result.files:
        assert "\\" not in f.path

    assert result.stats.total_files == 5
    assert result.stats.truncated is False
    assert result.stats.dropped_count == 0
    assert result.stats.languages == {
        "Dockerfile": 1,
        "Java": 1,
        "Markdown": 1,
        "Python": 1,
        "TypeScript": 1,
    }
    assert result.stats.skipped_counts["lockfile"] == 1
    assert result.stats.skipped_counts["source_map"] == 1
    assert result.stats.skipped_counts["minified"] == 2
    assert result.stats.skipped_counts["too_large"] == 1
    assert result.stats.skipped_counts["binary"] == 2
    assert result.stats.skipped_counts["non_utf8"] == 1
    assert result.stats.skipped_counts["unsupported_extension"] == 1
    if symlink_created:
        assert result.stats.skipped_counts["symlink"] == 1


def test_symlinks_are_skipped_even_when_mocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    valid = tmp_path / "app.py"
    valid.write_text("print('ok')\n", encoding="utf-8")
    fake_link = tmp_path / "linked.py"
    fake_link.write_text("print('should be skipped')\n", encoding="utf-8")

    original_islink = os.path.islink
    monkeypatch.setattr(
        os.path,
        "islink",
        lambda p: True if Path(p).name == "linked.py" else original_islink(p),
    )

    result = collect_source_files(tmp_path)
    assert [f.path for f in result.files] == ["app.py"]
    assert result.stats.skipped_counts["symlink"] == 1


def test_no_source_files_raises(tmp_path: Path) -> None:
    (tmp_path / "package-lock.json").write_text("{}", encoding="utf-8")
    (tmp_path / "image.png").write_bytes(b"\x89PNG\x00")

    with pytest.raises(NoSourceFilesFound):
        collect_source_files(tmp_path)


def test_truncation_caps_at_300_and_prioritizes_source_code(tmp_path: Path) -> None:
    # Create 200 Python files + 150 Markdown files = 350 qualifying files
    (tmp_path / "main.py").write_text("print('entry')\n", encoding="utf-8")
    for i in range(199):
        sub = tmp_path / "src" / f"mod_{i:03d}.py"
        sub.parent.mkdir(parents=True, exist_ok=True)
        sub.write_text(f"val = {i}\n", encoding="utf-8")

    for i in range(150):
        doc = tmp_path / "docs" / "nested" / f"doc_{i:03d}.md"
        doc.parent.mkdir(parents=True, exist_ok=True)
        doc.write_text(f"# Doc {i}\n", encoding="utf-8")

    result = collect_source_files(tmp_path)

    assert result.stats.total_files == 300
    assert len(result.files) == 300
    assert result.stats.truncated is True
    assert result.stats.dropped_count == 50
    assert result.stats.skipped_counts["truncated"] == 50

    kept_paths = {f.path for f in result.files}
    assert "main.py" in kept_paths
    # All 200 Python files should be kept before any Markdown files
    assert result.stats.languages["Python"] == 200
    assert result.stats.languages["Markdown"] == 100


@pytest.mark.network
@pytest.mark.parametrize(
    ("repo_url", "expected_lang"),
    [
        ("https://github.com/pallets/itsdangerous", "Python"),
        ("https://github.com/chalk/chalk", "JavaScript"),
    ],
)
def test_real_repo_filtering_stats(repo_url: str, expected_lang: str) -> None:
    try:
        with cloned_repo(repo_url) as (repo_dir, commit_sha):
            assert len(commit_sha) == 40
            result = collect_source_files(repo_dir)
            print(f"\n[STATS] {repo_url} -> {result.stats}")
            assert result.stats.total_files > 0
            assert expected_lang in result.stats.languages
    except RepoIngestionError as exc:
        pytest.skip(f"Offline or GitHub unavailable: {exc}")
