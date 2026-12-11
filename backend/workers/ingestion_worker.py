"""Ingestion worker entry point; can run inline or from a future task runner."""

from typing import Any

from backend.services.ingestion_service import process_document_ingestion


def run_ingestion_worker(
    authenticated_user: Any,
    document_id: str,
    *,
    batch_size: int = 20,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Process one document without requiring Redis or Celery."""
    return process_document_ingestion(
        authenticated_user,
        document_id,
        batch_size=batch_size,
        job_id=job_id,
    )
