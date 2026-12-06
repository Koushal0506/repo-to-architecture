"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    """Central settings for the Repo-to-Architecture backend."""

    max_repo_size_mb: int = 50
    clone_timeout_seconds: int = 60
    github_api_timeout_seconds: float = 5.0
    max_repo_files: int = 300
    max_file_size_bytes: int = 200 * 1024
    faiss_index_dir: str = "./faiss_indexes"
    frontend_origin: str = "http://localhost:5173"
    max_concurrent_ingests: int = 2
    job_ttl_seconds: int = 3600
    max_request_body_bytes: int = 8192

    # LLM & RAG settings (Phase 7)
    llm_provider: Literal["groq", "gemini"] = "groq"
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: float = 30.0
    # Max FAISS L2 distance for normalized all-MiniLM-L6-v2 embeddings;
    # tuned so on-topic code queries pass while off-topic queries are rejected
    # without calling the LLM.
    min_relevance: float = 1.45

    # Rate limiting (Phase 11)
    rate_limit_enabled: bool = True
    rate_limit_ingest: str = "10/minute"
    rate_limit_chat: str = "30/minute"
    rate_limit_diagram: str = "20/minute"

    model_config = SettingsConfigDict(
        env_file=(str(_BACKEND_ENV), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
