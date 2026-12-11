"""Supervisor graph nodes for input validation and final study-pack assembly."""

from typing import Any

from backend.ai.agents.state import SupervisorState
from backend.utils import logger, normalize_difficulty


def validate_input_node(state: SupervisorState) -> dict[str, Any]:
    """Validate and normalize incoming study-pack generation inputs."""
    lecture_text = state.get("lecture_text", "")
    if not lecture_text or not lecture_text.strip():
        return {"error": "Please provide lecture or syllabus content."}

    level = normalize_difficulty(state.get("difficulty"))
    logger.info("Supervisor dispatching subgraphs (difficulty=%s).", level)
    return {"difficulty": level, "error": None}


def assemble_study_pack_node(state: SupervisorState) -> dict[str, Any]:
    """Aggregate outputs from summary_agent, mcq_agent, and short_qa_agent."""
    errors: list[str] = []

    summary_data = state.get("summary_data")
    if state.get("summary_error") or summary_data is None:
        errors.append(
            state.get("summary_error") or "Summary Notes Agent produced no data."
        )

    mcqs_data = state.get("mcqs_data")
    if state.get("mcq_error") or mcqs_data is None:
        errors.append(
            state.get("mcq_error") or "MCQ Generation Agent produced no data."
        )

    short_qa_data = state.get("short_qa_data")
    if state.get("short_qa_error") or short_qa_data is None:
        errors.append(
            state.get("short_qa_error") or "Two-Mark Q&A Agent produced no data."
        )

    if errors:
        combined_error = "\n".join(errors)
        logger.error("Supervisor failed: %s", combined_error)
        return {"study_pack": None, "agent_providers": None, "error": combined_error}

    assert summary_data is not None and mcqs_data is not None and short_qa_data is not None

    if len(mcqs_data) != 20 or len(short_qa_data) != 5:
        return {
            "study_pack": None,
            "agent_providers": None,
            "error": "Supervisor validation failed: expected 20 MCQs and 5 short-answer questions.",
        }

    study_pack: dict[str, Any] = {
        "summary": summary_data["summary"],
        "sections": summary_data["sections"],
        "mcqs": mcqs_data,
        "short_questions": short_qa_data,
        "glossary": summary_data["glossary"],
        "study_order": summary_data["study_order"],
    }

    providers = {
        "summary_agent": state.get("summary_provider") or "Unknown",
        "mcq_agent": state.get("mcq_provider") or "Unknown",
        "short_qa_agent": state.get("short_qa_provider") or "Unknown",
    }

    logger.info(
        "Supervisor completed study pack (Summary=%s, MCQ=%s, ShortQA=%s).",
        providers["summary_agent"],
        providers["mcq_agent"],
        providers["short_qa_agent"],
    )

    return {
        "study_pack": study_pack,
        "agent_providers": providers,
        "error": None,
    }
