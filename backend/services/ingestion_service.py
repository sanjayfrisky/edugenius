"""Coordinates PDF extraction, chunking, and batch processing."""

from typing import Any

from backend.ai.rag.batch_processor import DEFAULT_BATCH_SIZE, process_chunk_batches
from backend.ai.rag.chunking import chunk_document
from backend.ai.rag.ingestion import ingest_document
from backend.db.crud import fetch_ingestion_job
from backend.ai.rag.vector_store import delete_document_chunks
from backend.ai.rag.diagnostics import ingestion_stage
from backend.utils.performance import measure_stage


def process_document_ingestion(
    authenticated_user: Any,
    document_id: str,
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Run one owned document through extraction, chunking, and embedding batches."""
    if job_id is not None:
        existing_job = fetch_ingestion_job(authenticated_user, job_id)
        if not existing_job or str(existing_job.get("document_id")) != document_id:
            raise ValueError("Ingestion job not found for this document and user.")
    ingested = ingest_document(
        authenticated_user,
        document_id,
        existing_job_id=job_id,
    )
    chunk_metrics = {
        "page_count": ingested.document.total_pages,
        "character_count": ingested.document.total_characters,
    }
    with ingestion_stage(authenticated_user, ingested.job_id, document_id, "chunk_creation"):
        with measure_stage("rag_chunk_creation", metrics=chunk_metrics):
            chunks = chunk_document(ingested.document)
            chunk_metrics["chunk_count"] = len(chunks)
    if job_id is None:
        # This is a new indexing attempt, so remove stale chunk indexes before
        # writing the new set. Existing-job resumes retain committed chunks.
        delete_document_chunks(authenticated_user, document_id)
    counts = process_chunk_batches(
        authenticated_user,
        ingested.job_id,
        chunks,
        batch_size=batch_size,
    )
    return {"job_id": ingested.job_id, "status": "completed" if counts["failed_chunks"] == 0 else "failed", **counts}
