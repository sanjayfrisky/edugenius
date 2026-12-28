"""Google OAuth helpers, state validation, token refresh, and revocation."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlparse
from uuid import UUID

import httpx
from fastapi import HTTPException, status
from starlette.concurrency import run_in_threadpool

from backend.core.config import Settings, get_settings
from backend.db import google_drive_connections as connections
from backend.services.google_token_encryption import (
    GoogleTokenEncryptionError,
    decrypt_google_token,
    derive_oauth_state_key,
    encrypt_google_token,
)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GOOGLE_SCOPES = (
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/drive.file",
)
OAUTH_STATE_MAX_AGE_SECONDS = 600


class GoogleDriveNotConnected(RuntimeError):
    """Raised when the user has no stored Drive connection."""


class GoogleReauthorizationRequired(RuntimeError):
    """Raised after Google permanently rejects a stored refresh token."""


def oauth_configuration(settings: Settings | None = None) -> tuple[str, str, str]:
    """Return validated client settings without revealing their values."""
    current = settings or get_settings()
    client_id = current.google_drive_client_id
    client_secret = current.google_drive_client_secret
    redirect_uri = current.google_drive_redirect_uri
    if not client_id or not client_secret or not redirect_uri:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Drive OAuth is not configured on the backend.",
        )
    if "?" in redirect_uri or "#" in redirect_uri or not urlparse(redirect_uri).netloc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Drive OAuth callback URL is invalid.",
        )
    parsed_redirect = urlparse(redirect_uri)
    if parsed_redirect.path != "/api/google-drive/callback" or not (
        parsed_redirect.scheme == "https"
        or (
            parsed_redirect.scheme == "http"
            and parsed_redirect.hostname in {"localhost", "127.0.0.1"}
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Drive OAuth callback must use HTTPS and the callback route.",
        )
    return client_id, client_secret, redirect_uri


def create_signed_state(
    user_id: str,
    frontend_origin: str,
    *,
    settings: Settings | None = None,
    now: int | None = None,
) -> str:
    """Create a signed, expiring state bound to one user and browser cookie."""
    owner_id = str(UUID(user_id))
    payload = {
        "uid": owner_id,
        "origin": frontend_origin,
        "iat": int(time.time() if now is None else now),
        "nonce": secrets.token_urlsafe(32),
    }
    encoded = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ).decode("ascii").rstrip("=")
    signature = hmac.new(
        derive_oauth_state_key(settings), encoded.encode("ascii"), hashlib.sha256
    ).hexdigest()
    return f"{encoded}.{signature}"


def validate_signed_state(
    state: str,
    cookie_state: str | None,
    *,
    settings: Settings | None = None,
    now: int | None = None,
) -> dict[str, str]:
    """Validate HMAC, browser cookie binding, user ID, and state age."""
    if not state or not cookie_state or not hmac.compare_digest(state, cookie_state):
        raise HTTPException(status_code=400, detail="OAuth state validation failed.")
    try:
        encoded, supplied_signature = state.split(".", maxsplit=1)
        expected = hmac.new(
            derive_oauth_state_key(settings), encoded.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(supplied_signature, expected):
            raise ValueError("signature")
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        issued_at = int(payload["iat"])
        owner_id = str(UUID(payload["uid"]))
        origin = payload["origin"]
        current_time = int(time.time() if now is None else now)
        age = current_time - issued_at
        if not isinstance(origin, str) or not 0 <= age <= OAUTH_STATE_MAX_AGE_SECONDS:
            raise ValueError("expired")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail="OAuth state validation failed.") from exc
    return {"user_id": owner_id, "frontend_origin": origin}


def build_authorization_url(state: str, settings: Settings | None = None) -> str:
    """Build Google's documented server-side authorization request."""
    client_id, _, redirect_uri = oauth_configuration(settings)
    return GOOGLE_AUTH_URL + "?" + urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(GOOGLE_SCOPES),
            "access_type": "offline",
            "include_granted_scopes": "true",
            "state": state,
        }
    )


async def exchange_authorization_code(code: str) -> dict:
    """Exchange an authorization code without logging token responses."""
    client_id, client_secret, redirect_uri = oauth_configuration()
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            headers={"Accept": "application/json"},
        )
    if response.status_code != 200:
        raise RuntimeError("Google authorization code exchange failed.")
    data = response.json()
    access_token = data.get("access_token")
    expires_in = data.get("expires_in")
    if not isinstance(access_token, str) or not access_token:
        raise RuntimeError("Google returned an invalid token response.")
    if not isinstance(expires_in, int) or expires_in <= 0:
        raise RuntimeError("Google returned an invalid token expiry.")
    return data


def store_oauth_tokens(user_id: str, token_data: dict) -> None:
    """Encrypt new tokens and preserve a prior refresh token when omitted."""
    access_token = token_data["access_token"]
    refresh_token = token_data.get("refresh_token")
    prior = None
    if not refresh_token:
        prior = connections.get_connection(user_id)
        if prior:
            refresh_token = decrypt_google_token(prior["encrypted_refresh_token"])
    if not isinstance(refresh_token, str) or not refresh_token:
        raise GoogleTokenEncryptionError(
            "Google did not provide offline access. Reconnect and approve Drive access."
        )
    expires_at = datetime.now(timezone.utc) + timedelta(
        seconds=int(token_data["expires_in"])
    )
    connections.save_connection(
        user_id,
        encrypt_google_token(access_token),
        encrypt_google_token(refresh_token),
        expires_at,
    )


async def get_valid_access_token(user_id: str) -> str:
    """Return a fresh access token and persist successful refreshes."""
    connection = await run_in_threadpool(connections.get_connection, user_id)
    if not connection:
        raise GoogleDriveNotConnected("Google Drive is not connected.")
    access_token = decrypt_google_token(connection["encrypted_access_token"])
    refresh_token = decrypt_google_token(connection["encrypted_refresh_token"])
    expires_at = datetime.fromisoformat(
        connection["access_token_expires_at"].replace("Z", "+00:00")
    )
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at > datetime.now(timezone.utc) + timedelta(seconds=60):
        return access_token

    client_id, client_secret, _ = oauth_configuration()
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
            headers={"Accept": "application/json"},
        )
    if response.status_code != 200:
        try:
            error_code = (
                response.json().get("error")
                if response.headers.get("content-type", "").startswith("application/json")
                else ""
            )
        except (ValueError, AttributeError):
            error_code = ""
        if error_code in {"invalid_grant", "invalid_client"}:
            await run_in_threadpool(connections.delete_connection, user_id)
            raise GoogleReauthorizationRequired(
                "Google Drive authorization expired. Connect the account again."
            )
        raise RuntimeError("Google access token refresh failed.")
    refreshed = response.json()
    new_access_token = refreshed.get("access_token")
    expires_in = refreshed.get("expires_in")
    if not isinstance(new_access_token, str) or not new_access_token:
        raise RuntimeError("Google returned an invalid refresh response.")
    if not isinstance(expires_in, int) or expires_in <= 0:
        raise RuntimeError("Google returned an invalid token expiry.")
    new_refresh_token = refreshed.get("refresh_token") or refresh_token
    await run_in_threadpool(
        connections.save_connection,
        user_id,
        encrypt_google_token(new_access_token),
        encrypt_google_token(new_refresh_token),
        datetime.now(timezone.utc) + timedelta(seconds=expires_in),
        google_account_id=connection.get("google_account_id"),
        google_account_email=connection.get("google_account_email"),
    )
    return new_access_token


async def revoke_google_token(refresh_token: str) -> bool:
    """Ask Google to revoke a token, returning only success status."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                GOOGLE_REVOKE_URL,
                data={"token": refresh_token},
                headers={"Accept": "application/json"},
            )
        return response.status_code == 200
    except httpx.HTTPError:
        return False
