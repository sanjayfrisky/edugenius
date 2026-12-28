"""Security and lifecycle tests for per-user Google Drive OAuth credentials."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException

from backend.core.config import get_settings
from backend.core.security import AuthenticatedUser
from backend.db import google_drive_connections as connections
from backend.services.google_drive_oauth import (
    GoogleDriveNotConnected,
    GoogleReauthorizationRequired,
    get_valid_access_token,
    build_authorization_url,
    oauth_configuration,
    validate_signed_state,
)
from backend.services.google_token_encryption import (
    GoogleTokenEncryptionError,
    decrypt_google_token,
    encrypt_google_token,
)


def configured_settings() -> object:
    return replace(
        get_settings(),
        google_token_encryption_key=Fernet.generate_key().decode("ascii"),
        google_drive_client_id="drive-client-id-test",
        google_drive_client_secret="drive-client-secret-test",
        google_drive_redirect_uri="https://api.example.test/api/google-drive/callback",
    )


def encrypted_connection(settings: object, expires_at: datetime) -> dict[str, str]:
    return {
        "encrypted_access_token": encrypt_google_token("access-old", settings),
        "encrypted_refresh_token": encrypt_google_token("refresh-old", settings),
        "access_token_expires_at": expires_at.isoformat(),
    }


def test_google_drive_settings_are_separate_from_legacy_google_oauth(monkeypatch) -> None:
    from backend.core import config

    values = {
        "GOOGLE_DRIVE_CLIENT_ID": "drive-client-id-test",
        "GOOGLE_DRIVE_CLIENT_SECRET": "drive-client-secret-test",
        "GOOGLE_DRIVE_REDIRECT_URI": "https://drive.example.test/api/google-drive/callback",
        "GOOGLE_OAUTH_CLIENT_ID": "legacy-client-id-test",
        "GOOGLE_OAUTH_CLIENT_SECRET": "legacy-client-secret-test",
        "GOOGLE_OAUTH_REDIRECT_URI": "https://legacy.example.test/callback",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)

    config.get_settings.cache_clear()
    try:
        settings = config.get_settings()
    finally:
        config.get_settings.cache_clear()

    assert settings.google_drive_client_id == values["GOOGLE_DRIVE_CLIENT_ID"]
    assert settings.google_drive_client_secret == values["GOOGLE_DRIVE_CLIENT_SECRET"]
    assert settings.google_drive_redirect_uri == values["GOOGLE_DRIVE_REDIRECT_URI"]
    assert settings.google_oauth_client_id == values["GOOGLE_OAUTH_CLIENT_ID"]
    assert settings.google_oauth_client_secret == values["GOOGLE_OAUTH_CLIENT_SECRET"]
    assert settings.google_oauth_redirect_uri == values["GOOGLE_OAUTH_REDIRECT_URI"]


def test_encrypt_and_decrypt_google_tokens() -> None:
    settings = configured_settings()
    encrypted = encrypt_google_token("access-secret", settings)
    assert encrypted != "access-secret"
    assert decrypt_google_token(encrypted, settings) == "access-secret"


def test_invalid_and_missing_encryption_configuration_fail_closed(caplog) -> None:
    settings = configured_settings()
    with pytest.raises(GoogleTokenEncryptionError, match="configuration is invalid"):
        encrypt_google_token("access-secret", replace(settings, google_token_encryption_key="bad"))
    assert "reason=invalid_format" in caplog.text
    assert "bad" not in caplog.text
    with pytest.raises(GoogleTokenEncryptionError, match="not configured"):
        encrypt_google_token("access-secret", replace(settings, google_token_encryption_key=""))
    assert "reason=missing" in caplog.text


def test_unreadable_ciphertext_fails_without_exposing_plaintext() -> None:
    settings = configured_settings()
    with pytest.raises(GoogleTokenEncryptionError, match="could not be decrypted"):
        decrypt_google_token("not-valid-ciphertext", settings)


def test_oauth_state_is_bound_to_cookie_and_expiry() -> None:
    settings = configured_settings()
    user_id = str(uuid4())
    from backend.services.google_drive_oauth import create_signed_state

    state = create_signed_state(user_id, "https://web.example.test", settings=settings, now=1000)
    result = validate_signed_state(state, state, settings=settings, now=1050)
    assert result == {
        "user_id": user_id,
        "frontend_origin": "https://web.example.test",
    }
    with pytest.raises(HTTPException, match="OAuth state validation failed"):
        validate_signed_state(state, "different-cookie", settings=settings, now=1050)
    with pytest.raises(HTTPException, match="OAuth state validation failed"):
        validate_signed_state(state, state, settings=settings, now=2000)


def test_google_authorization_uses_offline_drive_scopes_and_exact_callback() -> None:
    from urllib.parse import parse_qs, urlparse

    from backend.services.google_drive_oauth import GOOGLE_SCOPES

    settings = configured_settings()
    url = build_authorization_url("signed-state", settings)
    params = parse_qs(urlparse(url).query)
    assert params["redirect_uri"] == [settings.google_drive_redirect_uri]
    assert params["access_type"] == ["offline"]
    assert params["state"] == ["signed-state"]
    assert params["scope"] == [" ".join(GOOGLE_SCOPES)]
    assert oauth_configuration(settings)[2] == settings.google_drive_redirect_uri


def test_oauth_callback_deletes_state_cookie_with_supported_options() -> None:
    from starlette.requests import Request

    from backend.routes.google_drive import google_drive_oauth_callback

    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/google-drive/callback",
            "headers": [],
            "query_string": b"",
            "server": ("testserver", 80),
            "scheme": "http",
        }
    )
    settings = SimpleNamespace(cors_origins=("https://web.example.test",))
    with (
        patch("backend.routes.google_drive.get_settings", return_value=settings),
        patch(
            "backend.routes.google_drive.validate_signed_state",
            return_value={
                "user_id": str(uuid4()),
                "frontend_origin": "https://web.example.test",
            },
        ),
        patch(
            "backend.routes.google_drive.oauth_configuration",
            return_value=("client-id", "client-secret", "https://api.example.test/api/google-drive/callback"),
        ),
    ):
        response = asyncio.run(
            google_drive_oauth_callback(
                request, state="signed-state", error="access_denied"
            )
        )

    set_cookie = response.headers["set-cookie"]
    assert "Max-Age=0" in set_cookie
    assert "Path=/api/google-drive" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "Secure" in set_cookie
    assert "SameSite=none" in set_cookie


def test_oauth_callback_logs_token_storage_failure_stage(caplog) -> None:
    from starlette.requests import Request

    from backend.routes.google_drive import google_drive_oauth_callback

    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/google-drive/callback",
            "headers": [],
            "query_string": b"",
            "server": ("testserver", 80),
            "scheme": "http",
        }
    )
    settings = SimpleNamespace(cors_origins=("https://web.example.test",))
    with (
        patch("backend.routes.google_drive.get_settings", return_value=settings),
        patch(
            "backend.routes.google_drive.validate_signed_state",
            return_value={
                "user_id": str(uuid4()),
                "frontend_origin": "https://web.example.test",
            },
        ),
        patch(
            "backend.routes.google_drive.oauth_configuration",
            return_value=("client-id", "client-secret", "https://api.example.test/api/google-drive/callback"),
        ),
        patch(
            "backend.routes.google_drive.exchange_authorization_code",
            return_value={"access_token": "test-access", "expires_in": 3600},
        ),
        patch(
            "backend.routes.google_drive.store_oauth_tokens",
            side_effect=GoogleTokenEncryptionError("safe test failure"),
        ),
    ):
        response = asyncio.run(
            google_drive_oauth_callback(request, code="test-code", state="signed-state")
        )

    assert "operation=token_encryption_and_storage" in caplog.text
    assert "GoogleTokenEncryptionError" in caplog.text
    assert "test-access" not in caplog.text
    assert "test-code" not in caplog.text
    assert "drive=error" in response.headers["location"]


def test_oauth_configuration_rejects_wrong_callback_path() -> None:
    settings = replace(
        configured_settings(),
        google_drive_redirect_uri="https://api.example.test/wrong-path",
    )
    with pytest.raises(HTTPException, match="callback must use HTTPS"):
        oauth_configuration(settings)


def test_repository_rpc_keeps_two_users_isolated() -> None:
    first_user_id = str(uuid4())
    second_user_id = str(uuid4())
    client = Mock()
    client.rpc.return_value.execute.side_effect = [
        SimpleNamespace(data=[{"user_id": first_user_id}]),
        SimpleNamespace(data=[{"user_id": second_user_id}]),
    ]
    with patch("backend.db.google_drive_connections.get_private_supabase_client", return_value=client):
        first = connections.get_connection(first_user_id)
        second = connections.get_connection(second_user_id)
    assert first == {"user_id": first_user_id}
    assert second == {"user_id": second_user_id}
    assert [call.args[1]["p_user_id"] for call in client.rpc.call_args_list] == [
        first_user_id,
        second_user_id,
    ]


def test_missing_access_token_record_requires_connection() -> None:
    with patch("backend.services.google_drive_oauth.connections.get_connection", return_value=None):
        with pytest.raises(GoogleDriveNotConnected):
            asyncio.run(get_valid_access_token(str(uuid4())))


def test_expired_access_token_refreshes_and_updates_only_its_user() -> None:
    settings = configured_settings()
    user_id = str(uuid4())
    row = encrypted_connection(settings, datetime.now(timezone.utc) - timedelta(minutes=2))
    response = SimpleNamespace(
        status_code=200,
        headers={"content-type": "application/json"},
        json=lambda: {"access_token": "access-new", "expires_in": 3600},
    )

    class FakeAsyncClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            return response

    with (
        patch("backend.services.google_drive_oauth.get_settings", return_value=settings),
        patch("backend.services.google_token_encryption.get_settings", return_value=settings),
        patch("backend.services.google_drive_oauth.connections.get_connection", return_value=row),
        patch("backend.services.google_drive_oauth.connections.save_connection") as save,
        patch("backend.services.google_drive_oauth.httpx.AsyncClient", FakeAsyncClient),
    ):
        result = asyncio.run(get_valid_access_token(user_id))
    assert result == "access-new"
    assert save.call_args.args[0] == user_id
    assert decrypt_google_token(save.call_args.args[1], settings) == "access-new"
    assert decrypt_google_token(save.call_args.args[2], settings) == "refresh-old"


def test_revoked_refresh_token_deletes_connection_and_requires_reauthorization() -> None:
    settings = configured_settings()
    user_id = str(uuid4())
    row = encrypted_connection(settings, datetime.now(timezone.utc) - timedelta(minutes=2))
    response = SimpleNamespace(
        status_code=400,
        headers={"content-type": "application/json"},
        json=lambda: {"error": "invalid_grant"},
    )

    class FakeAsyncClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, *_args, **_kwargs):
            return response

    with (
        patch("backend.services.google_drive_oauth.get_settings", return_value=settings),
        patch("backend.services.google_token_encryption.get_settings", return_value=settings),
        patch("backend.services.google_drive_oauth.connections.get_connection", return_value=row),
        patch("backend.services.google_drive_oauth.connections.delete_connection") as delete,
        patch("backend.services.google_drive_oauth.httpx.AsyncClient", FakeAsyncClient),
    ):
        with pytest.raises(GoogleReauthorizationRequired):
            asyncio.run(get_valid_access_token(user_id))
    delete.assert_called_once_with(user_id)


def test_disconnect_always_removes_local_connection_after_revocation_attempt() -> None:
    from backend.routes.google_drive import disconnect_google_drive

    user = AuthenticatedUser(user_id=str(uuid4()), access_token="verified")
    row = {"encrypted_refresh_token": "ciphertext"}
    with (
        patch("backend.routes.google_drive.connections.get_connection", return_value=row),
        patch("backend.routes.google_drive.connections.delete_connection", return_value=True) as delete,
        patch("backend.routes.google_drive.decrypt_google_token", return_value="refresh-value"),
        patch("backend.routes.google_drive.revoke_google_token", return_value=False),
    ):
        result = asyncio.run(disconnect_google_drive(user))
    assert result == {"connected": False, "google_revocation_confirmed": False}
    delete.assert_called_once_with(user.user_id)
