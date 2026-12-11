"""JSON parsing and sanitization helpers for LLM responses."""

import json
import re
from typing import Any


def parse_json_response(raw_text: str) -> dict[str, Any]:
    """Strip optional Markdown fences and parse a JSON object."""
    cleaned = re.sub(
        r"^\s*```(?:json)?\s*|\s*```\s*$",
        "",
        raw_text.strip(),
        flags=re.IGNORECASE,
    )
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("Expected a JSON object at the top level.")
    return parsed
