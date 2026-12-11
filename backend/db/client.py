"""Centralized, request-scoped Supabase client factory and connection validation."""

from functools import lru_cache
from typing import Any

from fastapi import HTTPException, status

from backend.core.config import get_settings
from backend.db.schemas import Columns, Tables


class SupabaseConfigurationError(RuntimeError):
    """Raised when the public Supabase connection configuration is incomplete."""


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
            "The supabase Python package is not installed. Install backend requirements."
        ) from exc

    url, key = _connection_config()
    options = ClientOptions(
        headers={"Authorization": f"Bearer {access_token}"} if access_token else {}
    )
    return create_client(url, key, options=options)


# Module-level client for startup/smoke checks. User-scoped operations use
# get_user_supabase_client so each request carries its verified user's JWT.
try:
    supabase = _new_client()
except (SupabaseConfigurationError, Exception) as exc:
    _client_init_error = exc
    supabase = None
else:
    _client_init_error = None


def get_user_supabase_client(authenticated_user: Any):
    """Create a Supabase client using the token already verified by security.py."""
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
    """Return the Storage API bound to the same verified user's JWT and RLS."""
    return get_user_supabase_client(authenticated_user).storage


def validate_supabase_connection() -> bool:
    """Run a minimal RLS-respecting profiles read to validate PostgREST access."""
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
