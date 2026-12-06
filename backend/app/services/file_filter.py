"""Walk a cloned repository, filter out noise/binaries, and detect languages."""

from collections import Counter
from dataclasses import dataclass
import os
from pathlib import Path

from app.config import get_settings

# Directories that add noise or contain dependencies/build outputs rather than source code.
SKIP_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        "node_modules",
        "dist",
        "build",
        "out",
        "target",
        "vendor",
        "venv",
        ".venv",
        "env",
        "__pycache__",
        ".next",
        ".nuxt",
        "coverage",
        ".idea",
        ".vscode",
        ".gradle",
        "bin",
        "obj",
    }
)

# Exact lockfile names (lowercased) to skip.
LOCKFILES: frozenset[str] = frozenset(
    {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "pipfile.lock",
        "cargo.lock",
        "composer.lock",
        "go.sum",
    }
)

# Known binary, media, archive, font, and compiled artifact extensions.
BINARY_EXTENSIONS: frozenset[str] = frozenset(
    {
        # Images
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".bmp",
        ".ico",
        ".webp",
        ".tiff",
        ".svg",
        # Fonts
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".eot",
        # Audio / Video
        ".mp3",
        ".wav",
        ".ogg",
        ".mp4",
        ".mov",
        ".avi",
        ".mkv",
        ".webm",
        # Archives
        ".zip",
        ".tar",
        ".gz",
        ".bz2",
        ".xz",
        ".7z",
        ".rar",
        # Compiled / Native
        ".pyc",
        ".pyo",
        ".class",
        ".o",
        ".obj",
        ".dll",
        ".exe",
        ".so",
        ".dylib",
        ".jar",
        ".war",
        ".ear",
        ".wasm",
        ".pdb",
        ".lib",
        ".a",
        # Documents / Databases
        ".pdf",
        ".sqlite",
        ".db",
    }
)

# Extension -> human-readable language name.
EXTENSION_LANGUAGE_MAP: dict[str, str] = {
    # Source code languages
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".cpp": "C++",
    ".cc": "C++",
    ".h": "C++",
    ".hpp": "C++",
    ".c": "C",
    ".go": "Go",
    ".rs": "Rust",
    # Useful non-code / config / docs
    ".md": "Markdown",
    ".mdx": "Markdown",
    ".json": "JSON",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".toml": "TOML",
    ".sql": "SQL",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "CSS",
    ".dockerfile": "Dockerfile",
    ".prisma": "Prisma",
    ".graphql": "GraphQL",
    ".gql": "GraphQL",
}

SOURCE_CODE_LANGUAGES: frozenset[str] = frozenset(
    {
        "Python",
        "JavaScript",
        "TypeScript",
        "Java",
        "C++",
        "C",
        "Go",
        "Rust",
    }
)

# Stem keywords that usually indicate important entry points, models, or routes.
PRIORITY_NAME_STEMS: frozenset[str] = frozenset(
    {
        "main",
        "app",
        "index",
        "server",
        "manage",
        "cli",
        "routes",
        "router",
        "urls",
        "views",
        "controllers",
        "models",
        "schema",
        "schemas",
        "api",
        "config",
        "settings",
        "database",
        "db",
        "readme",
    }
)

# Average line length threshold used to detect minified / bundled text files.
MAX_AVG_LINE_LENGTH = 500
# Number of leading bytes checked for NUL bytes during binary detection.
BINARY_SNIFF_BYTES = 8192


class NoSourceFilesFound(Exception):
    """Raised when no qualifying source files remain after filtering."""


@dataclass(slots=True)
class SourceFile:
    """A single filtered source file with relative POSIX path and text content."""

    path: str
    language: str
    size_bytes: int
    content: str


@dataclass(slots=True)
class FilterStats:
    """Summary statistics produced while filtering a cloned repository."""

    total_files: int
    languages: dict[str, int]
    skipped_counts: dict[str, int]
    truncated: bool
    dropped_count: int = 0


@dataclass(slots=True)
class FilterResult:
    """Return value of collect_source_files containing kept files and stats."""

    files: list[SourceFile]
    stats: FilterStats


def _detect_language(filename: str) -> str | None:
    """Return the language name for a supported filename/extension, or None."""
    lower_name = filename.lower()
    if lower_name == "dockerfile" or lower_name.startswith("dockerfile."):
        return "Dockerfile"

    ext = Path(lower_name).suffix
    return EXTENSION_LANGUAGE_MAP.get(ext)


def _is_minified(filename: str, text: str) -> bool:
    """Return True if a file is minified by name or has a huge average line length."""
    lower_name = filename.lower()
    if lower_name.endswith(".min.js") or lower_name.endswith(".min.css"):
        return True

    if not text:
        return False

    lines = text.splitlines()
    if not lines:
        return False

    avg_line_len = len(text) / len(lines)
    return avg_line_len > MAX_AVG_LINE_LENGTH


def _rank_key(source_file: SourceFile) -> tuple[int, int, int, str]:
    """Sort key so the most useful files are kept when truncating to MAX_REPO_FILES."""
    is_non_code = 0 if source_file.language in SOURCE_CODE_LANGUAGES else 1
    depth = source_file.path.count("/")
    stem = Path(source_file.path).stem.lower()
    is_not_priority_name = 0 if stem in PRIORITY_NAME_STEMS else 1
    return (is_non_code, depth, is_not_priority_name, source_file.path)


def collect_source_files(repo_path: str | Path) -> FilterResult:
    """Walk repo_path safely and return filtered SourceFile objects and FilterStats.

    Never follows symlinks, never executes repo code, and rejects any path that
    resolves outside repo_path. Raises NoSourceFilesFound if zero files qualify.
    """
    settings = get_settings()
    max_files = settings.max_repo_files
    max_size_bytes = settings.max_file_size_bytes

    root_path = Path(repo_path).resolve()
    if not root_path.is_dir():
        raise NoSourceFilesFound("Cloned repository directory does not exist.")

    kept_files: list[SourceFile] = []
    skipped: Counter[str] = Counter()

    for current_root, dirs, filenames in os.walk(root_path, followlinks=False):
        # Prune ignored directories and symlinked directories in-place.
        kept_dirs: list[str] = []
        for dirname in dirs:
            dir_full = os.path.join(current_root, dirname)
            if os.path.islink(dir_full):
                skipped["symlink"] += 1
                continue
            if dirname.lower() in SKIP_DIRS:
                skipped["ignored_dir"] += 1
                continue
            kept_dirs.append(dirname)
        dirs[:] = kept_dirs

        for filename in filenames:
            file_full = Path(current_root) / filename

            if os.path.islink(file_full):
                skipped["symlink"] += 1
                continue

            # Ensure the resolved path stays strictly inside the cloned repo root.
            try:
                resolved_file = file_full.resolve()
                if not resolved_file.is_relative_to(root_path):
                    skipped["outside_root"] += 1
                    continue
            except OSError:
                skipped["unreadable"] += 1
                continue

            lower_name = filename.lower()
            if lower_name in LOCKFILES:
                skipped["lockfile"] += 1
                continue

            if lower_name.endswith(".map"):
                skipped["source_map"] += 1
                continue

            if lower_name.endswith(".min.js") or lower_name.endswith(".min.css"):
                skipped["minified"] += 1
                continue

            ext = Path(lower_name).suffix
            if ext in BINARY_EXTENSIONS:
                skipped["binary"] += 1
                continue

            language = _detect_language(filename)
            if language is None:
                skipped["unsupported_extension"] += 1
                continue

            try:
                size_bytes = resolved_file.stat().st_size
            except OSError:
                skipped["unreadable"] += 1
                continue

            if size_bytes > max_size_bytes:
                skipped["too_large"] += 1
                continue

            # Read raw bytes only; never import or execute repository files.
            try:
                raw_bytes = resolved_file.read_bytes()
            except OSError:
                skipped["unreadable"] += 1
                continue

            if b"\x00" in raw_bytes[:BINARY_SNIFF_BYTES]:
                skipped["binary"] += 1
                continue

            try:
                content = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                skipped["non_utf8"] += 1
                continue

            if _is_minified(filename, content):
                skipped["minified"] += 1
                continue

            rel_posix_path = resolved_file.relative_to(root_path).as_posix()
            kept_files.append(
                SourceFile(
                    path=rel_posix_path,
                    language=language,
                    size_bytes=size_bytes,
                    content=content,
                )
            )

    if not kept_files:
        raise NoSourceFilesFound(
            "No supported source files were found in this repository."
        )

    truncated = False
    dropped_count = 0
    if len(kept_files) > max_files:
        kept_files.sort(key=_rank_key)
        dropped_count = len(kept_files) - max_files
        kept_files = kept_files[:max_files]
        truncated = True
        skipped["truncated"] = dropped_count
    else:
        # Sort deterministically by path when under the cap.
        kept_files.sort(key=lambda f: f.path)

    language_counts = dict(sorted(Counter(f.language for f in kept_files).items()))
    stats = FilterStats(
        total_files=len(kept_files),
        languages=language_counts,
        skipped_counts=dict(sorted(skipped.items())),
        truncated=truncated,
        dropped_count=dropped_count,
    )
    return FilterResult(files=kept_files, stats=stats)
