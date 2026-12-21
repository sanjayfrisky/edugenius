"""Reproducible synthetic baseline for local PDF work plus simulated services.

Run from the repository root with ``python -m backend.benchmarks.large_pdf_baseline``.
No network clients are constructed and no document text is written to output.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader
from reportlab.pdfgen import canvas

from backend.ai.agents.mcq_agent.nodes.validate import _validate_mcqs_payload
from backend.ai.agents.short_qa_agent.nodes.validate import _validate_short_qa_payload
from backend.ai.agents.summary_agent.chunking import estimate_tokens, split_summary_text
from backend.ai.agents.summary_agent.nodes.validate import _validate_summary_payload
from backend.ai.rag.chunking import chunk_document
from backend.ai.rag.schemas import ExtractedPage, IngestedDocument
from backend.ai.rag.text_cleaner import clean_page_text
from modules.export_manager import generate_pdf

APPROVED_MODEL = "google/gemma-4-31b-it:free"
EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 768
GENERATION_PROVIDER = "Gemini"
GENERATION_MODEL = "gemini-3.8-flash"
SIMULATED_MS = {
    "embedding_batch": 80.0,
    "vector_insert_batch": 45.0,
    "retrieval_embedding": 80.0,
    "retrieval_database": 35.0,
    "summary_generation_per_chunk": 1450.0,
    "mcq_generation": 1700.0,
    "short_answer_generation": 900.0,
}
OUTPUT_PATH = Path("outputs/stage4_large_pdf_baseline.json")


def _synthetic_pdf(page_count: int) -> bytes:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    for page in range(1, page_count + 1):
        pdf.setFont("Helvetica", 10)
        pdf.drawString(45, 790, f"Synthetic EduGenius benchmark page {page}")
        for row in range(30):
            pdf.drawString(45, 770 - row * 15, f"Page {page} concept {row}: ecology systems transfer energy and matter.")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _measure(operation):
    started = time.perf_counter()
    value = operation()
    return value, round((time.perf_counter() - started) * 1000, 3)


def _summary_payload():
    return {
        "sections": [{"heading": "Synthetic ecology", "overview": "Energy and matter move through ecosystems.",
                      "subheadings": [{"title": "Transfer", "points": ["Energy moves between trophic levels."]}]}],
        "summary": ["Energy flows through ecosystems."],
        "glossary": [{"term": "Trophic level", "definition": "A feeding position in a food chain."}],
        "study_order": ["Review energy flow", "Compare trophic levels"],
    }


def _mcq_payload():
    return {"mcqs": [{"question": f"Synthetic question {i}?", "options": {"A": "One", "B": "Two", "C": "Three", "D": "Four"},
                       "answer": "A", "explanation": "Synthetic benchmark answer."} for i in range(1, 21)]}


def _short_payload():
    return {"short_questions": [{"question": f"Synthetic short question {i}?", "answer": "Synthetic model answer."}
                                for i in range(1, 6)]}


def benchmark_scenario(page_count: int) -> dict:
    pdf_bytes = _synthetic_pdf(page_count)
    reader, extraction_ms = _measure(lambda: PdfReader(BytesIO(pdf_bytes)))
    raw_pages = [page.extract_text() or "" for page in reader.pages]
    cleaned_pages, cleaning_ms = _measure(lambda: [clean_page_text(text) for text in raw_pages])
    document = IngestedDocument(
        document_id=f"synthetic-{page_count}", user_id="benchmark-user", title="Synthetic benchmark",
        file_name=f"synthetic-{page_count}.pdf", file_path="", total_pages=page_count,
        total_characters=sum(map(len, cleaned_pages)),
        pages=[ExtractedPage(page_number=i, text=text, char_count=len(text))
               for i, text in enumerate(cleaned_pages, 1) if text],
    )
    chunks, chunking_ms = _measure(lambda: chunk_document(document))
    embedding_batches = (len(chunks) + 19) // 20
    embedding_ms = embedding_batches * SIMULATED_MS["embedding_batch"]
    insertion_ms = embedding_batches * SIMULATED_MS["vector_insert_batch"]
    retrieval_ms = SIMULATED_MS["retrieval_embedding"] + SIMULATED_MS["retrieval_database"]

    lecture_text = "\n\n".join(f"--- Page {i} ---\n{text}" for i, text in enumerate(cleaned_pages, 1))
    summary_chunks = split_summary_text(lecture_text)
    summary_ms = len(summary_chunks) * SIMULATED_MS["summary_generation_per_chunk"]
    mcq_ms = SIMULATED_MS["mcq_generation"]
    short_ms = SIMULATED_MS["short_answer_generation"]

    summary_payload, summary_validation_ms = _measure(lambda: _validate_summary_payload(_summary_payload()))
    _, mcq_validation_ms = _measure(lambda: _validate_mcqs_payload(_mcq_payload()))
    _, short_validation_ms = _measure(lambda: _validate_short_qa_payload(_short_payload()))
    validation_ms = summary_validation_ms + mcq_validation_ms + short_validation_ms
    pack = {**summary_payload, **_mcq_payload(), **_short_payload()}
    pdf_export, export_ms = _measure(lambda: generate_pdf(pack))

    measured_local = extraction_ms + cleaning_ms + chunking_ms + validation_ms + export_ms
    simulated_external = embedding_ms + insertion_ms + retrieval_ms + summary_ms + mcq_ms + short_ms
    parallel_generation_wall_ms = max(summary_ms, mcq_ms, short_ms)
    total_wall_estimate_ms = extraction_ms + cleaning_ms + chunking_ms + embedding_ms + insertion_ms + retrieval_ms + parallel_generation_wall_ms + validation_ms + export_ms
    return {
        "pages": page_count,
        "pdf_bytes": len(pdf_bytes),
        "document_characters": document.total_characters,
        "rag_chunk_count": len(chunks),
        "summary_chunk_count": len(summary_chunks),
        "embedding_batches": embedding_batches,
        "embedding_model": EMBEDDING_MODEL,
        "embedding_dimensions": EMBEDDING_DIMENSIONS,
        "generation_stages": {
            "summary": {"provider": GENERATION_PROVIDER, "model": GENERATION_MODEL},
            "mcq": {"provider": GENERATION_PROVIDER, "model": GENERATION_MODEL},
            "short_answer": {"provider": GENERATION_PROVIDER, "model": GENERATION_MODEL},
            "glossary": {"provider": GENERATION_PROVIDER, "model": GENERATION_MODEL,
                         "note": "included in summary response"},
            "study_order": {"provider": GENERATION_PROVIDER, "model": GENERATION_MODEL,
                             "note": "included in summary response"},
        },
        "approved_openrouter_model": APPROVED_MODEL,
        "token_usage": {
            "actual_provider_tokens": None,
            "estimated_source_tokens": estimate_tokens(lecture_text),
            "note": "No provider was called; source token count is an estimate, not provider usage.",
        },
        "latency_ms": {
            "pdf_extraction_measured": extraction_ms,
            "text_cleaning_measured": cleaning_ms,
            "chunking_measured": chunking_ms,
            "embedding_generation_simulated": embedding_ms,
            "vector_database_insertion_simulated": insertion_ms,
            "retrieval_simulated": retrieval_ms,
            "summary_generation_simulated": summary_ms,
            "mcq_generation_simulated": mcq_ms,
            "short_answer_generation_simulated": short_ms,
            "glossary_generation": "included in summary generation; not a separate provider call",
            "study_order_generation": "included in summary generation; not a separate provider call",
            "json_validation_measured": validation_ms,
            "pdf_export_measured": export_ms,
            "local_measured_subtotal": round(measured_local, 3),
            "external_simulated_subtotal": round(simulated_external, 3),
            "total_processing_estimate_parallel_agents": round(total_wall_estimate_ms, 3),
            "total_processing_estimate_sequential_agents": round(extraction_ms + cleaning_ms + chunking_ms + embedding_ms + insertion_ms + retrieval_ms + summary_ms + mcq_ms + short_ms + validation_ms + export_ms, 3),
        },
        "export_bytes": len(pdf_export),
    }


def main() -> None:
    results = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "benchmark_type": "synthetic local measurements plus explicitly simulated external services",
        "simulation_profile_ms": SIMULATED_MS,
        "scenarios": [benchmark_scenario(count) for count in (5, 15, 30)],
        "privacy": "Synthetic pages only; output contains sizes, counts, timings, and model names, never page text or prompts.",
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
