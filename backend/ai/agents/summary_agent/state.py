"""State definition for the Summary Notes Agent subgraph."""

from typing import Any, TypedDict


class SummaryState(TypedDict, total=False):
    lecture_text: str
    difficulty: str
    raw_response: str | None
    summary_data: dict[str, Any] | None
    summary_provider: str | None
    summary_error: str | None
    stream_callback: Any
    document_id: str | None
