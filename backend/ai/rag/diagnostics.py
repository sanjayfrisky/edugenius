"""Safe stage tracking for asynchronous document ingestion jobs."""

from contextlib import contextmanager
from datetime import datetime, timezone
from time import perf_counter
from typing import Any, Iterator

from backend.db.crud import update_ingestion_job
from backend.utils.logger import logger
from backend.utils.performance import current_request_id

USER_ERROR = "Document ingestion failed."

STAGE_CATEGORIES = {
    "storage_retrieval": "storage_error",
    "pdf_validation": "pdf_validation_error",
    "pdf_extraction": "pdf_parse_error",
    "text_cleaning": "pdf_text_error",
    "chunk_creation": "chunking_error",
    "embedding_generation": "embedding_error",
    "vector_lookup": "vector_lookup_error",
    "vector_insertion": "vector_storage_error",
    "job_completion": "job_update_error",
    "worker": "worker_error",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _log_stage(job_id: str, document_id: str, stage: str, status: str, duration_ms: float, error_type: str | None = None) -> None:
    logger.info(
        "ingestion_stage job_id=%s document_id=%s stage=%s duration_ms=%.2f status=%s error_type=%s",
        job_id,
        document_id,
        stage,
        duration_ms,
        status,
        error_type or "none",
    )


def start_ingestion_stage(authenticated_user: Any, job_id: str, stage: str, update_fn=None) -> None:
    """Persist the current stage before work begins."""
    updates = {"current_stage": stage}
    if stage == "storage_retrieval":
        updates["started_at"] = _now()
        updates["status"] = "processing"
    (update_fn or update_ingestion_job)(authenticated_user, job_id=job_id, updates=updates)


def complete_ingestion_stage(
    authenticated_user: Any,
    job_id: str,
    document_id: str,
    stage: str,
    started: float,
    update_fn=None,
) -> None:
    """Persist stage completion and emit a structured duration record."""
    (update_fn or update_ingestion_job)(
        authenticated_user, job_id=job_id, updates={"current_stage": f"{stage}_completed"}
    )
    _log_stage(job_id, document_id, stage, "success", (perf_counter() - started) * 1000)


def _log_stage_update_failure(stage: str, update_phase: str, error: Exception) -> None:
    """Log stage persistence failures without job data or exception messages."""
    status_code = getattr(error, "status_code", None)
    if not isinstance(status_code, int) or not 100 <= status_code <= 599:
        status_code = "unavailable"
    logger.error(
        "ingestion_stage_update_failed request_id=%s stage=%s update_phase=%s http_status=%s exception_type=%s",
        current_request_id(),
        stage,
        update_phase,
        status_code,
        type(error).__name__,
    )


def fail_ingestion_stage(
    authenticated_user: Any,
    job_id: str,
    document_id: str,
    stage: str,
    started: float,
    error: Exception,
    *,
    finalize_job: bool = True,
    update_fn=None,
) -> None:
    """Persist bounded diagnostics without recording exception text or payloads."""
    root_error = error.__cause__ or error
    error_type = type(root_error).__name__[:80]
    category = STAGE_CATEGORIES.get(stage, "ingestion_error")
    updates = {
        "current_stage": stage,
        "failed_stage": stage,
        "error_category": category,
        "diagnostic_message": f"{stage} failed ({error_type}).",
    }
    if finalize_job:
        updates.update(
            {
                "status": "failed",
                "error_message": USER_ERROR,
                "completed_at": _now(),
            }
        )
        if stage == "worker":
            updates["started_at"] = _now()
    if finalize_job:
        (update_fn or update_ingestion_job)(authenticated_user, job_id=job_id, updates=updates)
    _log_stage(job_id, document_id, stage, "failure", (perf_counter() - started) * 1000, error_type)


def record_ingestion_failure(
    authenticated_user: Any,
    job_id: str,
    document_id: str,
    stage: str,
    error: Exception,
    update_fn=None,
) -> None:
    """Persist final failure metadata after bounded retries are exhausted."""
    fail_ingestion_stage(
        authenticated_user,
        job_id,
        document_id,
        stage,
        perf_counter(),
        error,
        finalize_job=True,
        update_fn=update_fn,
    )


@contextmanager
def ingestion_stage(
    authenticated_user: Any,
    job_id: str,
    document_id: str,
    stage: str,
    *,
    finalize_job_on_failure: bool = True,
    update_fn=None,
) -> Iterator[None]:
    """Track one stage and preserve the original exception for caller handling."""
    update_fn = update_fn or update_ingestion_job
    started = perf_counter()
    try:
        start_ingestion_stage(authenticated_user, job_id, stage, update_fn)
    except Exception as exc:
        _log_stage_update_failure(stage, "stage_start", exc)
        raise
    try:
        yield
    except Exception as exc:
        try:
            fail_ingestion_stage(
                authenticated_user,
                job_id,
                document_id,
                stage,
                started,
                exc,
                finalize_job=finalize_job_on_failure,
                update_fn=update_fn,
            )
        except Exception as update_exc:
            _log_stage_update_failure(stage, "failure_recording", update_exc)
            raise
        raise
    else:
        try:
            complete_ingestion_stage(authenticated_user, job_id, document_id, stage, started, update_fn)
        except Exception as exc:
            _log_stage_update_failure(stage, "stage_completion", exc)
            raise


def record_unattributed_worker_failure(
    authenticated_user: Any,
    job_id: str,
    document_id: str,
    error: Exception,
) -> None:
    """Set a safe worker-level fallback only when no stage failure was recorded."""
    from backend.db.crud import fetch_ingestion_job

    current = fetch_ingestion_job(authenticated_user, job_id)
    if current and current.get("failed_stage"):
        update_ingestion_job(
            authenticated_user,
            job_id=job_id,
            updates={"status": "failed", "error_message": USER_ERROR, "completed_at": _now()},
        )
        return
    fail_ingestion_stage(
        authenticated_user,
        job_id,
        document_id,
        "worker",
        perf_counter(),
        error,
        finalize_job=True,
    )
