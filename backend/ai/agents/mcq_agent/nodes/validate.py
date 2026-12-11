"""Validation node for the MCQ Agent subgraph."""

from typing import Any

from backend.ai.agents.mcq_agent.state import MCQState
from backend.utils import logger, parse_json_response

_REQUIRED_OPTION_KEYS = ("A", "B", "C", "D")


def _validate_mcqs_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    mcqs = payload.get("mcqs")

    if not isinstance(mcqs, list) or len(mcqs) != 20:
        count = len(mcqs) if isinstance(mcqs, list) else 0
        raise ValueError(
            f"MCQ Agent generated {count} MCQs instead of exactly 20."
        )

    seen_mcq_questions: set[str] = set()
    validated_mcqs: list[dict[str, Any]] = []

    for idx, item in enumerate(mcqs, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"MCQ #{idx} is not a valid object.")

        question = str(item.get("question", "")).strip()
        if not question:
            raise ValueError(f"MCQ #{idx} has an empty question.")

        normalized_q = question.lower()
        if normalized_q in seen_mcq_questions:
            raise ValueError(f"Duplicate MCQ detected at #{idx}.")
        seen_mcq_questions.add(normalized_q)

        options = item.get("options")
        if not isinstance(options, dict):
            raise ValueError(f"MCQ #{idx} is missing options.")

        validated_options: dict[str, str] = {}
        for key in _REQUIRED_OPTION_KEYS:
            val = str(options.get(key, "")).strip()
            if not val:
                raise ValueError(f"MCQ #{idx} is missing option '{key}'.")
            validated_options[key] = val

        answer = str(item.get("answer", "")).strip().upper()
        if answer not in _REQUIRED_OPTION_KEYS:
            raise ValueError(
                f"MCQ #{idx} has invalid answer '{answer}' (expected A, B, C, or D)."
            )

        explanation = str(item.get("explanation", "")).strip()
        if not explanation:
            raise ValueError(f"MCQ #{idx} is missing an explanation.")

        validated_mcqs.append(
            {
                "question": question,
                "options": validated_options,
                "answer": answer,
                "explanation": explanation,
            }
        )

    return validated_mcqs


def validate_mcqs_node(state: MCQState) -> dict[str, Any]:
    """Parse and validate the MCQ Agent JSON output."""
    if state.get("mcq_error"):
        return {"mcqs_data": None}

    raw_response = state.get("raw_response") or ""
    provider = state.get("mcq_provider")

    try:
        parsed = parse_json_response(raw_response)
        validated = _validate_mcqs_payload(parsed)
        logger.info("MCQ Generation Agent succeeded via %s (20 MCQs).", provider)
        return {"mcqs_data": validated, "mcq_error": None}
    except (ValueError, TypeError) as exc:
        logger.error("MCQ Generation Agent validation error: %s", exc)
        return {
            "mcqs_data": None,
            "mcq_error": f"MCQ Generation Agent returned invalid output: {exc}",
        }
