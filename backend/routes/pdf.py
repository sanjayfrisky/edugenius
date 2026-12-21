"""Authenticated PDF upload, private storage, and ingestion dispatch endpoint."""

from pathlib import PurePosixPath
import re
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from starlette.concurrency import run_in_threadpool

from backend.ai.rag.ingestion import (
    DEFAULT_MAX_FILE_SIZE_BYTES,
    STORAGE_BUCKET,
    DocumentIngestionError,
    validate_pdf_file,
)
from backend.core.security import AuthenticatedUser, get_current_user
from backend.db.client import get_user_storage_client
from backend.db.crud import (
    create_ingestion_job,
    create_study_document,
    delete_study_document,
    update_ingestion_job,
)
from backend.models.pdf import UploadPdfResponse
from backend.utils.logger import logger
from backend.utils.performance import measure_stage
from backend.workers.ingestion_dispatcher import IngestionQueueFull, ingestion_dispatcher
from modules.pdf_extractor import extract_pdf_text

router = APIRouter()
MAX_UPLOAD_BYTES = DEFAULT_MAX_FILE_SIZE_BYTES


def _safe_filename(filename: str) -> str:
    """Reduce a client filename to a safe display and object-name component."""
    leaf = PurePosixPath(filename.replace("\\", "/")).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", leaf).strip("._")
    return cleaned[:180] if cleaned.lower().endswith(".pdf") else "uploaded.pdf"


_SENSITIVE_TOKEN_RE = re.compile(
    r"(Bearer\s+[^\s'\"]+)|(eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)|"
    r"((?:apikey|api_key|authorization|cookie|token|secret|password)\s*[=:]\s*[^\s,;'\"]+)",
    re.IGNORECASE,
)


def _sanitize_error_message(raw_message: str) -> str:
    """Strip sensitive tokens/credentials and normalize whitespace for safe logging."""
    redacted = _SENSITIVE_TOKEN_RE.sub("[REDACTED]", raw_message)
    normalized = " ".join(redacted.split())
    if len(normalized) > 300:
        return normalized[:297] + "..."
    return normalized or "No error message provided."


def _log_persistence_failure(stage: str, exc: Exception) -> None:
    """Log persistence failure diagnostics without exposing secrets or payloads."""
    status_code = getattr(exc, "status", None)
    if status_code is None:
        status_code = getattr(exc, "status_code", None)
    if status_code is None:
        response = getattr(exc, "response", None)
        status_code = getattr(response, "status_code", None)

    error_code = getattr(exc, "code", None)
    raw_message = getattr(exc, "message", None) or getattr(exc, "detail", None) or str(exc)
    safe_message = _sanitize_error_message(str(raw_message))

    logger.error(
        "PDF persistence failed at stage=%s (%s): status=%s code=%s message=%s",
        stage,
        type(exc).__name__,
        status_code if status_code is not None else "unknown",
        error_code if error_code is not None else "unknown",
        safe_message,
    )


def _upload_and_create_records(
    authenticated_user: AuthenticatedUser,
    filename: str,
    pdf_bytes: bytes,
) -> tuple[dict, dict, str]:
    """Persist a private object and its RLS-owned document/job rows."""
    safe_name = _safe_filename(filename)
    file_path = f"{authenticated_user.user_id}/{uuid4().hex}/{safe_name}"
    storage = get_user_storage_client(authenticated_user)
    uploaded = False
    document_id: str | None = None
    stage = "storage_upload"
    try:
        storage.from_(STORAGE_BUCKET).upload(
            file_path,
            pdf_bytes,
            file_options={"content-type": "application/pdf", "upsert": "false"},
        )
        uploaded = True
        stage = "create_study_document"
        document = create_study_document(
            authenticated_user,
            title=safe_name[:-4] or safe_name,
            file_name=safe_name,
            file_path=file_path,
        )
        document_id = str(document["id"])
        stage = "create_ingestion_job"
        job = create_ingestion_job(
            authenticated_user,
            document_id=document_id,
            status_value="pending",
        )
        return document, job, file_path
    except Exception as exc:
        if document_id:
            try:
                delete_study_document(authenticated_user, document_id)
            except Exception as cleanup_exc:
                logger.error("Failed to roll back uploaded document row (%s).", type(cleanup_exc).__name__)
        if uploaded:
            try:
                storage.from_(STORAGE_BUCKET).remove([file_path])
            except Exception as cleanup_exc:
                logger.error("Failed to roll back stored PDF (%s).", type(cleanup_exc).__name__)
        _log_persistence_failure(stage, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not save the uploaded PDF for processing.",
        ) from exc


@router.post("/upload-pdf", response_model=UploadPdfResponse)
async def upload_pdf(
    file: UploadFile = File(...),
    authenticated_user: AuthenticatedUser = Depends(get_current_user),
) -> UploadPdfResponse:
    """Store the PDF privately, create owned records, and queue RAG ingestion."""
    filename = _safe_filename(file.filename or "uploaded.pdf")
    with measure_stage("pdf_upload_read"):
        pdf_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    upload_metrics = {"pdf_bytes": len(pdf_bytes)}
    if len(pdf_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="PDF exceeds the maximum allowed size of 20 MB.")
    try:
        with measure_stage("pdf_validation", metrics=upload_metrics):
            validate_pdf_file(pdf_bytes, filename=filename, content_type=file.content_type)
    except DocumentIngestionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    with measure_stage("pdf_extraction", metrics=upload_metrics) as extraction_stage:
        extracted_text, extraction_error = await run_in_threadpool(extract_pdf_text, pdf_bytes)
        if extracted_text:
            upload_metrics["character_count"] = len(extracted_text)
            upload_metrics["page_count"] = extracted_text.count("--- Page ")
        if extraction_error:
            extraction_stage.fail("PDFExtractionError")
    if extraction_error:
        raise HTTPException(status_code=400, detail=extraction_error)

    with measure_stage("pdf_storage_and_record_creation", metrics=upload_metrics):
        document, job, _file_path = await run_in_threadpool(
            _upload_and_create_records,
            authenticated_user,
            filename,
            pdf_bytes,
        )
    job_id = str(job["id"])
    document_id = str(document["id"])
    ingestion_status = "pending"
    try:
        with measure_stage("ingestion_scheduling"):
            await run_in_threadpool(ingestion_dispatcher.submit, authenticated_user, document_id, job_id)
    except IngestionQueueFull:
        ingestion_status = "failed"
        try:
            await run_in_threadpool(
                update_ingestion_job,
                authenticated_user,
                job_id,
                {
                    "status": "failed",
                    "error_message": "Ingestion queue is full; please retry later.",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        except Exception as exc:
            logger.error("Could not mark rejected ingestion job failed (%s).", type(exc).__name__)
        logger.warning("Ingestion dispatch capacity reached; job was not queued.")
    except Exception as exc:
        ingestion_status = "failed"
        try:
            await run_in_threadpool(
                update_ingestion_job,
                authenticated_user,
                job_id,
                {
                    "status": "failed",
                    "error_message": "Ingestion could not be queued.",
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        except Exception as update_exc:
            logger.error("Could not mark undispatched ingestion job failed (%s).", type(update_exc).__name__)
        logger.error("Ingestion dispatch failed (%s).", type(exc).__name__)

    return UploadPdfResponse(
        extracted_text=extracted_text,
        filename=filename,
        character_count=len(extracted_text),
        document_id=document_id,
        ingestion_job_id=job_id,
        ingestion_status=ingestion_status,
    )
