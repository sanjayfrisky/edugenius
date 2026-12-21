"""Supervisor state definition for coordinating the three study-pack subgraphs."""

from typing import Any, TypedDict


class SupervisorState(TypedDict, total=False):
    lecture_text: str
    difficulty: str
    cache_key: str | None
    summary_data: dict[str, Any] | None
    summary_provider: str | None
    summary_error: str | None
    mcqs_data: list[dict[str, Any]] | None
    mcq_provider: str | None
    mcq_error: str | None
    short_qa_data: list[dict[str, str]] | None
    short_qa_provider: str | None
    short_qa_error: str | None
    study_pack: dict[str, Any] | None
    agent_providers: dict[str, str] | None
    error: str | None
    stream_callback: Any
