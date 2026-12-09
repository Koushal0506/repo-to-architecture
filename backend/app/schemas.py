"""Pydantic request and response schemas for the Repo-to-Architecture API."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ErrorDetail(BaseModel):
    """Standard error payload nested inside ErrorResponse."""

    code: str
    message: str


class ErrorResponse(BaseModel):
    """Unified error response envelope returned by all endpoints."""

    error: ErrorDetail


class HealthResponse(BaseModel):
    """Response returned by GET /api/health."""

    status: str
    version: str
    embedding_loaded: bool = False
    llm_provider: str = "groq"
    llm_configured: bool = False


class IngestRequest(BaseModel):
    """Request body for POST /api/ingest."""

    model_config = ConfigDict(extra="forbid")

    url: str = Field(..., min_length=1, max_length=500)


class IngestAcceptedResponse(BaseModel):
    """202 response returned when an ingestion job is accepted."""

    job_id: str


class IngestStats(BaseModel):
    """Summary statistics produced by repository ingestion."""

    total_files: int
    total_chunks: int
    languages: dict[str, int]
    ingestion_seconds: float
    commit_sha: str
    truncated: bool
    cached: bool


JobStatus = Literal[
    "queued",
    "cloning",
    "filtering",
    "chunking",
    "embedding",
    "done",
    "error",
]


class IngestJobResponse(BaseModel):
    """Polling response returned by GET /api/ingest/{job_id}."""

    status: JobStatus
    progress_message: str
    repo_id: str | None = None
    stats: IngestStats | None = None
    error: ErrorDetail | None = None


class RepoListItem(BaseModel):
    """Summary item returned by GET /api/repos."""

    repo_id: str
    repo_name: str
    url: str
    stats: dict[str, Any]
    created_at: str


class RepoFileItem(BaseModel):
    """File metadata item returned by GET /api/repos/{repo_id}/files."""

    path: str
    language: str
    size: int


class RepoFileContentResponse(BaseModel):
    """Source file content returned by GET /api/repos/{repo_id}/file."""

    path: str
    language: str
    content: str
    line_count: int


class CheckUpdateResponse(BaseModel):
    """Response returned by GET /api/repos/{repo_id}/check-update."""

    up_to_date: bool
    indexed_sha: str
    remote_sha: str | None = None


class ReindexRequest(BaseModel):
    """Optional request body for POST /api/repos/{repo_id}/reindex."""

    model_config = ConfigDict(extra="forbid")

    force: bool = False


class DeleteRepoResponse(BaseModel):
    """Response returned by DELETE /api/repos/{repo_id}."""

    deleted: bool
    repo_id: str


class ChatRequest(BaseModel):
    """Request body for POST /api/chat."""

    model_config = ConfigDict(extra="forbid")

    repo_id: str = Field(..., min_length=1, max_length=64)
    question: str = Field(..., max_length=1000)


class HistoryMessage(BaseModel):
    """One turn in a multi-turn chat history."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class ChatStreamRequest(BaseModel):
    """Request body for POST /api/chat/stream."""

    model_config = ConfigDict(extra="forbid")

    repo_id: str = Field(..., min_length=1, max_length=64)
    question: str = Field(..., max_length=1000)
    history: list[HistoryMessage] = Field(default_factory=list, max_length=10)


class ChatSource(BaseModel):
    """Citation metadata for a retrieved code chunk."""

    file_path: str
    start_line: int
    end_line: int
    language: str
    snippet: str


class ChatResponse(BaseModel):
    """Response returned by POST /api/chat."""

    answer: str
    sources: list[ChatSource]


DiagramMode = Literal["architecture", "sequence", "er", "usecase"]


class DiagramRequest(BaseModel):
    """Request body for POST /api/generate-diagram."""

    model_config = ConfigDict(extra="forbid")

    repo_id: str = Field(..., min_length=1, max_length=64)
    mode: DiagramMode
    focus: str | None = Field(default=None, max_length=300)


class DiagramSource(BaseModel):
    """Source file and line range used to generate a diagram."""

    file_path: str
    start_line: int
    end_line: int


class DiagramResponse(BaseModel):
    """Response returned by POST /api/generate-diagram."""

    mode: DiagramMode
    mermaid: str
    sources: list[DiagramSource]
    generation_seconds: float
    repaired: bool = False
    warnings: list[str] = Field(default_factory=list)
    accuracy_percent: int = Field(default=0, ge=0, le=100)
    accuracy_breakdown: dict[str, int] = Field(default_factory=dict)


class FixMermaidRequest(BaseModel):
    """Request body for POST /api/fix-mermaid."""

    model_config = ConfigDict(extra="forbid")

    mermaid: str = Field(..., min_length=1, max_length=20000)
    mode: DiagramMode
    error: str | None = Field(default=None, max_length=2000)


class FixMermaidResponse(BaseModel):
    """Response returned by POST /api/fix-mermaid."""

    mermaid: str
    repaired: bool
