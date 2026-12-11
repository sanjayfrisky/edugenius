"""Pydantic models for Supabase database records."""

from typing import Any

from pydantic import BaseModel, ConfigDict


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
