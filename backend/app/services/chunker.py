"""Split filtered source files into language-aware chunks with exact line numbers."""

from bisect import bisect_right
import logging

from langchain_core.documents import Document
from langchain_text_splitters import Language, RecursiveCharacterTextSplitter

from app.services.file_filter import SourceFile

logger = logging.getLogger(__name__)

# Keep chunks around 1000 chars because all-MiniLM-L6-v2 truncates inputs past ~256 tokens.
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150

# Map our human-readable language names (from file_filter.py) to LangChain's Language enum.
LANGUAGE_SPLITTER_MAP: dict[str, Language] = {
    "Python": Language.PYTHON,
    "JavaScript": Language.JS,
    "TypeScript": Language.TS,
    "Java": Language.JAVA,
    "C++": Language.CPP,
    "C": Language.C,
    "Go": Language.GO,
    "Rust": Language.RUST,
    "Markdown": Language.MARKDOWN,
    "HTML": Language.HTML,
}


def _get_splitter(language: str) -> RecursiveCharacterTextSplitter:
    """Return a language-aware splitter when supported, else a plain text splitter."""
    lang_enum = LANGUAGE_SPLITTER_MAP.get(language)
    if lang_enum is not None:
        return RecursiveCharacterTextSplitter.from_language(
            language=lang_enum,
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
            add_start_index=True,
        )
    return RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        add_start_index=True,
    )


def _compute_line_starts(text: str) -> list[int]:
    """Precompute the 0-based character offset where each 1-based line begins."""
    starts = [0]
    for idx, ch in enumerate(text):
        if ch == "\n":
            starts.append(idx + 1)
    return starts


def _offset_to_line(line_starts: list[int], offset: int) -> int:
    """Convert a 0-based character offset into a 1-based line number using bisect."""
    if offset < 0:
        return 1
    return bisect_right(line_starts, offset)


def _resolve_chunk_start(
    text: str,
    chunk: str,
    reported_start: object,
    search_from: int,
) -> int:
    """Find the exact start offset of chunk in text.

    LangChain's add_start_index=True can return -1 or point to an earlier occurrence
    when a file contains repeated identical blocks. We verify the reported index
    against the slice and fall back to text.find() from the previous chunk's start.
    """
    chunk_len = len(chunk)
    if (
        isinstance(reported_start, int)
        and reported_start >= search_from
        and text[reported_start : reported_start + chunk_len] == chunk
    ):
        return reported_start

    # Fall back to searching forward from the previous chunk's start position.
    found = text.find(chunk, search_from)
    if found != -1:
        return found

    # Last-resort fallback from the beginning if overlap/splitting shifted alignment.
    return text.find(chunk)


def _chunk_single_file(source_file: SourceFile, repo_id: str) -> list[Document]:
    """Split one SourceFile into LangChain Documents with complete metadata."""
    # Normalize CRLF / CR line endings so offsets and line numbers stay consistent.
    normalized = source_file.content.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.strip():
        return []

    splitter = _get_splitter(source_file.language)
    raw_docs = splitter.create_documents([normalized])
    line_starts = _compute_line_starts(normalized)
    rel_path = source_file.path.replace("\\", "/")

    documents: list[Document] = []
    search_from = 0
    chunk_index = 0

    for raw_doc in raw_docs:
        chunk_text = raw_doc.page_content
        # Skip empty or whitespace-only chunks.
        if not chunk_text or not chunk_text.strip():
            continue

        start_idx = _resolve_chunk_start(
            normalized,
            chunk_text,
            raw_doc.metadata.get("start_index"),
            search_from,
        )
        if start_idx != -1:
            end_offset = start_idx + len(chunk_text) - 1
            start_line = _offset_to_line(line_starts, start_idx)
            end_line = _offset_to_line(line_starts, end_offset)
            # Advance past this chunk's start so repeated blocks resolve forward.
            search_from = start_idx + 1
        else:
            start_line = 1
            end_line = len(line_starts)

        documents.append(
            Document(
                page_content=chunk_text,
                metadata={
                    "file_path": rel_path,
                    "language": source_file.language,
                    "chunk_index": chunk_index,
                    "start_line": start_line,
                    "end_line": end_line,
                    "repo_id": repo_id,
                },
            )
        )
        chunk_index += 1

    return documents


def chunk_files(
    source_files: list[SourceFile],
    repo_id: str = "",
) -> list[Document]:
    """Chunk a list of SourceFile objects into LangChain Documents.

    A failure on any individual file is logged and counted without stopping
    the remaining files.
    """
    all_chunks: list[Document] = []
    failed_files = 0

    for source_file in source_files:
        try:
            file_chunks = _chunk_single_file(source_file, repo_id=repo_id)
            all_chunks.extend(file_chunks)
        except Exception:
            failed_files += 1
            logger.exception("Failed to chunk file: %s", source_file.path)

    if failed_files:
        logger.warning(
            "Chunking finished with %d failed file(s) out of %d.",
            failed_files,
            len(source_files),
        )

    return all_chunks
