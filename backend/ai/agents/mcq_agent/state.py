"""State definition for the MCQ Generation Agent subgraph."""

from typing import Any, TypedDict


class MCQState(TypedDict, total=False):
    lecture_text: str
    difficulty: str
    raw_response: str | None
    mcqs_data: list[dict[str, Any]] | None
    mcq_provider: str | None
    mcq_error: str | None
    generation_attempts: int
    stream_callback: Any
