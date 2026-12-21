"""State definition for the Two-Mark Q&A Agent subgraph."""

from typing import Any, TypedDict


class ShortQAState(TypedDict, total=False):
    lecture_text: str
    difficulty: str
    raw_response: str | None
    short_qa_data: list[dict[str, str]] | None
    short_qa_provider: str | None
    short_qa_error: str | None
    generation_attempts: int
    stream_callback: Any
