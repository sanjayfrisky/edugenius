"""Server-Sent Events formatting helpers."""

import json
from typing import Any


def encode_sse(data: dict[str, Any]) -> str:
    """Encode one JSON event as an SSE data frame."""
    return f"data: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"
