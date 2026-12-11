"""Health check endpoint."""

from fastapi import APIRouter

from backend.core.config import get_settings
from backend.models.common import HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health_check():
    """Check backend availability and list configured AI providers (names only)."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        configured_providers=settings.configured_providers,
    )
