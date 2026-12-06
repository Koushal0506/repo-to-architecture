"""LLM factory reading provider and API keys strictly from backend settings."""

import logging
import time
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

from app.config import get_settings

logger = logging.getLogger(__name__)


class ConfigError(Exception):
    """Raised when required LLM configuration (such as an API key) is missing."""


def is_llm_configured() -> bool:
    """Return True when the active LLM provider has a non-placeholder API key."""
    settings = get_settings()
    if settings.llm_provider == "groq":
        key = (settings.groq_api_key or "").strip()
    elif settings.llm_provider == "gemini":
        key = (settings.gemini_api_key or "").strip()
    else:
        return False
    return bool(key) and not key.startswith("replace-with-")


def is_transient_llm_error(exc: Exception) -> bool:
    """Return True for transient network/timeout/5xx errors that warrant one retry."""
    if isinstance(exc, ConfigError):
        return False
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    # Never retry rate-limit errors (429) or auth errors (401/403).
    if "ratelimit" in name or "rate_limit" in msg or "429" in msg:
        return False
    if "401" in msg or "403" in msg or "authentication" in name:
        return False
    return any(
        token in name or token in msg
        for token in (
            "timeout",
            "timed out",
            "apiconnection",
            "connection",
            "internalserver",
            "serviceunavailable",
            "500",
            "502",
            "503",
            "504",
        )
    )


def invoke_with_retry(
    chain: Any,
    inputs: Any,
    max_retries: int = 1,
    backoff_seconds: float = 1.0,
) -> Any:
    """Invoke a LangChain runnable with one retry + backoff on transient LLM errors."""
    for attempt in range(max_retries + 1):
        try:
            return chain.invoke(inputs)
        except Exception as exc:
            if attempt < max_retries and is_transient_llm_error(exc):
                logger.warning(
                    "Transient LLM error (%s); retrying in %.1fs",
                    type(exc).__name__,
                    backoff_seconds,
                )
                time.sleep(backoff_seconds)
                continue
            raise


def get_llm() -> BaseChatModel:
    """Instantiate the configured chat model (Groq or Gemini) with temperature=0."""
    settings = get_settings()
    provider = settings.llm_provider

    if provider == "groq":
        api_key = (settings.groq_api_key or "").strip()
        if not api_key or api_key.startswith("replace-with-"):
            raise ConfigError("Set GROQ_API_KEY in backend/.env")
        return ChatGroq(
            model=settings.groq_model,
            temperature=0,
            api_key=api_key,
            timeout=settings.llm_timeout_seconds,
        )

    if provider == "gemini":
        api_key = (settings.gemini_api_key or "").strip()
        if not api_key or api_key.startswith("replace-with-"):
            raise ConfigError("Set GEMINI_API_KEY in backend/.env")
        return ChatGoogleGenerativeAI(
            model=settings.gemini_model,
            temperature=0,
            api_key=api_key,
            request_timeout=settings.llm_timeout_seconds,
        )

    raise ConfigError(f"Unsupported LLM_PROVIDER: {provider}")
