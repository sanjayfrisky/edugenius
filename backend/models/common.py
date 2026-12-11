"""Shared Pydantic types and health check models."""

from typing import Literal

from pydantic import BaseModel

DifficultyLevel = Literal["Beginner", "Intermediate", "Advanced"]


class HealthResponse(BaseModel):
    status: str
    configured_providers: list[str]
