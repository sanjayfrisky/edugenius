"""Pydantic models for Q&A chat endpoints."""

from pydantic import BaseModel, Field

from backend.models.common import DifficultyLevel


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1)
    context: str = ""
    difficulty: DifficultyLevel = "Beginner"
    stream: bool = False


class ChatResponse(BaseModel):
    answer: str
    provider: str
