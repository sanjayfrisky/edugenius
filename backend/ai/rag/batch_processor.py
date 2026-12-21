"""Batch embedding, idempotent chunk persistence, and job progress tracking."""

from datetime import datetime, timezone
from typing import Any, Callable

from backend.ai.rag.embeddings import EMBEDDING_MODEL, embed_text, embed_texts
from backend.ai.rag.schemas import DocumentChunk
from backend.db.crud import fetch_document_chunk_hashes, update_ingestion_job
from backend.ai.rag.vector_store import store_chunk_batch
from backend.ai.rag.diagnostics import USER_ERROR, ingestion_stage, record_ingestion_failure
from backend.utils.performance import measure_stage

DEFAULT_BATCH_SIZE = 20
DEFAULT_BATCH_RETRIES = 3


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _embed_batch(
    batch: list[DocumentChunk], document_id: str, authenticated_user: Any,
    job_id: str, batch_metrics: dict[str, int], embed_fn: Callable[..., list[float]],
    embed_batch_fn: Callable[..., list[list[float]]] | None, update_fn: Callable[..., Any],
) -> list[list[float]]:
    """Generate and validate vectors for one pending chunk batch."""
    with ingestion_stage(
        authenticated_user, job_id, document_id, "embedding_generation",
        finalize_job_on_failure=False, update_fn=update_fn,
    ):
        with measure_stage(
            "embedding_generation", provider="Gemini", model=EMBEDDING_MODEL, metrics=batch_metrics,
        ):
            contents = [chunk.content for chunk in batch]
            if embed_batch_fn is not None:
                vectors = embed_batch_fn(
                    contents, task_type="RETRIEVAL_DOCUMENT", document_id=document_id,
                )
            elif embed_fn is embed_text:
                vectors = embed_texts(
                    contents, task_type="RETRIEVAL_DOCUMENT", document_id=document_id,
                )
            else:
                vectors = [embed_fn(text, task_type="RETRIEVAL_DOCUMENT") for text in contents]
    if len(vectors) != len(batch) or any(len(vector) != 768 for vector in vectors):
        raise ValueError("Embedding response count or vector dimensions are invalid.")
    return vectors


def _store_batch(
    batch: list[DocumentChunk], vectors: list[list[float]], document_id: str,
    authenticated_user: Any, job_id: str, batch_metrics: dict[str, int], attempt: int,
    insert_fn: Callable[..., list[dict[str, Any]]], update_fn: Callable[..., Any],
) -> None:
    records = [
        {**chunk.model_dump(), "embedding": vector, "embedding_model": EMBEDDING_MODEL}
        for chunk, vector in zip(batch, vectors)
    ]
    metrics = {**batch_metrics, "requested_vector_count": len(records)}
    with ingestion_stage(
        authenticated_user, job_id, document_id, "vector_insertion",
        finalize_job_on_failure=False, update_fn=update_fn,
    ):
        with measure_stage("supabase_vector_insertion", metrics=metrics, retry_count=attempt):
            inserted = insert_fn(authenticated_user, records)
            if isinstance(inserted, (list, tuple)):
                metrics["vector_count"] = len(inserted)


def _process_batch_attempts(
    batch: list[DocumentChunk], document_id: str, authenticated_user: Any, job_id: str,
    batch_metrics: dict[str, int], max_retries: int,
    embed_fn: Callable[..., list[float]], embed_batch_fn: Callable[..., list[list[float]]] | None,
    insert_fn: Callable[..., list[dict[str, Any]]], update_fn: Callable[..., Any],
) -> tuple[Exception | None, str]:
    """Retry embedding and persistence as one idempotent batch operation."""
    vectors: list[list[float]] | None = None
    failure_stage = "embedding_generation"
    last_error: Exception | None = None
    for attempt in range(max_retries):
        try:
            if vectors is None:
                vectors = _embed_batch(
                    batch, document_id, authenticated_user, job_id, batch_metrics,
                    embed_fn, embed_batch_fn, update_fn,
                )
            failure_stage = "vector_insertion"
            _store_batch(
                batch, vectors, document_id, authenticated_user, job_id,
                batch_metrics, attempt, insert_fn, update_fn,
            )
            return None, failure_stage
        except Exception as exc:
            last_error = exc
    return last_error, failure_stage


def process_chunk_batches(
    authenticated_user: Any,
    job_id: str,
    chunks: list[DocumentChunk],
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
    max_retries: int = DEFAULT_BATCH_RETRIES,
    embed_fn: Callable[..., list[float]] = embed_text,
    embed_batch_fn: Callable[..., list[list[float]]] | None = None,
    existing_hashes_fn: Callable[..., set[str]] = fetch_document_chunk_hashes,
    insert_fn: Callable[..., list[dict[str, Any]]] = store_chunk_batch,
    update_fn: Callable[..., Any] = update_ingestion_job,
) -> dict[str, int]:
    """Process chunks in bounded batches and checkpoint successful progress.

    Existing hashes are treated as completed, making a repeated worker run safe.
    Failed batches are retried as a unit; the database upsert key makes a retry
    safe if the database committed before a connection error was observed.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be at least one")
    if max_retries < 1:
        raise ValueError("max_retries must be at least one")

    document_id = chunks[0].document_id if chunks else ""
    if document_id:
        with ingestion_stage(authenticated_user, job_id, document_id, "vector_lookup", update_fn=update_fn):
            existing = existing_hashes_fn(authenticated_user, document_id)
    else:
        existing = set()
    already_done = sum(chunk.content_hash in existing for chunk in chunks)
    processed = already_done
    failed = 0
    update_fn(
        authenticated_user,
        job_id=job_id,
        updates={
            "status": "processing",
            "total_chunks": len(chunks),
            "processed_chunks": processed,
            "failed_chunks": 0,
            "error_message": None,
            "failed_stage": None,
            "error_category": None,
            "diagnostic_message": None,
            "completed_at": None,
        },
    )

    pending = [chunk for chunk in chunks if chunk.content_hash not in existing]
    batch_count = (len(pending) + batch_size - 1) // batch_size
    for batch_index, offset in enumerate(range(0, len(pending), batch_size), start=1):
        batch = pending[offset : offset + batch_size]
        batch_metrics = {"batch_index": batch_index, "batch_count": batch_count, "batch_size": len(batch)}
        last_error, failure_stage = _process_batch_attempts(
            batch, document_id, authenticated_user, job_id, batch_metrics, max_retries,
            embed_fn, embed_batch_fn, insert_fn, update_fn,
        )
        if last_error is None:
            processed += len(batch)
            update_fn(
                authenticated_user,
                job_id=job_id,
                updates={"processed_chunks": processed, "failed_chunks": failed},
            )
        else:
            failed += len(batch)
            record_ingestion_failure(
                authenticated_user,
                job_id,
                document_id,
                failure_stage,
                last_error,
                update_fn=update_fn,
            )
            update_fn(
                authenticated_user,
                job_id=job_id,
                updates={
                    "processed_chunks": processed,
                    "failed_chunks": failed,
                    "error_message": USER_ERROR,
                },
            )

    complete = failed == 0
    with ingestion_stage(authenticated_user, job_id, document_id, "job_completion", update_fn=update_fn):
        update_fn(
            authenticated_user,
            job_id=job_id,
            updates={
                "status": "completed" if complete else "failed",
                "processed_chunks": processed,
                "failed_chunks": failed,
                "error_message": None if complete else USER_ERROR,
                "completed_at": _now(),
            },
        )
    return {"total_chunks": len(chunks), "processed_chunks": processed, "failed_chunks": failed}
