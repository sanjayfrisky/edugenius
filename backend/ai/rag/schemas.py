"""Pydantic schemas for the EduGenius AI RAG pipeline."""

from typing import Any

from pydantic import BaseModel, Field


class ExtractedPage(BaseModel):
    page_number: int = Field(..., ge=1)
    text: str
    char_count: int = Field(..., ge=0)
    metadata: dict[str, Any] = Field(default_factory=dict)


class IngestedDocument(BaseModel):
    document_id: str
    user_id: str
    title: str
    file_name: str
    file_path: str
    total_pages: int = Field(..., ge=1)
    total_characters: int = Field(..., ge=0)
    pages: list[ExtractedPage]
    metadata: dict[str, Any] = Field(default_factory=dict)


class DocumentChunk(BaseModel):
    """A text chunk ready for embedding, retaining its source location."""

    document_id: str
    user_id: str
    chunk_index: int = Field(..., ge=0)
    content: str
    page_number: int = Field(..., ge=1)
    metadata: dict[str, Any] = Field(default_factory=dict)
    content_hash: str


class RetrievedChunk(BaseModel):
    """A ranked chunk returned by authenticated semantic search."""

    chunk_id: str
    document_id: str
    user_id: str
    chunk_index: int = Field(..., ge=0)
    content: str
    page_number: int | None = Field(default=None, ge=1)
    metadata: dict[str, Any] = Field(default_factory=dict)
    content_hash: str
    similarity: float = Field(..., ge=-1.0, le=1.0)


class IngestionResult(BaseModel):
    job_id: str
    status: str
    document: IngestedDocument
