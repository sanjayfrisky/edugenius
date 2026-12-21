"""API response model for ingestion job progress."""

from pydantic import BaseModel


class IngestionJobStatus(BaseModel):
    id: str
    document_id: str
    status: str
    total_chunks: int = 0
    processed_chunks: int = 0
    failed_chunks: int = 0
    error_message: str | None = None
    current_stage: str | None = None
    failed_stage: str | None = None
    error_category: str | None = None
    diagnostic_message: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
