import logging


class UserRateLimitError(RuntimeError):
    """Raised when a single user exceeds the configured per-minute request limit."""

    def __init__(self, message: str, retry_after_seconds: int = 60):
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds

class RateLimitBackendError(RuntimeError):
    """Raised when the shared database limiter cannot safely decide a request."""

_rate_limit_logger = logging.getLogger("edugenius.rate_limit")

def _rate_limit_error_metadata(exc: Exception) -> tuple[str, str, str]:
    """Extract only safe classification, database code, status, and class."""
    code = "unknown"
    status = "unknown"
    category = "rpc_failure"
    current: BaseException | None = exc
    while current is not None:
        candidate_code = getattr(current, "code", None)
        candidate_status = getattr(current, "status_code", None) or getattr(current, "status", None)
        if candidate_code:
            code = str(candidate_code)[:40]
        if candidate_status:
            status = str(candidate_status)[:12]
        current = current.__cause__
    if isinstance(exc, TimeoutError):
        category = "database_timeout"
    elif code in {"42883", "PGRST202"}:
        category = "rpc_missing"
    elif code in {"42501", "PGRST301"}:
        category = "rpc_permission_or_auth"
    elif code in {"28000", "PGRST302"}:
        category = "session_rejected"
    return category, code, status

def _log_rate_limit_failure(exc: Exception, category: str | None = None) -> None:
    from backend.utils.performance import current_request_id

    failure_category, code, status = _rate_limit_error_metadata(exc)
    _rate_limit_logger.error(
        "request_id=%s endpoint=%s rpc=%s failure_category=%s error_code=%s http_status=%s exception_class=%s",
        current_request_id(), "ai_rate_limited_endpoint", "consume_ai_rate_limit",
        category or failure_category, code, status, type(exc).__name__,
    )

def enforce_user_rate_limit(authenticated_user) -> None:
    """Enforce the database-controlled rolling quota using the verified JWT."""
    user_id = getattr(authenticated_user, "user_id", None)
    token = getattr(authenticated_user, "access_token", None)
    if not isinstance(user_id, str) or not user_id.strip() or not isinstance(token, str) or not token:
        from backend.utils.performance import current_request_id

        _rate_limit_logger.error(
            "request_id=%s endpoint=%s rpc=%s failure_category=%s error_code=%s http_status=%s exception_class=%s",
            current_request_id(), "ai_rate_limited_endpoint", "consume_ai_rate_limit",
            "missing_verified_session", "none", "401", "RateLimitBackendError",
        )
        raise RateLimitBackendError("A verified user session is required for rate limiting.")
    try:
        from backend.db.client import get_user_supabase_client

        response = get_user_supabase_client(authenticated_user).rpc(
            "consume_ai_rate_limit"
        ).execute()
        data = response.data
        result = data[0] if isinstance(data, list) and data else data
        if not isinstance(result, dict) or not isinstance(result.get("allowed"), bool):
            _log_rate_limit_failure(ValueError("malformed RPC result"), "malformed_rpc_response")
            raise RateLimitBackendError("The rate-limit service returned an invalid response.")
        if not result["allowed"]:
            retry_after = max(1, int(result.get("retry_after_seconds", 1)))
            raise UserRateLimitError(
                f"Rate limit exceeded. Please wait {retry_after} seconds before sending another request.",
                retry_after_seconds=retry_after,
            )
    except UserRateLimitError:
        raise
    except Exception as exc:
        _log_rate_limit_failure(exc)
        raise RateLimitBackendError("The shared rate-limit service is unavailable.") from exc

def clear_user_rate_limits() -> None:
    """Deprecated test compatibility helper; database state is intentionally not reset."""
    return None
