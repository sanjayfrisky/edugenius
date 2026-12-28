"""Per-user Google Drive OAuth and read-only MCP endpoints."""

from __future__ import annotations

import logging
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from backend.core.config import get_settings
from backend.core.security import AuthenticatedUser, get_current_user
from backend.db import google_drive_connections as connections
from backend.services.google_drive_mcp import READ_ONLY_TOOLS, call_read_only_drive_tool
from backend.services.google_drive_oauth import (
    GoogleDriveNotConnected,
    GoogleReauthorizationRequired,
    build_authorization_url,
    create_signed_state,
    exchange_authorization_code,
    oauth_configuration,
    revoke_google_token,
    store_oauth_tokens,
    validate_signed_state,
)
from backend.services.google_token_encryption import (
    GoogleTokenEncryptionError,
    decrypt_google_token,
)

router = APIRouter(prefix="/google-drive", tags=["Google Drive"])
_STATE_COOKIE = "edugenius_google_oauth_state"
logger = logging.getLogger(__name__)


def _cookie_options(redirect_uri: str) -> dict:
    secure = redirect_uri.startswith("https://")
    return {
        "httponly": True,
        "secure": secure,
        "samesite": "none" if secure else "lax",
        "path": "/api/google-drive",
        "max_age": 600,
    }


def _validated_frontend_origin(request: Request) -> str:
    origin = request.headers.get("origin", "").rstrip("/")
    if not origin or origin not in get_settings().cors_origins:
        raise HTTPException(status_code=400, detail="Frontend origin is not allowed.")
    return origin


@router.post("/connect")
def start_google_drive_oauth(
    request: Request,
    response: Response,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Start the user's own Google OAuth flow and set its CSRF cookie."""
    _, _, redirect_uri = oauth_configuration()
    origin = _validated_frontend_origin(request)
    state = create_signed_state(user.user_id, origin)
    response.set_cookie(_STATE_COOKIE, state, **_cookie_options(redirect_uri))
    return {"authorization_url": build_authorization_url(state)}


@router.get("/callback")
async def google_drive_oauth_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    """Validate the browser-bound OAuth state and store encrypted tokens."""
    state_data = validate_signed_state(
        state or "", request.cookies.get(_STATE_COOKIE)
    )
    frontend_origin = state_data["frontend_origin"]
    if frontend_origin not in get_settings().cors_origins:
        raise HTTPException(status_code=400, detail="OAuth state origin is invalid.")
    result = "error"
    if not error and code:
        operation = "authorization_code_exchange"
        try:
            token_data = await exchange_authorization_code(code)
            operation = "token_encryption_and_storage"
            await run_in_threadpool(
                store_oauth_tokens, state_data["user_id"], token_data
            )
            result = "connected"
        except Exception as exc:
            logger.warning(
                "Google Drive OAuth callback failed (operation=%s error_type=%s)",
                operation,
                type(exc).__name__,
            )
            result = "error"
    redirect_url = f"{frontend_origin}/dashboard?{urlencode({'drive': result})}"
    response = RedirectResponse(redirect_url, status_code=status.HTTP_303_SEE_OTHER)
    _, _, redirect_uri = oauth_configuration()
    cookie_options = _cookie_options(redirect_uri)
    cookie_options.pop("max_age")
    response.delete_cookie(_STATE_COOKIE, **cookie_options)
    return response


@router.get("/status")
def google_drive_status(user: AuthenticatedUser = Depends(get_current_user)):
    """Return connection status without returning token or account secrets."""
    try:
        connection = connections.get_connection(user.user_id)
    except Exception as exc:
        raise HTTPException(
            status_code=503, detail="Google Drive connection status is unavailable."
        ) from exc
    return {"connected": connection is not None}


@router.post("/disconnect")
async def disconnect_google_drive(
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Revoke the user's Google grant when possible, then delete local tokens."""
    try:
        connection = await run_in_threadpool(connections.get_connection, user.user_id)
        revoked = False
        if connection:
            try:
                refresh_token = await run_in_threadpool(
                    decrypt_google_token, connection["encrypted_refresh_token"]
                )
                revoked = await revoke_google_token(refresh_token)
            except GoogleTokenEncryptionError:
                revoked = False
        await run_in_threadpool(connections.delete_connection, user.user_id)
    except Exception as exc:
        raise HTTPException(
            status_code=503, detail="Google Drive could not be disconnected."
        ) from exc
    return {"connected": False, "google_revocation_confirmed": revoked}


@router.post("/mcp/tools/{tool_name}")
async def call_google_drive_tool(
    tool_name: str,
    arguments: dict,
    user: AuthenticatedUser = Depends(get_current_user),
):
    """Call one user-owned, read-only Google Drive MCP tool."""
    if tool_name not in READ_ONLY_TOOLS:
        raise HTTPException(status_code=403, detail="This Drive tool is not enabled.")
    try:
        return await call_read_only_drive_tool(user.user_id, tool_name, arguments)
    except GoogleDriveNotConnected as exc:
        raise HTTPException(status_code=409, detail="Connect Google Drive first.") from exc
    except GoogleReauthorizationRequired as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except (RuntimeError, GoogleTokenEncryptionError) as exc:
        raise HTTPException(status_code=502, detail="Google Drive request failed.") from exc
