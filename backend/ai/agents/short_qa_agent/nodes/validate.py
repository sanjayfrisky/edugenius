"""Validation node for the Two-Mark Q&A Agent subgraph."""

from typing import Any

from backend.ai.agents.short_qa_agent.state import ShortQAState
from backend.utils import logger, parse_json_response


def _validate_short_qa_payload(payload: dict[str, Any]) -> list[dict[str, str]]:
    short_questions = payload.get("short_questions")

    if not isinstance(short_questions, list) or len(short_questions) != 5:
        count = len(short_questions) if isinstance(short_questions, list) else 0
        raise ValueError(
            f"Two-Mark Q&A Agent generated {count} questions instead of exactly 5."
        )

    validated_short: list[dict[str, str]] = []
    for idx, item in enumerate(short_questions, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Short-answer question #{idx} is not a valid object.")
        question = str(item.get("question", "")).strip()
        answer = str(item.get("answer", "")).strip()
        if not question or not answer:
            raise ValueError(
                f"Short-answer question #{idx} is missing question or model answer."
            )
        validated_short.append({"question": question, "answer": answer})

    return validated_short


def validate_short_qa_node(state: ShortQAState) -> dict[str, Any]:
    """Parse and validate the Two-Mark Q&A Agent JSON output."""
    if state.get("short_qa_error"):
        return {"short_qa_data": None}

    raw_response = state.get("raw_response") or ""
    provider = state.get("short_qa_provider")

    try:
        parsed = parse_json_response(raw_response)
        validated = _validate_short_qa_payload(parsed)
        logger.info(
            "Two-Mark Q&A Agent succeeded via %s (5 short questions).",
            provider,
        )
        return {"short_qa_data": validated, "short_qa_error": None}
    except (ValueError, TypeError) as exc:
        logger.error("Two-Mark Q&A Agent validation error: %s", exc)
        return {
            "short_qa_data": None,
            "short_qa_error": f"Two-Mark Q&A Agent returned invalid output: {exc}",
        }
