"""Pydantic models for Supabase database records."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ProfileCreate(BaseModel):
    full_name: str | None = None
    email: str | None = None

    model_config = ConfigDict(extra="allow")


class ProfileRecord(BaseModel):
    id: str
    email: str | None = None
    full_name: str | None = None

    model_config = ConfigDict(extra="allow")


class StudyDocumentRecord(BaseModel):
    id: str | None = None
    user_id: str
    filename: str | None = None
    created_at: str | None = None

    model_config = ConfigDict(extra="allow")


class StudyPackRecord(BaseModel):
    id: str | None = None
    user_id: str
    content: dict[str, Any] | None = None
    created_at: str | None = None

    model_config = ConfigDict(extra="allow")


class DocumentChunkRecord(BaseModel):
    id: str | None = None
    document_id: str
    user_id: str
    chunk_index: int
    content: str
    page_number: int | None = None
    embedding: list[float]
    embedding_model: str = "gemini-embedding-001"
    metadata: dict[str, Any] = Field(default_factory=dict)
    content_hash: str
    created_at: str | None = None

    model_config = ConfigDict(extra="allow")


class IngestionJobRecord(BaseModel):
    id: str | None = None
    document_id: str
    user_id: str
    status: str = "pending"
    total_chunks: int = 0
    processed_chunks: int = 0
    failed_chunks: int = 0
    error_message: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
    created_at: str | None = None

    model_config = ConfigDict(extra="allow")
