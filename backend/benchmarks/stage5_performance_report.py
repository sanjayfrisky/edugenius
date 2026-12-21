"""Summarize captured structured performance logs without reading request content."""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPORT_PATH = Path("outputs/stage5_performance_report.json")
STAGE4_SIMULATED = {
    "5_pages": {"rag_chunks": 15, "summary_chunks": 3, "local_ms": 41.5, "simulated_total_ms": 4630.0},
    "15_pages": {"rag_chunks": 45, "summary_chunks": 8, "local_ms": 31.8, "simulated_total_ms": 12120.0},
    "30_pages": {"rag_chunks": 90, "summary_chunks": 15, "local_ms": 33.0, "simulated_total_ms": 22520.0},
}


def _percentile_95(values: list[float]) -> float | None:
    if len(values) < 20:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(0.95 * (len(ordered) - 1))))
    return round(ordered[index], 3)


def _latency_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    durations = [float(item["duration_ms"]) for item in records if isinstance(item.get("duration_ms"), (int, float))]
    return {
        "count": len(durations),
        "average_ms": round(statistics.fmean(durations), 3) if durations else None,
        "median_ms": round(statistics.median(durations), 3) if durations else None,
        "p95_ms": _percentile_95(durations),
        "p95_note": "Requires at least 20 observations." if len(durations) < 20 else None,
    }


def _read_records(input_path: Path | None) -> tuple[list[dict[str, Any]], int]:
    if input_path is None or not input_path.exists():
        return [], 0
    records = []
    invalid_lines = 0
    with input_path.open("r", encoding="utf-8") as source:
        for line in source:
            try:
                value = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
                invalid_lines += 1
                continue
            if isinstance(value, dict) and "execution_stage" in value and "duration_ms" in value:
                records.append(value)
    return records, invalid_lines


def _page_run_summaries(records: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        if record.get("request_id"):
            grouped[str(record["request_id"])].append(record)
    report = {}
    for request_id, items in grouped.items():
        extraction = next((item for item in items if item.get("execution_stage") == "pdf_extraction"), None)
        if not extraction:
            continue
        page_count = extraction.get("page_count")
        if page_count not in {5, 15, 30}:
            continue
        total = next((item for item in items if item.get("execution_stage") == "total_api_request"), None)
        report[f"{page_count}_pages:{request_id}"] = {
            "request_id": request_id,
            "page_count": page_count,
            "pdf_bytes": extraction.get("pdf_bytes"),
            "character_count": extraction.get("character_count"),
            "request_duration_ms": total.get("duration_ms") if total else None,
            "status": total.get("status") if total else extraction.get("status"),
        }
    return report


def _parallel_agent_summaries(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize measured wall time and overlap for agent spans in each request."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        stage = str(record.get("execution_stage", ""))
        if record.get("request_id") and stage.endswith("_agent_execution"):
            grouped[str(record["request_id"])].append(record)

    report = {}
    for request_id, agents in grouped.items():
        intervals = []
        for agent in agents:
            try:
                start = datetime.fromisoformat(agent["started_at"])
                end = datetime.fromisoformat(agent["ended_at"])
            except (KeyError, TypeError, ValueError):
                continue
            if end >= start:
                intervals.append((start.timestamp(), end.timestamp(), agent["execution_stage"]))
        if not intervals:
            continue
        boundaries = sorted({point for start, end, _ in intervals for point in (start, end)})
        overlap_seconds = 0.0
        for left, right in zip(boundaries, boundaries[1:]):
            active = sum(start < right and end > left for start, end, _ in intervals)
            if active > 1:
                overlap_seconds += right - left
        starts = [start for start, _, _ in intervals]
        ends = [end for _, end, _ in intervals]
        wall_seconds = max(ends) - min(starts)
        report[request_id] = {
            "agent_count": len(intervals),
            "agents": sorted(stage for _, _, stage in intervals),
            "parallel_overlap_ms": round(overlap_seconds * 1000, 3),
            "request_agent_wall_ms": round(wall_seconds * 1000, 3),
            "overlap_observed": overlap_seconds > 0,
        }
    return report


def build_report(records: list[dict[str, Any]], invalid_lines: int = 0) -> dict[str, Any]:
    by_stage: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_provider: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_agent: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in records:
        by_stage[str(item.get("execution_stage", "unknown"))].append(item)
        if item.get("provider"):
            by_provider[str(item["provider"])].append(item)
        if item.get("agent"):
            by_agent[str(item["agent"])].append(item)

    stages = {name: _latency_summary(items) for name, items in sorted(by_stage.items())}
    expected_stages = {
        "total_api_request", "pdf_validation", "pdf_extraction", "text_cleaning", "pdf_page_count",
        "pdf_reader_open", "ingestion_scheduling", "rag_ingestion_job", "rag_chunk_creation", "summary_chunk_creation",
        "embedding_api_request", "embedding_generation", "supabase_vector_insertion",
        "retrieval_query_embedding", "supabase_retrieval", "summary_agent_execution",
        "mcq_agent_execution", "short_qa_agent_execution", "provider_attempt", "provider_first_token_latency",
        "pdf_export", "csv_export", "txt_export",
    }
    retries = [item for item in records if isinstance(item.get("retry_count"), int) and item["retry_count"] > 0]
    fallbacks = [item for item in records if isinstance(item.get("fallback_count"), int) and item["fallback_count"] > 0]
    rate_limits = [
        item for item in records
        if item.get("rate_limit_category") or item.get("rate_limit_event") is True
    ]
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "measurement_status": "measured records supplied" if records else "no captured performance records supplied",
        "record_count": len(records),
        "invalid_json_lines_skipped": invalid_lines,
        "stages": stages,
        "missing_stage_measurements": sorted(expected_stages - set(stages)),
        "provider_latency": {name: _latency_summary(items) for name, items in sorted(by_provider.items())},
        "agent_latency": {name: _latency_summary(items) for name, items in sorted(by_agent.items())},
        "failed_records": sum(item.get("status") == "failure" for item in records),
        "retry_records": len(retries),
        "fallback_records": len(fallbacks),
        "rate_limit_records": len(rate_limits),
        "actual_token_records": sum(
            isinstance(item.get("input_tokens"), int) or isinstance(item.get("output_tokens"), int)
            for item in records
        ),
        "estimated_token_records": sum(isinstance(item.get("estimated_input_tokens"), int) for item in records),
        "actual_pdf_runs_5_15_30_pages": _page_run_summaries(records),
        "parallel_agent_execution": _parallel_agent_summaries(records),
        "stage4_simulated_comparison": {
            "status": "simulated; not actual performance",
            "scenarios": STAGE4_SIMULATED,
        },
        "privacy": "Report includes only allowlisted structured performance fields; no prompts, API keys, or document content.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="JSONL file containing captured structured performance records.")
    parser.add_argument("--output", type=Path, default=REPORT_PATH)
    args = parser.parse_args()
    records, invalid_lines = _read_records(args.input)
    report = build_report(records, invalid_lines)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
