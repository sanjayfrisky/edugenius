"""Token-estimate-aware chunking and deterministic summary merging."""

from dataclasses import dataclass
import os
import re
from typing import Any

_PAGE_MARKER = re.compile(r"^\s*---\s*Page\s+(\d+)\s*---\s*$", re.IGNORECASE)
_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")


@dataclass(frozen=True)
class SummaryChunk:
    """A contiguous source section with optional original PDF page numbers."""

    number: int
    text: str
    estimated_tokens: int
    pages: tuple[int, ...]


@dataclass(frozen=True)
class _TextUnit:
    text: str
    page: int | None


def estimate_tokens(text: str) -> int:
    """Conservatively estimate tokens without adding a tokenizer dependency."""
    return (len(text) + 2) // 3


def configured_chunk_budget() -> int:
    """Read a bounded chunk budget and reserve Groq TPM for prompt and output."""
    try:
        configured = max(256, min(int(os.getenv("SUMMARY_CHUNK_TOKEN_BUDGET", "1600")), 8000))
    except ValueError:
        configured = 1600
    try:
        tpm_budget = max(1, min(int(os.getenv("GROQ_TPM_BUDGET", "8000")), 100000))
    except ValueError:
        tpm_budget = 8000
    output_reserve = min(1800, max(256, tpm_budget // 3))
    input_budget = tpm_budget - output_reserve - 700
    if input_budget < 256:
        raise ValueError("Configured Groq TPM budget is too small for a safe summary request.")
    return min(configured, input_budget)


def configured_max_chunks() -> int:
    """Bound total requests so a very large input cannot create unbounded work."""
    try:
        return max(1, min(int(os.getenv("SUMMARY_MAX_CHUNKS", "24")), 100))
    except ValueError:
        return 24


def _split_oversized_paragraph(paragraph: str, page: int | None, max_tokens: int) -> list[_TextUnit]:
    sentences = [part.strip() for part in _SENTENCE_BOUNDARY.split(paragraph) if part.strip()]
    units: list[_TextUnit] = []
    for sentence in sentences:
        if estimate_tokens(sentence) <= max_tokens:
            units.append(_TextUnit(sentence, page))
            continue
        words = sentence.split()
        current: list[str] = []
        for word in words:
            candidate = " ".join((*current, word))
            if current and estimate_tokens(candidate) > max_tokens:
                units.append(_TextUnit(" ".join(current), page))
                current = [word]
            else:
                current.append(word)
        if current:
            units.append(_TextUnit(" ".join(current), page))
    return units


def _source_units(text: str, max_tokens: int) -> list[_TextUnit]:
    units: list[_TextUnit] = []
    paragraph_lines: list[str] = []
    current_page: int | None = None

    def flush_paragraph() -> None:
        paragraph = " ".join(line.strip() for line in paragraph_lines if line.strip()).strip()
        paragraph_lines.clear()
        if not paragraph:
            return
        if estimate_tokens(paragraph) <= max_tokens:
            units.append(_TextUnit(paragraph, current_page))
        else:
            units.extend(_split_oversized_paragraph(paragraph, current_page, max_tokens))

    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        page_match = _PAGE_MARKER.match(line)
        if page_match:
            flush_paragraph()
            current_page = int(page_match.group(1))
        elif not line.strip():
            flush_paragraph()
        else:
            paragraph_lines.append(line)
    flush_paragraph()
    return units


def _render_units(units: list[_TextUnit]) -> tuple[str, tuple[int, ...]]:
    rendered: list[str] = []
    pages: list[int] = []
    previous_page: int | None = None
    for unit in units:
        if unit.page is not None and unit.page != previous_page:
            rendered.append(f"--- Page {unit.page} ---")
            if unit.page not in pages:
                pages.append(unit.page)
        rendered.append(unit.text)
        previous_page = unit.page
    return "\n\n".join(rendered), tuple(pages)


def split_summary_text(
    text: str,
    *,
    max_tokens: int | None = None,
    max_chunks: int | None = None,
) -> list[SummaryChunk]:
    """Split on paragraph, sentence, then word boundaries without dropping text."""
    budget = max_tokens or configured_chunk_budget()
    chunk_limit = max_chunks or configured_max_chunks()
    if budget < 1 or chunk_limit < 1:
        raise ValueError("Summary chunk limits must be positive.")

    units = _source_units(text, budget)
    grouped: list[list[_TextUnit]] = []
    current: list[_TextUnit] = []
    current_tokens = 0
    for unit in units:
        unit_tokens = estimate_tokens(unit.text)
        if current and current_tokens + unit_tokens > budget:
            grouped.append(current)
            current = []
            current_tokens = 0
        current.append(unit)
        current_tokens += unit_tokens
    if current:
        grouped.append(current)
    if len(grouped) > chunk_limit:
        raise ValueError(
            f"Lecture requires {len(grouped)} summary chunks; the configured limit is {chunk_limit}. "
            "Reduce the input or raise SUMMARY_MAX_CHUNKS."
        )

    chunks: list[SummaryChunk] = []
    for number, group in enumerate(grouped, start=1):
        chunk_text, pages = _render_units(group)
        chunks.append(SummaryChunk(number, chunk_text, estimate_tokens(chunk_text), pages))
    return chunks


def _normalized_key(value: str) -> str:
    return " ".join(value.casefold().split())


def merge_summary_chunks(summaries: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge all chunk results, deduplicating repeated headings, points and terms."""
    if not summaries:
        raise ValueError("No chunk summaries were available to merge.")
    sections: list[dict[str, Any]] = []
    section_indexes: dict[str, int] = {}
    summary_points: list[str] = []
    summary_keys: set[str] = set()
    glossary: list[dict[str, str]] = []
    glossary_indexes: dict[str, int] = {}
    study_order: list[str] = []
    study_order_keys: set[str] = set()

    for result in summaries:
        for section in result["sections"]:
            heading_key = _normalized_key(section["heading"])
            if heading_key not in section_indexes:
                section_indexes[heading_key] = len(sections)
                copied_subheadings = []
                for subheading in section["subheadings"]:
                    seen_points: set[str] = set()
                    unique_points = []
                    for point in subheading["points"]:
                        point_key = _normalized_key(point)
                        if point_key not in seen_points:
                            seen_points.add(point_key)
                            unique_points.append(point)
                    copied_subheadings.append({**subheading, "points": unique_points})
                sections.append({**section, "subheadings": copied_subheadings})
            else:
                existing = sections[section_indexes[heading_key]]
                if _normalized_key(section["overview"]) not in _normalized_key(existing["overview"]):
                    existing["overview"] = f"{existing['overview']} {section['overview']}".strip()
                sub_indexes = {_normalized_key(item["title"]): item for item in existing["subheadings"]}
                for incoming in section["subheadings"]:
                    key = _normalized_key(incoming["title"])
                    if key not in sub_indexes:
                        copied = {**incoming, "points": list(incoming["points"])}
                        existing["subheadings"].append(copied)
                        sub_indexes[key] = copied
                    else:
                        known = {_normalized_key(point) for point in sub_indexes[key]["points"]}
                        for point in incoming["points"]:
                            normalized_point = _normalized_key(point)
                            if normalized_point not in known:
                                sub_indexes[key]["points"].append(point)
                                known.add(normalized_point)
        for point in result["summary"]:
            key = _normalized_key(point)
            if key not in summary_keys:
                summary_keys.add(key)
                summary_points.append(point)
        for item in result["glossary"]:
            key = _normalized_key(item["term"])
            if key not in glossary_indexes:
                glossary_indexes[key] = len(glossary)
                glossary.append(dict(item))
            else:
                existing = glossary[glossary_indexes[key]]
                definitions = {_normalized_key(part) for part in existing["definition"].split("; ")}
                if _normalized_key(item["definition"]) not in definitions:
                    existing["definition"] = f"{existing['definition']}; {item['definition']}"
        for topic in result["study_order"]:
            key = _normalized_key(topic)
            if key not in study_order_keys:
                study_order_keys.add(key)
                study_order.append(topic)

    return {
        "sections": sections,
        "summary": summary_points,
        "glossary": glossary,
        "study_order": study_order,
    }
