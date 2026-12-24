
"""Centralized Supabase client factory and connection validation."""

from functools import lru_cache
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status

from backend.core.config import get_settings
from backend.db.schemas import Columns, Tables


class SupabaseConfigurationError(RuntimeError):
    """Raised when Supabase connection configuration is incomplete."""


@lru_cache(maxsize=1)
def _connection_config() -> tuple[str, str]:
    settings = get_settings()
    url = settings.supabase_url.rstrip("/")
    key = settings.supabase_publishable_key

    if not url or not key:
        missing = []
        if not url:
            missing.append("SUPABASE_URL")
        if not key:
            missing.append("a public/publishable Supabase key")
        raise SupabaseConfigurationError(
            "Supabase is not configured (missing " + " and ".join(missing) + ")."
        )

    if not url.startswith(("https://", "http://")):
        raise SupabaseConfigurationError("SUPABASE_URL must be an HTTP(S) URL.")

    return url, key


def _new_client(access_token: str | None = None):
    try:
        from supabase import ClientOptions, create_client
    except ImportError as exc:
        raise SupabaseConfigurationError(
            "The supabase Python package is not installed."
        ) from exc

    url, key = _connection_config()
    options = ClientOptions(
        headers={"Authorization": f"Bearer {access_token}"} if access_token else {}
    )
    return create_client(url, key, options=options)


# Existing public/publishable client.
try:
    supabase = _new_client()
except Exception as exc:
    _client_init_error = exc
    supabase = None
else:
    _client_init_error = None


def get_user_supabase_client(authenticated_user: Any):
    """Create a client using the verified user's Supabase JWT."""
    token = getattr(authenticated_user, "access_token", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A verified user session is required for database access.",
        )

    try:
        return _new_client(token)
    except SupabaseConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase database access is not configured.",
        ) from exc


def get_user_storage_client(authenticated_user: Any):
    """Return Storage bound to the verified user's JWT and RLS."""
    return get_user_supabase_client(authenticated_user).storage


@lru_cache(maxsize=1)
def _new_private_client():
    """Create a server-only Supabase client using the secret key."""
    try:
        from supabase import create_client
    except ImportError as exc:
        raise SupabaseConfigurationError(
            "The supabase Python package is not installed."
        ) from exc

    settings = get_settings()
    url = settings.supabase_url.rstrip("/")
    secret_key = settings.supabase_secret_key

    if not url or not secret_key:
        raise SupabaseConfigurationError(
            "Private Supabase access is not configured."
        )

    if not url.startswith(("https://", "http://")):
        raise SupabaseConfigurationError(
            "SUPABASE_URL must be an HTTP(S) URL."
        )

    return create_client(url, secret_key)


def get_private_supabase_client(user_id: str):
    """
    Return the server-only client for a private operation scoped by user ID.

    This client bypasses RLS. Callers must validate user_id from a verified
    Supabase JWT or signed, single-use OAuth state and pass it to an RPC that
    filters by that ID. This factory does not enforce row ownership.
    """
    try:
        UUID(user_id)
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid user identity is required.",
        )

    try:
        return _new_private_client()
    except SupabaseConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Private Supabase access is not configured.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Private Supabase access is unavailable.",
        ) from exc


def validate_supabase_connection() -> bool:
    """Validate the existing RLS-respecting public client."""
    if supabase is None:
        raise SupabaseConfigurationError(
            "Supabase client initialization failed."
        ) from _client_init_error

    try:
        supabase.table(Tables.PROFILES).select(Columns.ID).limit(1).execute()
        return True
    except Exception as exc:
        raise SupabaseConfigurationError(
            "Could not validate access to the Supabase profiles table."
        ) from exc
