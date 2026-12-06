"""Pydantic response schemas for API endpoints."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response returned by GET /api/health."""

    status: str
    version: str
