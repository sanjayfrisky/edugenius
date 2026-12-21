"""Generation node for the Summary Notes Agent subgraph."""

import json
import time
from typing import Any

from backend.ai.agents.summary_agent.chunking import (
    SummaryChunk,
    estimate_tokens,
    merge_summary_chunks,
    split_summary_text,
)
from backend.ai.agents.summary_agent.state import SummaryState
from backend.ai.llm_client import generate_response, generate_response_with_callback, stream_was_cancelled
from backend.utils import logger, normalize_difficulty
from backend.utils.performance import log_stage, measure_stage
from modules.ai_generator import get_last_provider_metrics

SUMMARY_PROMPT_TEMPLATE = """
You are Agent 1 (Summary Notes Agent) in an educational AI system.

Analyze ONLY the supplied lecture or syllabus content and create structured,
well-organized study notes, a key terms glossary, and a suggested study order.

Student difficulty level: {difficulty}

Return your response as valid JSON only.
Do not use Markdown code fences.

Use exactly this JSON structure:

{{
    "sections": [
        {{
            "heading": "Main Topic Heading",
            "overview": "Brief 1-2 sentence explanation of this topic",
            "subheadings": [
                {{
                    "title": "Subtopic Title",
                    "points": [
                        "Clear explanation or key takeaway grounded in the source"
                    ]
                }}
            ]
        }}
    ],
    "summary": [
        "Concise high-level summary point 1",
        "Concise high-level summary point 2"
    ],
    "glossary": [
        {{
            "term": "Important term",
            "definition": "Clear definition grounded in the lecture"
        }}
    ],
    "study_order": [
        "First topic to study",
        "Second topic to study"
    ]
}}

Requirements:
1. Use concise, source-grounded notes at the requested difficulty.
2. Include every required field; escape quotes, backslashes, and newlines inside JSON strings.
3. Return one complete JSON object only. Never stop mid-string or mid-object.
4. Preserve important definitions, formulas, and examples from this source chunk.
5. This is one part of a larger lecture; do not invent content from other parts.

LECTURE CONTENT:
{lecture_text}
"""

SUMMARY_CHUNK_OUTPUT_TOKENS = 2400
SUMMARY_CHUNK_MAX_ATTEMPTS = 2


def _chunk_prompt(level: str, chunk: SummaryChunk, total_chunks: int) -> str:
    page_range = (
        f"Pages {chunk.pages[0]}-{chunk.pages[-1]}"
        if len(chunk.pages) > 1
        else f"Page {chunk.pages[0]}" if chunk.pages else "No PDF page markers"
    )
    prompt = SUMMARY_PROMPT_TEMPLATE.format(difficulty=level, lecture_text=chunk.text)
    return f"Chunk {chunk.number} of {total_chunks} ({page_range}).\n\n{prompt}"


def _retryable_chunk_error(error: str | None) -> bool:
    """Retry only transient failures; quota, billing and auth errors are terminal."""
    message = (error or "").casefold()
    permanent_categories = ("daily_quota", "rate_limit", "billing", "authentication", "missing_dependency", "prompt_too_large")
    if any(f"[{category}]" in message or category in message for category in permanent_categories):
        return False
    return any(marker in message for marker in ("timeout", "provider_unavailable", "truncated_output", "truncated", "504"))


def _repair_chunk_prompt(level: str, chunk: SummaryChunk, total_chunks: int, raw: str, error: str) -> str:
    source_prompt = _chunk_prompt(level, chunk, total_chunks)
    return (
        f"{source_prompt}\n\nRepair this chunk's output once. Return a complete JSON object "
        "with the same schema. Preserve source facts; keep each section brief enough to fit "
        "the output limit. Do not add Markdown.\n"
        f"Validation issue: {error[:240]}\nMalformed prior response:\n{raw[:8000]}"
    )


def _chunk_output_limit(chunk: SummaryChunk) -> int:
    """Set a bounded completion estimate proportional to source chunk size."""
    return min(SUMMARY_CHUNK_OUTPUT_TOKENS, max(1600, int(chunk.estimated_tokens * 1.1)))


def _call_chunk_provider(prompt: str, callback=None, max_tokens: int = SUMMARY_CHUNK_OUTPUT_TOKENS):
    if callback is None:
        return generate_response(prompt, max_tokens=max_tokens, agent_name="summary_chunk")
    events: list[dict[str, Any]] = []
    response, error, provider = generate_response_with_callback(
        prompt, max_tokens, events.append, agent_name="summary_chunk"
    )
    return response, error, provider, events


def _forward_chunk_events(callback, events, chunk: SummaryChunk, total_chunks: int) -> bool:
    if callback({"type": "agent_progress", "agent": "Summary notes", "chunk_index": chunk.number,
                "chunk_count": total_chunks, "pages": list(chunk.pages)}) is False:
        return False
    for event in events:
        enriched = {**event, "agent": "Summary notes", "chunk_index": chunk.number,
                    "chunk_count": total_chunks, "pages": list(chunk.pages)}
        if callback(enriched) is False:
            return False
    return True


def _log_chunk_generation_failure(
    chunk: SummaryChunk, total_chunks: int, document_id: str | None,
    provider: str | None, metrics: dict[str, Any], prompt: str,
    duration_ms: float, retries: int, category: str,
) -> None:
    """Record one failed summary chunk attempt without response contents."""
    actual_input_tokens = metrics.get("input_tokens")
    log_stage(
        "summary_chunk_generation", duration_ms, success=False, provider=provider,
        agent_name="summary", document_id=document_id, chunk_index=chunk.number,
        chunk_count=total_chunks, input_tokens=actual_input_tokens,
        estimated_input_tokens=None if actual_input_tokens else estimate_tokens(prompt),
        output_tokens=metrics.get("output_tokens"), retry_count=retries,
        finish_reason=metrics.get("finish_reason"), failure_category=category,
    )


def _parse_summary_chunk(
    response: str, chunk: SummaryChunk, total_chunks: int, document_id: str | None,
) -> tuple[dict[str, Any] | None, str | None, float]:
    """Parse and validate one chunk response, recording its parse timing."""
    from backend.ai.agents.summary_agent.nodes.validate import _validate_summary_payload
    from backend.utils import parse_json_response

    started = time.perf_counter()
    try:
        summary = _validate_summary_payload(parse_json_response(response))
    except (ValueError, TypeError) as exc:
        log_stage(
            "summary_response_parsing", (time.perf_counter() - started) * 1000,
            success=False, agent_name="summary", document_id=document_id,
            chunk_index=chunk.number, chunk_count=total_chunks,
            failure_category="invalid_json",
        )
        return None, f"Invalid chunk JSON/schema: {exc}", time.perf_counter() - started
    duration = time.perf_counter() - started
    log_stage(
        "summary_response_parsing", duration * 1000, agent_name="summary",
        document_id=document_id, chunk_index=chunk.number, chunk_count=total_chunks,
    )
    return summary, None, duration


def _generate_one_chunk(
    chunk: SummaryChunk,
    total_chunks: int,
    level: str,
    callback=None,
    document_id: str | None = None,
) -> tuple[dict[str, Any] | None, str | None, str | None, int, dict[str, Any]]:
    """Generate, strictly validate, and if needed retry only this chunk once."""
    first_prompt = _chunk_prompt(level, chunk, total_chunks)
    prompt = first_prompt
    output_limit = _chunk_output_limit(chunk)
    prior_raw = ""
    last_error: str | None = None
    provider: str | None = None
    retries = 0
    metrics: dict[str, Any] = {}
    input_tokens_total = 0
    estimated_input_tokens_total = 0
    output_tokens_total = 0

    for attempt in range(SUMMARY_CHUNK_MAX_ATTEMPTS):
        if callback and stream_was_cancelled(callback):
            return None, "Generation was stopped.", provider, retries, metrics
        started = time.perf_counter()
        if callback:
            response, error, provider, events = _call_chunk_provider(prompt, callback, output_limit)
        else:
            response, error, provider = _call_chunk_provider(prompt, max_tokens=output_limit)
            events = []
        duration_ms = (time.perf_counter() - started) * 1000
        metrics = get_last_provider_metrics()
        actual_input_tokens = metrics.get("input_tokens")
        input_tokens_total += actual_input_tokens or 0
        estimated_input_tokens_total += 0 if actual_input_tokens else estimate_tokens(prompt)
        output_tokens_total += metrics.get("output_tokens") or 0
        if error or not response:
            last_error = error or "Provider returned an empty chunk response."
            if attempt + 1 >= SUMMARY_CHUNK_MAX_ATTEMPTS or not _retryable_chunk_error(last_error):
                _log_chunk_generation_failure(
                    chunk, total_chunks, document_id, provider, metrics,
                    prompt, duration_ms, retries, "provider_error",
                )
                return None, last_error, provider, retries, metrics
            retries += 1
            output_limit = max(700, output_limit // 2)
            prompt = first_prompt
            continue

        prior_raw = response
        summary, parse_error, _parse_duration = _parse_summary_chunk(
            response, chunk, total_chunks, document_id,
        )
        if parse_error:
            last_error = parse_error
            if attempt + 1 >= SUMMARY_CHUNK_MAX_ATTEMPTS:
                _log_chunk_generation_failure(
                    chunk, total_chunks, document_id, provider, metrics,
                    prompt, duration_ms, retries, "invalid_json",
                )
                return None, last_error, provider, retries, metrics
            retries += 1
            output_limit = max(700, output_limit // 2)
            prompt = _repair_chunk_prompt(level, chunk, total_chunks, prior_raw, last_error)
            continue

        if callback and not _forward_chunk_events(callback, events, chunk, total_chunks):
            return None, "Generation was stopped.", provider, retries, metrics
        log_stage(
            "summary_chunk_generation", duration_ms, success=True, provider=provider,
            agent_name="summary", document_id=document_id, chunk_index=chunk.number, chunk_count=total_chunks,
            input_tokens=metrics.get("input_tokens"),
            estimated_input_tokens=None if metrics.get("input_tokens") else estimate_tokens(prompt),
            output_tokens=metrics.get("output_tokens"), retry_count=retries,
            finish_reason=metrics.get("finish_reason"),
            fallback_count=metrics.get("fallback_count"),
            fallback_provider=provider if metrics.get("fallback_count") else None,
        )
        return summary, None, provider, retries, {
            **metrics,
            "input_tokens": input_tokens_total or None,
            "estimated_input_tokens": estimated_input_tokens_total or None,
            "output_tokens": output_tokens_total or None,
        }

    return None, last_error or "Summary chunk generation failed.", provider, retries, metrics


def _generate_summary_chunks(
    chunks: list[SummaryChunk], level: str, callback, document_id: str | None,
) -> dict[str, Any]:
    """Generate each summary chunk, aggregate metrics, and merge validated results."""
    total_started = time.perf_counter()
    summaries: list[dict[str, Any]] = []
    providers: list[str] = []
    total_retries = total_input_tokens = 0
    total_estimated_input_tokens = total_output_tokens = 0
    for chunk in chunks:
        summary, error, provider, retries, metrics = _generate_one_chunk(
            chunk, len(chunks), level, callback, document_id
        )
        total_retries += retries
        total_input_tokens += metrics.get("input_tokens") or 0
        total_estimated_input_tokens += metrics.get("estimated_input_tokens") or (
            estimate_tokens(chunk.text) if not metrics.get("input_tokens") else 0
        )
        total_output_tokens += metrics.get("output_tokens") or 0
        if error or summary is None:
            pages = f" (pages {chunk.pages[0]}-{chunk.pages[-1]})" if chunk.pages else ""
            message = f"Summary Notes Agent failed on chunk {chunk.number}/{len(chunks)}{pages}: {error}"
            logger.error("%s", message)
            log_stage(
                "summary_generation_total", (time.perf_counter() - total_started) * 1000,
                success=False, agent_name="summary", chunk_index=chunk.number,
                document_id=document_id, chunk_count=len(chunks), input_tokens=total_input_tokens,
                estimated_input_tokens=total_estimated_input_tokens, output_tokens=total_output_tokens,
                retry_count=total_retries, failure_category="chunk_failure",
            )
            return {"raw_response": None, "summary_data": None, "summary_provider": provider, "summary_error": message}
        summaries.append(summary)
        if provider and provider not in providers:
            providers.append(provider)

    merge_started = time.perf_counter()
    merged = merge_summary_chunks(summaries)
    log_stage(
        "summary_merging", (time.perf_counter() - merge_started) * 1000,
        agent_name="summary", document_id=document_id, chunk_count=len(chunks),
    )
    provider_label = " + ".join(providers) if providers else None
    log_stage(
        "summary_generation_total", (time.perf_counter() - total_started) * 1000,
        success=True, provider=provider_label, agent_name="summary", document_id=document_id,
        chunk_count=len(chunks), input_tokens=total_input_tokens,
        estimated_input_tokens=total_estimated_input_tokens, output_tokens=total_output_tokens,
        retry_count=total_retries,
    )
    return {
        "raw_response": json.dumps(merged, ensure_ascii=False),
        "summary_provider": provider_label, "summary_data": None, "summary_error": None,
    }


def generate_summary_node(state: SummaryState) -> dict[str, Any]:
    """Summarize the full lecture in bounded chunks, then merge validated results."""
    lecture_text = state.get("lecture_text", "")
    if not lecture_text or not lecture_text.strip():
        return {
            "raw_response": None,
            "summary_data": None,
            "summary_provider": None,
            "summary_error": "Summary Agent received empty lecture content.",
        }

    level = normalize_difficulty(state.get("difficulty"))
    stream_callback = state.get("stream_callback")
    if stream_callback and stream_was_cancelled(stream_callback):
        return {"raw_response": None, "summary_data": None, "summary_error": "Generation was stopped."}
    summary_chunk_metrics: dict[str, int] = {"character_count": len(lecture_text)}
    try:
        with measure_stage("summary_chunk_preparation", metrics=summary_chunk_metrics):
            chunks = split_summary_text(lecture_text)
            summary_chunk_metrics["summary_chunk_count"] = len(chunks)
    except ValueError as exc:
        return {
            "raw_response": None,
            "summary_data": None,
            "summary_provider": None,
            "summary_error": f"Summary Notes Agent could not chunk the lecture: {exc}",
        }

    logger.info("Summary Notes Agent started (difficulty=%s, chunks=%d).", level, len(chunks))
    if stream_callback:
        stream_callback({"type": "agent_start", "agent": "Summary notes", "chunk_count": len(chunks)})

    return _generate_summary_chunks(chunks, level, stream_callback, state.get("document_id"))
