"""Fernet encryption for Google OAuth tokens stored by the backend."""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging

from cryptography.fernet import Fernet, InvalidToken

from backend.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class GoogleTokenEncryptionError(RuntimeError):
    """Raised when token encryption configuration or ciphertext is invalid."""


def _key_bytes(settings: Settings | None = None) -> bytes:
    configured = (settings or get_settings()).google_token_encryption_key
    if not configured:
        logger.error("Google token encryption key validation failed (reason=missing)")
        raise GoogleTokenEncryptionError(
            "Google token encryption is not configured."
        )
    try:
        raw_key = base64.urlsafe_b64decode(configured.encode("ascii"))
        if len(raw_key) != 32:
            raise ValueError("wrong key length")
    except (UnicodeEncodeError, ValueError, TypeError) as exc:
        logger.error(
            "Google token encryption key validation failed (reason=invalid_format)"
        )
        raise GoogleTokenEncryptionError(
            "Google token encryption configuration is invalid."
        ) from exc
    return raw_key


def _fernet(settings: Settings | None = None) -> Fernet:
    """Build a validated Fernet instance without logging key material."""
    configured = (settings or get_settings()).google_token_encryption_key
    _key_bytes(settings)
    try:
        return Fernet(configured.encode("ascii"))
    except (UnicodeEncodeError, ValueError, TypeError) as exc:
        logger.error(
            "Google token encryption key validation failed (reason=fernet_rejected)"
        )
        raise GoogleTokenEncryptionError(
            "Google token encryption configuration is invalid."
        ) from exc


def encrypt_google_token(token: str, settings: Settings | None = None) -> str:
    """Encrypt one non-empty Google OAuth token for database storage."""
    if not isinstance(token, str) or not token:
        raise GoogleTokenEncryptionError("A non-empty token is required.")
    try:
        return _fernet(settings).encrypt(token.encode("utf-8")).decode("ascii")
    except UnicodeEncodeError as exc:
        raise GoogleTokenEncryptionError("Token encoding is invalid.") from exc


def decrypt_google_token(ciphertext: str, settings: Settings | None = None) -> str:
    """Decrypt a database token on the backend; never include it in errors."""
    if not isinstance(ciphertext, str) or not ciphertext:
        raise GoogleTokenEncryptionError("Encrypted token is missing.")
    try:
        return _fernet(settings).decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError, ValueError) as exc:
        logger.error("Google token decryption failed (operation=decrypt_stored_token)")
        raise GoogleTokenEncryptionError(
            "Stored Google token could not be decrypted."
        ) from exc


def derive_oauth_state_key(settings: Settings | None = None) -> bytes:
    """Derive a purpose-separated HMAC key from the Fernet key material."""
    raw_key = _key_bytes(settings)
    return hmac.new(
        raw_key,
        b"EduGenius Google OAuth state signing key v1",
        hashlib.sha256,
    ).digest()
