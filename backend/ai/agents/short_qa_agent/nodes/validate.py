"""Validation node for the Two-Mark Q&A Agent subgraph."""

from typing import Any

from backend.ai.agents.short_qa_agent.state import ShortQAState
from backend.utils import logger, parse_json_response
from backend.utils.performance import measure_stage
from backend.ai.agents.short_qa_agent.nodes.generate import MAX_SHORT_QA_GENERATION_ATTEMPTS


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
        question_value = item.get("question")
        answer_value = item.get("answer")
        question = question_value.strip() if isinstance(question_value, str) else ""
        answer = answer_value.strip() if isinstance(answer_value, str) else ""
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
        with measure_stage("short_qa_json_parsing", agent_name="short_qa"):
            parsed = parse_json_response(raw_response)
        with measure_stage("short_qa_json_validation", agent_name="short_qa"):
            validated = _validate_short_qa_payload(parsed)
        logger.info(
            "Two-Mark Q&A Agent succeeded via %s (5 short questions).",
            provider,
        )
        return {"short_qa_data": validated, "short_qa_error": None}
    except (ValueError, TypeError) as exc:
        attempts = state.get("generation_attempts", 0)
        if attempts < MAX_SHORT_QA_GENERATION_ATTEMPTS:
            logger.warning(
                "short_qa_validation_retry attempt=%d max_attempts=%d error_type=%s",
                attempts, MAX_SHORT_QA_GENERATION_ATTEMPTS, type(exc).__name__,
            )
            return {"short_qa_data": None, "short_qa_error": None, "generation_attempts": attempts}
        logger.error("Two-Mark Q&A Agent validation error: %s", exc)
        return {
            "short_qa_data": None,
            "short_qa_error": (
                "Two-Mark Q&A Agent returned invalid output after "
                f"{attempts} generation attempts: {exc}"
            ),
        }
