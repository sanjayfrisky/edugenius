"""Pydantic models for PDF upload and text extraction."""

from pydantic import BaseModel


class UploadPdfResponse(BaseModel):
    extracted_text: str
    filename: str
    character_count: int
    document_id: str
    ingestion_job_id: str
    ingestion_status: str
