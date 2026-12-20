"""Authenticated ingestion job progress endpoint."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from starlette.concurrency import run_in_threadpool

from backend.core.security import AuthenticatedUser, get_current_user
from backend.db.crud import (
    claim_failed_ingestion_job,
    fetch_ingestion_job,
    fetch_latest_ingestion_job_for_document,
    fetch_study_document,
    update_ingestion_job,
)
from backend.models.ingestion import IngestionJobStatus
from backend.utils.logger import logger
from backend.workers.ingestion_dispatcher import IngestionQueueFull, ingestion_dispatcher

router = APIRouter(prefix="/ingestion", tags=["Ingestion"])


@router.get("/jobs/{job_id}", response_model=IngestionJobStatus)
def get_ingestion_job_status(
    job_id: str,
    authenticated_user: AuthenticatedUser = Depends(get_current_user),
) -> IngestionJobStatus:
    """Return progress only when the job belongs to the signed-in user."""
    job = fetch_ingestion_job(authenticated_user, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Ingestion job not found.")
    return IngestionJobStatus.model_validate(job)


@router.get("/documents/{document_id}/latest-job", response_model=IngestionJobStatus)
def get_latest_document_ingestion_job(
    document_id: str,
    authenticated_user: AuthenticatedUser = Depends(get_current_user),
) -> IngestionJobStatus:
    """Return the latest job only for a document owned by the signed-in user."""
    document = fetch_study_document(authenticated_user, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Ingestion job not found.")
    job = fetch_latest_ingestion_job_for_document(authenticated_user, document_id)
    if not job:
        raise HTTPException(status_code=404, detail="Ingestion job not found.")
    return IngestionJobStatus.model_validate(job)


@router.post("/retry/{job_id}", response_model=IngestionJobStatus, status_code=202)
async def retry_failed_ingestion_job(
    job_id: str,
    authenticated_user: AuthenticatedUser = Depends(get_current_user),
) -> IngestionJobStatus:
    """Queue one retry for a failed job using its existing owned document and file."""
    job = await run_in_threadpool(fetch_ingestion_job, authenticated_user, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Ingestion job not found.")
    if job.get("status") != "failed":
        raise HTTPException(status_code=409, detail="Only failed ingestion jobs can be retried.")

    document_id = str(job.get("document_id") or "")
    document = await run_in_threadpool(fetch_study_document, authenticated_user, document_id)
    if not document or not document.get("file_path"):
        raise HTTPException(status_code=404, detail="Ingestion document not found.")

    started_at = datetime.now(timezone.utc).isoformat()
    claimed = await run_in_threadpool(
        claim_failed_ingestion_job,
        authenticated_user,
        job_id,
        started_at=started_at,
    )
    if not claimed:
        raise HTTPException(status_code=409, detail="This ingestion job is already being retried.")

    try:
        submitted = await run_in_threadpool(
            ingestion_dispatcher.submit,
            authenticated_user,
            document_id,
            job_id,
        )
        if submitted is None:
            raise HTTPException(status_code=409, detail="This ingestion job is already being retried.")
    except Exception as exc:
        restore_fields = (
            "started_at", "completed_at", "current_stage", "failed_stage", "error_category",
            "diagnostic_message", "error_message", "processed_chunks", "failed_chunks",
        )
        restore = {field: job.get(field) for field in restore_fields}
        restore["status"] = "failed"
        try:
            await run_in_threadpool(update_ingestion_job, authenticated_user, job_id, restore)
        except Exception as restore_exc:
            logger.error("Could not restore failed ingestion job after retry dispatch error (%s).", type(restore_exc).__name__)
        if isinstance(exc, HTTPException):
            raise
        logger.warning("Retry dispatch failed for job_id=%s error_type=%s", job_id, type(exc).__name__)
        status_code = 503 if isinstance(exc, IngestionQueueFull) else 502
        raise HTTPException(status_code=status_code, detail="Could not queue ingestion retry.") from exc

    return IngestionJobStatus.model_validate(claimed)
