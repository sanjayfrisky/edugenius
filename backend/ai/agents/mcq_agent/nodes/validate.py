"""Validation node for the MCQ Agent subgraph."""

import re
from typing import Any

from backend.ai.agents.mcq_agent.state import MCQState
from backend.ai.agents.mcq_agent.nodes.generate import MAX_MCQ_GENERATION_ATTEMPTS
from backend.utils import logger, parse_json_response
from backend.utils.performance import measure_stage

_REQUIRED_OPTION_KEYS = ("A", "B", "C", "D")


def _normalize_question(question: str) -> str:
    """Normalize case, spacing, and punctuation for duplicate detection."""
    return (
        re.sub(r"[^\w]+", " ", question.casefold(), flags=re.UNICODE)
        .strip()
        .replace("_", " ")
    )


def _validate_mcqs_payload(
    payload: dict[str, Any],
    existing_mcqs: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Keep up to 20 structurally valid, unique MCQ objects from the response."""
    mcqs = payload.get("mcqs")
    seen_mcq_questions: set[str] = set()
    validated_mcqs: list[dict[str, Any]] = []

    for item in existing_mcqs or []:
        normalized = _normalize_question(item.get("question", ""))
        if normalized and normalized not in seen_mcq_questions:
            seen_mcq_questions.add(normalized)
            validated_mcqs.append(item)

    if not isinstance(mcqs, list):
        logger.warning("MCQ Agent returned a non-list mcqs value.")
        return validated_mcqs[:20]

    for idx, item in enumerate(mcqs, start=1):
        if len(validated_mcqs) >= 20:
            break
        if not isinstance(item, dict):
            logger.warning("Skipping malformed MCQ object #%d.", idx)
            continue

        question_value = item.get("question")
        question = question_value.strip() if isinstance(question_value, str) else ""
        if not question:
            logger.warning("Skipping MCQ #%d with an empty or invalid question.", idx)
            continue

        normalized_q = _normalize_question(question)
        if not normalized_q:
            logger.warning("Skipping MCQ #%d with no meaningful question text.", idx)
            continue
        if normalized_q in seen_mcq_questions:
            logger.warning("Skipping duplicate MCQ at #%d.", idx)
            continue

        options = item.get("options")
        if not isinstance(options, dict):
            logger.warning("Skipping MCQ #%d with missing options.", idx)
            continue

        validated_options: dict[str, str] = {}
        invalid_options = False
        for key in _REQUIRED_OPTION_KEYS:
            option_value = options.get(key)
            val = option_value.strip() if isinstance(option_value, str) else ""
            if not val:
                invalid_options = True
                break
            validated_options[key] = val
        if invalid_options:
            logger.warning("Skipping MCQ #%d with incomplete options.", idx)
            continue

        answer_value = item.get("answer")
        answer = answer_value.strip().upper() if isinstance(answer_value, str) else ""
        if answer not in _REQUIRED_OPTION_KEYS:
            logger.warning("Skipping MCQ #%d with invalid answer key.", idx)
            continue

        explanation_value = item.get("explanation")
        explanation = explanation_value.strip() if isinstance(explanation_value, str) else ""
        if not explanation:
            logger.warning("Skipping MCQ #%d with missing explanation.", idx)
            continue

        seen_mcq_questions.add(normalized_q)
        validated_mcqs.append(
            {
                "question": question,
                "options": validated_options,
                "answer": answer,
                "explanation": explanation,
            }
        )

    raw_count = len(mcqs)
    if raw_count != 20:
        logger.info(
            "MCQ Agent returned %d objects; retained %d valid unique questions.",
            raw_count,
            len(validated_mcqs),
        )
    return validated_mcqs[:20]


def validate_mcqs_node(state: MCQState) -> dict[str, Any]:
    """Parse and validate the MCQ Agent JSON output."""
    if state.get("mcq_error"):
        return {"mcqs_data": state.get("mcqs_data")}

    raw_response = state.get("raw_response") or ""
    provider = state.get("mcq_provider")

    try:
        with measure_stage("mcq_json_parsing", agent_name="mcq"):
            parsed = parse_json_response(raw_response)
        with measure_stage("mcq_json_validation", agent_name="mcq"):
            validated = _validate_mcqs_payload(parsed, state.get("mcqs_data"))
        if len(validated) == 20:
            logger.info("MCQ Generation Agent succeeded via %s (20 valid MCQs).", provider)
            return {"mcqs_data": validated, "mcq_error": None}

        attempts = state.get("generation_attempts", 0)
        if attempts < MAX_MCQ_GENERATION_ATTEMPTS:
            logger.info(
                "mcq_validation_repair attempt=%d valid_count=%d requested_count=%d max_attempts=%d reason=insufficient_valid_questions",
                attempts,
                len(validated),
                20 - len(validated),
                MAX_MCQ_GENERATION_ATTEMPTS,
            )
            return {"mcqs_data": validated, "mcq_error": None}

        error = (
            f"MCQ Agent produced {len(validated)} valid unique questions after "
            f"{attempts} generation attempts; exactly 20 are required."
        )
        logger.error("MCQ Generation Agent validation error: %s", error)
        return {"mcqs_data": None, "mcq_error": error}
    except (ValueError, TypeError, AttributeError) as exc:
        attempts = state.get("generation_attempts", 0)
        existing = state.get("mcqs_data") or []
        if attempts < MAX_MCQ_GENERATION_ATTEMPTS:
            logger.warning(
                "mcq_validation_repair attempt=%d valid_count=%d requested_count=%d max_attempts=%d reason=invalid_json error_type=%s",
                attempts,
                len(existing),
                20 - len(existing),
                MAX_MCQ_GENERATION_ATTEMPTS,
                type(exc).__name__,
            )
            return {"mcqs_data": existing, "mcq_error": None}
        error = f"MCQ Agent returned invalid output after {attempts} attempts: {exc}"
        logger.error("MCQ Generation Agent validation error: %s", error)
        return {"mcqs_data": None, "mcq_error": error}
