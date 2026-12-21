"""RLS-aware Supabase CRUD query functions."""

import re
from typing import Any

from fastapi import HTTPException, status

from backend.db.client import get_user_supabase_client
from backend.db.schemas import Columns, Tables
from backend.utils.logger import logger
from backend.utils.performance import current_request_id


_SAFE_ERROR_CODE = re.compile(r"^[A-Z0-9_-]{1,32}$")


def _safe_supabase_error_fields(error: Exception) -> tuple[str, str, str]:
    """Extract only bounded error code, HTTP status and exception class."""
    code = getattr(error, "code", None) or getattr(error, "error_code", None)
    if isinstance(code, str):
        code = code.strip().upper()
    if not isinstance(code, str) or not _SAFE_ERROR_CODE.fullmatch(code):
        code = "unavailable"

    response = getattr(error, "response", None)
    http_status = getattr(error, "status_code", None)
    if http_status is None and response is not None:
        http_status = getattr(response, "status_code", None)
    if http_status is None:
        http_status = getattr(error, "status", None)
    if not isinstance(http_status, int) or not 100 <= http_status <= 599:
        http_status = "unavailable"

    exception_type = type(error).__name__
    if not re.fullmatch(r"[A-Za-z0-9_]{1,80}", exception_type):
        exception_type = "Exception"
    return code, str(http_status), exception_type


def _run_query(query, *, diagnostic_operation: str | None = None):
    try:
        return query.execute().data
    except Exception as exc:
        if diagnostic_operation is not None:
            error_code, http_status, exception_type = _safe_supabase_error_fields(exc)
            logger.error(
                "supabase_crud_failure request_id=%s operation=%s error_code=%s http_status=%s exception_type=%s",
                current_request_id(),
                diagnostic_operation,
                error_code,
                http_status,
                exception_type,
            )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Supabase database operation failed.",
        ) from exc


def fetch_user_profile(authenticated_user: Any) -> dict[str, Any] | None:
    client = get_user_supabase_client(authenticated_user)
    rows = _run_query(
        client.table(Tables.PROFILES)
        .select("*")
        .eq(Columns.ID, authenticated_user.user_id)
        .limit(1)
    )
    return rows[0] if rows else None


def create_user_profile(
    authenticated_user: Any,
    profile_data: dict[str, Any],
) -> dict[str, Any]:
    client = get_user_supabase_client(authenticated_user)
    # Never allow caller data to choose another owner's profile row.
    safe_data = {
        key: value for key, value in profile_data.items() if key != Columns.ID
    }
    safe_data[Columns.ID] = authenticated_user.user_id
    rows = _run_query(client.table(Tables.PROFILES).insert(safe_data).select("*"))
    return rows[0]


def fetch_uploaded_documents(authenticated_user: Any) -> list[dict[str, Any]]:
    client = get_user_supabase_client(authenticated_user)
    return _run_query(
        client.table(Tables.STUDY_DOCUMENTS)
        .select("*")
        .eq(Columns.USER_ID, authenticated_user.user_id)
        .order(Columns.CREATED_AT, desc=True)
    )


def create_study_document(
    authenticated_user: Any,
    *,
    title: str,
    file_name: str,
    file_path: str,
) -> dict[str, Any]:
    """Create an owned document row using the caller's RLS-scoped session."""
    client = get_user_supabase_client(authenticated_user)
    payload = {
        Columns.USER_ID: authenticated_user.user_id,
        "title": title,
        "file_name": file_name,
        "file_path": file_path,
    }
    rows = _run_query(client.table(Tables.STUDY_DOCUMENTS).insert(payload).select("*"))
    return rows[0]


def delete_study_document(authenticated_user: Any, document_id: str) -> None:
    """Delete an owned document row when upload setup cannot be completed."""
    client = get_user_supabase_client(authenticated_user)
    _run_query(
        client.table(Tables.STUDY_DOCUMENTS)
        .delete()
        .eq(Columns.ID, document_id)
        .eq(Columns.USER_ID, authenticated_user.user_id)
    )


def fetch_generated_study_packs(authenticated_user: Any) -> list[dict[str, Any]]:
    client = get_user_supabase_client(authenticated_user)
    return _run_query(
        client.table(Tables.STUDY_PACKS)
        .select("*")
        .eq(Columns.USER_ID, authenticated_user.user_id)
        .order(Columns.CREATED_AT, desc=True)
    )


def fetch_study_document(
    authenticated_user: Any,
    document_id: str,
) -> dict[str, Any] | None:
    """Fetch a single study_documents row owned by the authenticated user."""
    client = get_user_supabase_client(authenticated_user)
    rows = _run_query(
        client.table(Tables.STUDY_DOCUMENTS)
        .select("*")
        .eq(Columns.ID, document_id)
        .eq(Columns.USER_ID, authenticated_user.user_id)
        .limit(1)
    )
    return rows[0] if rows else None


def create_ingestion_job(
    authenticated_user: Any,
    document_id: str,
    status_value: str = "processing",
    started_at: str | None = None,
) -> dict[str, Any]:
    """Create a new ingestion_jobs record owned by the authenticated user."""
    client = get_user_supabase_client(authenticated_user)
    payload: dict[str, Any] = {
        Columns.DOCUMENT_ID: document_id,
        Columns.USER_ID: authenticated_user.user_id,
        "status": status_value,
    }
    if started_at is not None:
        payload["started_at"] = started_at
    rows = _run_query(client.table(Tables.INGESTION_JOBS).insert(payload).select("*"))
    return rows[0]


def update_ingestion_job(
    authenticated_user: Any,
    job_id: str,
    updates: dict[str, Any],
) -> dict[str, Any] | None:
    """Update an ingestion_jobs row owned by the authenticated user."""
    client = get_user_supabase_client(authenticated_user)
    rows = _run_query(
        client.table(Tables.INGESTION_JOBS)
        .update(updates)
        .eq(Columns.ID, job_id)
        .eq(Columns.USER_ID, authenticated_user.user_id)
        .select("*"),
        diagnostic_operation="ingestion_job_update",
    )
    return rows[0] if rows else None


def claim_failed_ingestion_job(
    authenticated_user: Any,
    job_id: str,
    *,
    started_at: str,
) -> dict[str, Any] | None:
    """Atomically claim a failed owned job so only one retry can be queued."""
    client = get_user_supabase_client(authenticated_user)
    rows = _run_query(
        client.table(Tables.INGESTION_JOBS)
        .update(
            {
                "status": "processing",
                "started_at": started_at,
                "completed_at": None,
                "current_stage": "retry_queued",
                "failed_stage": None,
                "error_category": None,
                "diagnostic_message": None,
                "error_message": None,
                "processed_chunks": 0,
                "failed_chunks": 0,
            }
        )
        .eq(Columns.ID, job_id)
        .eq(Columns.USER_ID, authenticated_user.user_id)
        .eq("status", "failed")
        .select("*")
    )
    return rows[0] if rows else None


def fetch_ingestion_job(
    authenticated_user: Any,
    job_id: str,
) -> dict[str, Any] | None:
    """Fetch an ingestion_jobs row owned by the authenticated user."""
    client = get_user_supabase_client(authenticated_user)
    rows = _run_query(
        client.table(Tables.INGESTION_JOBS)
        .select("*")
        .eq(Columns.ID, job_id)
        .eq(Columns.USER_ID, authenticated_user.user_id)
        .limit(1)
    )
    return rows[0] if rows else None


def fetch_latest_ingestion_job_for_document(
    authenticated_user: Any,
    document_id: str,
) -> dict[str, Any] | None:
    """Fetch the newest ingestion job for a document owned by the user."""
    client = get_user_supabase_client(authenticated_user)
    rows = _run_query(
        client.table(Tables.INGESTION_JOBS)
        .select("*")
        .eq(Columns.DOCUMENT_ID, document_id)
        .eq(Columns.USER_ID, authenticated_user.user_id)
        .order(Columns.CREATED_AT, desc=True)
        .limit(1)
    )
    return rows[0] if rows else None


def fetch_document_chunk_hashes(
    authenticated_user: Any,
    document_id: str,
) -> set[str]:
    """Return hashes already stored for an owned document (resume support)."""
    client = get_user_supabase_client(authenticated_user)
    rows = _run_query(
        client.table(Tables.DOCUMENT_CHUNKS)
        .select("content_hash")
        .eq(Columns.DOCUMENT_ID, document_id)
        .eq(Columns.USER_ID, authenticated_user.user_id)
    )
    return {row["content_hash"] for row in rows if row.get("content_hash")}


def upsert_document_chunks(
    authenticated_user: Any,
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Idempotently store a batch of chunks through the user's RLS-scoped client."""
    if not records:
        return []
    client = get_user_supabase_client(authenticated_user)
    rows = _run_query(
        client.table(Tables.DOCUMENT_CHUNKS)
        .upsert(records, on_conflict="document_id,content_hash")
        .select("id,document_id,content_hash")
    )
    return rows


def fetch_document_chunks(
    authenticated_user: Any,
    document_id: str,
) -> list[dict[str, Any]]:
    """Fetch stored chunks for a single owned document."""
    client = get_user_supabase_client(authenticated_user)
    return _run_query(
        client.table(Tables.DOCUMENT_CHUNKS)
        .select("*")
        .eq(Columns.DOCUMENT_ID, document_id)
        .eq(Columns.USER_ID, authenticated_user.user_id)
        .order("chunk_index")
    )


def delete_document_chunks(authenticated_user: Any, document_id: str) -> int:
    """Delete chunks for an owned document, returning the number removed."""
    client = get_user_supabase_client(authenticated_user)
    rows = _run_query(
        client.table(Tables.DOCUMENT_CHUNKS)
        .delete()
        .eq(Columns.DOCUMENT_ID, document_id)
        .eq(Columns.USER_ID, authenticated_user.user_id)
        .select("id")
    )
    return len(rows)
