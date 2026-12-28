"""Ownership-scoped repository for encrypted Google Drive credentials."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from backend.db.client import get_private_supabase_client


def _validated_user_id(user_id: str) -> str:
    """Normalize and validate a Supabase UUID before any privileged RPC."""
    try:
        return str(UUID(user_id))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("A valid user ID is required.") from exc


def get_connection(user_id: str) -> dict | None:
    """Fetch only the connection row matching the verified user ID."""
    owner_id = _validated_user_id(user_id)
    result = get_private_supabase_client(owner_id).rpc(
        "get_google_drive_connection", {"p_user_id": owner_id}
    ).execute()
    rows = result.data or []
    return rows[0] if rows else None


def save_connection(
    user_id: str,
    encrypted_access_token: str,
    encrypted_refresh_token: str,
    expires_at: datetime,
    *,
    google_account_id: str | None = None,
    google_account_email: str | None = None,
) -> None:
    """Upsert encrypted credentials for exactly one Supabase user."""
    owner_id = _validated_user_id(user_id)
    if not encrypted_access_token or not encrypted_refresh_token:
        raise ValueError("Encrypted access and refresh tokens are required.")
    get_private_supabase_client(owner_id).rpc(
        "save_google_drive_connection",
        {
            "p_user_id": owner_id,
            "p_encrypted_access_token": encrypted_access_token,
            "p_encrypted_refresh_token": encrypted_refresh_token,
            "p_access_token_expires_at": expires_at.isoformat(),
            "p_google_account_id": google_account_id,
            "p_google_account_email": google_account_email,
        },
    ).execute()


def delete_connection(user_id: str) -> bool:
    """Delete only the Google connection belonging to the supplied user."""
    owner_id = _validated_user_id(user_id)
    result = get_private_supabase_client(owner_id).rpc(
        "delete_google_drive_connection", {"p_user_id": owner_id}
    ).execute()
    return bool(result.data)
