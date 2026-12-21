"""Validation node for the Summary Notes Agent subgraph."""

from typing import Any

from backend.ai.agents.summary_agent.nodes.generate import SUMMARY_PROMPT_TEMPLATE
from backend.ai.llm_client import generate_response
from backend.ai.agents.summary_agent.state import SummaryState
from backend.utils import MAX_LECTURE_CHARS, logger, parse_json_response
from backend.utils.performance import measure_stage

MAX_REPAIR_RESPONSE_CHARS = 16000


def _validate_summary_section(section: Any) -> dict[str, Any]:
    """Normalize a summary section while enforcing its nested structure."""
    if not isinstance(section, dict):
        raise ValueError("Each section must be an object.")
    heading, overview = section.get("heading"), section.get("overview")
    raw_subheadings = section.get("subheadings")
    if not isinstance(heading, str) or not isinstance(overview, str):
        raise ValueError("Section heading and overview must be strings.")
    if not isinstance(raw_subheadings, list):
        raise ValueError(f"Section '{heading}' has invalid subheadings.")
    heading, overview = heading.strip(), overview.strip()
    if not heading:
        raise ValueError("A section is missing its heading.")
    if not overview:
        raise ValueError(f"Section '{heading}' is missing its overview.")
    subheadings = []
    for sub in raw_subheadings:
        if not isinstance(sub, dict):
            raise ValueError("Each subheading must be an object.")
        title, raw_points = sub.get("title"), sub.get("points")
        if not isinstance(title, str):
            raise ValueError("Subheading title must be a string.")
        title = title.strip()
        if not isinstance(raw_points, list):
            raise ValueError("Subheading points must be a list.")
        if not title or not raw_points or any(not isinstance(point, str) or not point.strip() for point in raw_points):
            raise ValueError("Subheading title and points must be non-empty strings.")
        subheadings.append({"title": title, "points": [point.strip() for point in raw_points]})
    return {"heading": heading, "overview": overview, "subheadings": subheadings}


def _validate_glossary(items: list[Any]) -> list[dict[str, str]]:
    """Normalize glossary entries and reject incomplete definitions."""
    glossary = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Each glossary entry must be an object.")
        term, definition = item.get("term"), item.get("definition")
        if not isinstance(term, str) or not isinstance(definition, str) or not term.strip() or not definition.strip():
            raise ValueError("Glossary terms and definitions must be non-empty strings.")
        glossary.append({"term": term.strip(), "definition": definition.strip()})
    return glossary


def _validate_text_items(items: list[Any], label: str) -> list[str]:
    """Normalize a list of non-empty strings using the existing error wording."""
    if any(not isinstance(item, str) or not item.strip() for item in items):
        raise ValueError(f"{label} must be non-empty strings.")
    return [item.strip() for item in items]


def _validate_summary_payload(payload: dict[str, Any]) -> dict[str, Any]:
    required_keys = ("sections", "summary", "glossary", "study_order")
    for key in required_keys:
        if key not in payload or not isinstance(payload[key], list):
            raise ValueError(f"Summary Agent missing or invalid list: '{key}'")

    if len(payload["sections"]) == 0:
        raise ValueError("Summary Agent returned no structured sections.")
    if not payload["summary"]:
        raise ValueError("Summary Agent returned no summary notes.")
    if not payload["study_order"]:
        raise ValueError("Summary Agent returned no study order.")

    normalized_sections = [_validate_summary_section(section) for section in payload["sections"]]
    summary_list = _validate_text_items(payload["summary"], "Summary notes")
    glossary = _validate_glossary(payload["glossary"])
    study_order = _validate_text_items(payload["study_order"], "Study order items")

    return {
        "sections": normalized_sections,
        "summary": summary_list,
        "glossary": glossary,
        "study_order": study_order,
    }


def _repair_prompt(raw_response: str, error: Exception, difficulty: str, lecture_text: str) -> str:
    """Ask once for a complete schema-valid replacement, never patch JSON text."""
    schema_prompt = SUMMARY_PROMPT_TEMPLATE.format(
        difficulty=difficulty,
        lecture_text=lecture_text[:MAX_LECTURE_CHARS],
    )
    return (
        f"{schema_prompt}\n\n"
        "The prior response failed JSON/schema validation. Produce a complete replacement "
        "using the same schema, grounded only in the lecture above. Do not copy malformed "
        "JSON syntax, do not omit required fields, and do not add Markdown fences.\n"
        f"Validation issue: {str(error)[:300]}\n"
        "Prior response to repair (content may be truncated):\n"
        f"{raw_response[:MAX_REPAIR_RESPONSE_CHARS]}"
    )


def validate_summary_node(state: SummaryState) -> dict[str, Any]:
    """Parse and validate the Summary Notes Agent JSON output."""
    if state.get("summary_error"):
        return {"summary_data": None}

    raw_response = state.get("raw_response") or ""
    provider = state.get("summary_provider")

    try:
        with measure_stage("summary_json_parsing", agent_name="summary"):
            parsed = parse_json_response(raw_response)
        with measure_stage("summary_json_validation", agent_name="summary"):
            validated = _validate_summary_payload(parsed)
        logger.info(
            "Summary Notes Agent succeeded via %s (%d sections, %d glossary terms).",
            provider,
            len(validated["sections"]),
            len(validated["glossary"]),
        )
        return {"summary_data": validated, "summary_error": None}
    except (ValueError, TypeError) as exc:
        initial_error = exc
        logger.warning("Summary Notes Agent output invalid; requesting one JSON repair (%s).", type(exc).__name__)

    try:
        repair_prompt = _repair_prompt(
            raw_response,
            initial_error,
            str(state.get("difficulty") or "Beginner"),
            str(state.get("lecture_text") or ""),
        )
        with measure_stage("summary_json_repair", agent_name="summary"):
            repaired_response, repair_error, repair_provider = generate_response(
                repair_prompt,
                max_tokens=3000,
                agent_name="summary_json_repair",
            )
            if repair_error or not repaired_response:
                raise ValueError(repair_error or "Repair provider returned an empty response.")
            with measure_stage("summary_json_parsing", agent_name="summary"):
                repaired_payload = parse_json_response(repaired_response)
            with measure_stage("summary_json_validation", agent_name="summary"):
                validated = _validate_summary_payload(repaired_payload)
        logger.info(
            "Summary Notes Agent JSON repair succeeded via %s (%d sections).",
            repair_provider,
            len(validated["sections"]),
        )
        return {"summary_data": validated, "summary_error": None}
    except Exception as repair_exc:
        logger.error("Summary Notes Agent repair failed (%s).", type(repair_exc).__name__)
        return {
            "summary_data": None,
            "summary_error": "Summary Notes Agent returned invalid output after one repair attempt: "
            f"{repair_exc}",
        }
