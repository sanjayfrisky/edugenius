"""Request and response models for the RAG answer endpoint."""

from typing import Any

from pydantic import BaseModel, Field

from backend.ai.rag.schemas import RetrievedChunk
from backend.models.common import DifficultyLevel


class RAGRequest(BaseModel):
    question: str = Field(..., min_length=1)
    document_id: str | None = None
    top_k: int = Field(default=5, ge=1, le=100)
    difficulty: DifficultyLevel = "Beginner"
    stream: bool = False


class RAGSource(BaseModel):
    source_id: str
    chunk_id: str
    document_id: str
    document_name: str
    page_number: int | None = None
    similarity: float


class RAGResponse(BaseModel):
    answer: str
    provider: str
    sources: list[RAGSource]
    retrieved_chunks: list[RetrievedChunk]
