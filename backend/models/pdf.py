"""Pydantic models for PDF upload and text extraction."""

from pydantic import BaseModel


class UploadPdfResponse(BaseModel):
    extracted_text: str
    filename: str
    character_count: int
