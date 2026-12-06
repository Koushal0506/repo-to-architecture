"""Application configuration loaded from environment variables."""

from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings for the backend server.

    Reads values from environment variables or a local `.env` file.
    If no `.env` file exists, safe default values are used so the app
    can still start in Phase 1.
    """

    # LLM settings (keys are optional in Phase 1 and never logged)
    LLM_PROVIDER: Literal["groq", "gemini"] = "groq"
    GROQ_API_KEY: str | None = None
    GEMINI_API_KEY: str | None = None

    # CORS: allow only our frontend origin
    FRONTEND_ORIGIN: str = "http://localhost:5173"

    # Storage and repository safety limits
    FAISS_INDEX_DIR: str = "./faiss_indexes"
    MAX_REPO_FILES: int = 300
    MAX_REPO_SIZE_MB: int = 50

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


# Single shared settings instance imported across the backend
settings = Settings()
