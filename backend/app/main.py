"""FastAPI application entry point."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.schemas import HealthResponse

app = FastAPI(
    title="Repo-to-Architecture API",
    version="0.1.0",
    description="Backend API for Repo-to-Architecture.",
)

# Allow requests only from the configured frontend origin (never "*")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/api/health", response_model=HealthResponse, tags=["Health"])
def health_check() -> HealthResponse:
    """Simple health check endpoint used by the frontend to verify connectivity."""
    return HealthResponse(status="ok", version="0.1.0")
