"""RLS-aware Supabase CRUD query functions."""

from typing import Any

from fastapi import HTTPException, status

from backend.db.client import get_user_supabase_client
from backend.db.schemas import Columns, Tables


def _run_query(query):
    try:
        return query.execute().data
    except Exception as exc:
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


def fetch_generated_study_packs(authenticated_user: Any) -> list[dict[str, Any]]:
    client = get_user_supabase_client(authenticated_user)
    return _run_query(
        client.table(Tables.STUDY_PACKS)
        .select("*")
        .eq(Columns.USER_ID, authenticated_user.user_id)
        .order(Columns.CREATED_AT, desc=True)
    )
