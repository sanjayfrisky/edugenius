"""Validation node for the Summary Notes Agent subgraph."""

from typing import Any

from backend.ai.agents.summary_agent.state import SummaryState
from backend.utils import logger, parse_json_response


def _validate_summary_payload(payload: dict[str, Any]) -> dict[str, Any]:
    required_keys = ("sections", "glossary", "study_order")
    for key in required_keys:
        if key not in payload or not isinstance(payload[key], list):
            raise ValueError(f"Summary Agent missing or invalid list: '{key}'")

    if len(payload["sections"]) == 0:
        raise ValueError("Summary Agent returned no structured sections.")

    normalized_sections: list[dict[str, Any]] = []
    derived_summary: list[str] = []

    for section in payload["sections"]:
        if not isinstance(section, dict):
            raise ValueError("Each section must be an object.")
        heading = str(section.get("heading", "")).strip()
        overview = str(section.get("overview", "")).strip()
        raw_subheadings = section.get("subheadings", [])
        if not heading:
            raise ValueError("A section is missing its heading.")
        if not isinstance(raw_subheadings, list):
            raise ValueError(f"Section '{heading}' has invalid subheadings.")

        subheadings: list[dict[str, Any]] = []
        for sub in raw_subheadings:
            if not isinstance(sub, dict):
                raise ValueError("Each subheading must be an object.")
            title = str(sub.get("title", "")).strip()
            raw_points = sub.get("points", [])
            if not isinstance(raw_points, list):
                raise ValueError("Subheading points must be a list.")
            points = [str(pt).strip() for pt in raw_points if str(pt).strip()]
            if title and points:
                subheadings.append({"title": title, "points": points})

        normalized_sections.append(
            {
                "heading": heading,
                "overview": overview,
                "subheadings": subheadings,
            }
        )
        if overview:
            derived_summary.append(f"{heading}: {overview}")
        elif subheadings:
            derived_summary.append(f"{heading}: {subheadings[0]['points'][0]}")

    raw_summary = payload.get("summary", [])
    summary_list = (
        [str(item).strip() for item in raw_summary if str(item).strip()]
        if isinstance(raw_summary, list)
        else []
    )
    if not summary_list:
        summary_list = derived_summary

    if not summary_list:
        raise ValueError("Summary Agent produced empty summary notes.")

    glossary: list[dict[str, str]] = []
    for item in payload["glossary"]:
        if not isinstance(item, dict):
            continue
        term = str(item.get("term", "")).strip()
        definition = str(item.get("definition", "")).strip()
        if term and definition:
            glossary.append({"term": term, "definition": definition})

    study_order = [
        str(item).strip()
        for item in payload["study_order"]
        if str(item).strip()
    ]
    if not study_order:
        study_order = [sec["heading"] for sec in normalized_sections]

    return {
        "sections": normalized_sections,
        "summary": summary_list,
        "glossary": glossary,
        "study_order": study_order,
    }


def validate_summary_node(state: SummaryState) -> dict[str, Any]:
    """Parse and validate the Summary Notes Agent JSON output."""
    if state.get("summary_error"):
        return {"summary_data": None}

    raw_response = state.get("raw_response") or ""
    provider = state.get("summary_provider")

    try:
        parsed = parse_json_response(raw_response)
        validated = _validate_summary_payload(parsed)
        logger.info(
            "Summary Notes Agent succeeded via %s (%d sections, %d glossary terms).",
            provider,
            len(validated["sections"]),
            len(validated["glossary"]),
        )
        return {"summary_data": validated, "summary_error": None}
    except (ValueError, TypeError) as exc:
        logger.error("Summary Notes Agent validation error: %s", exc)
        return {
            "summary_data": None,
            "summary_error": f"Summary Notes Agent returned invalid output: {exc}",
        }
