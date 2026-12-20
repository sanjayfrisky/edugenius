"""JSON parsing and sanitization helpers for LLM responses."""

import json
from typing import Any


def parse_json_response(raw_text: str) -> dict[str, Any]:
    """Parse a complete JSON object, allowing a BOM and one standard code fence."""
    if not isinstance(raw_text, str):
        raise ValueError("Expected a JSON response string.")
    cleaned = raw_text.lstrip("\ufeff").strip()
    if cleaned.startswith("```"):
        first_line, separator, body = cleaned.partition("\n")
        fence_type = first_line[3:].strip().casefold()
        if not separator or fence_type not in {"", "json"} or not body.rstrip().endswith("```"):
            raise ValueError("Malformed Markdown code fence around JSON response.")
        cleaned = body.rstrip()[:-3].strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid or incomplete JSON response at line {exc.lineno}, column {exc.colno}."
        ) from None
    if not isinstance(parsed, dict):
        raise ValueError("Expected a JSON object at the top level.")
    return parsed
