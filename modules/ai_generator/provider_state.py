import logging
import os
import re
import threading
import time
from collections import deque
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
from dotenv import load_dotenv

from backend.utils.logger import logger
from backend.utils.performance import log_stage


load_dotenv()

_PROVIDER_USAGE = threading.local()

class ProviderQueueTimeoutError(TimeoutError):
    """Raised when a provider's local concurrency queue stays full too long."""

class ProviderCancelledError(RuntimeError):
    """Raised when an AI request is cancelled before or during provider dispatch."""

class OpenRouterHTTPError(RuntimeError):
    """HTTP failure with bounded, sanitized diagnostics for provider management."""

    def __init__(self, status_code, details=None, headers=None):
        self.status_code = status_code
        self.rate_limit_headers = _allowlisted_rate_headers(headers)
        self.details = _sanitize_openrouter_details(details)
        self.rate_limit_classification = _classify_openrouter_rate_limit(status_code, self.details)
        super().__init__(f"OpenRouter HTTP {status_code} ({self.rate_limit_classification})")

_OPENROUTER_RATE_HEADERS = frozenset({
    "retry-after", "x-ratelimit-limit", "x-ratelimit-remaining",
    "x-ratelimit-reset", "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests",
    "x-ratelimit-reset-requests", "x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens",
    "x-ratelimit-reset-tokens",
})

def _allowlisted_rate_headers(headers):
    normalized = _normalized_headers(headers or {})
    return {key: normalized[key][:128] for key in _OPENROUTER_RATE_HEADERS if key in normalized}

def _sanitize_openrouter_details(details):
    if not isinstance(details, dict):
        return {}
    error = details.get("error", details)
    if not isinstance(error, dict):
        return {}
    safe = {}
    for key in ("code", "type", "message"):
        value = error.get(key)
        if isinstance(value, (str, int, float)):
            text = str(value)
            text = re.sub(r"(?i)(bearer\s+|api[_ -]?key[=: ]+)[^\s,;]+", r"\1[redacted]", text)
            text = re.sub(r"\borg_[A-Za-z0-9_-]+\b", "[redacted organization]", text)
            text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[redacted email]", text)
            text = re.sub(r"(?<!\w)[A-Za-z0-9_-]{32,}(?!\w)", "[redacted token]", text)
            safe[key] = text[:240]
    return safe

def _classify_openrouter_rate_limit(status_code, details):
    if status_code != 429:
        return None
    text = " ".join(str(value) for value in details.values()).casefold()
    if any(term in text for term in ("insufficient_quota", "account quota", "spending limit", "credits exhausted", "billing_no_api_budget")):
        return "account_quota"
    if any(term in text for term in ("tokens per minute", "tokens_per_minute", "tpm", "token limit")):
        return "tpm_limit"
    if any(term in text for term in ("requests per minute", "requests_per_minute", "rpm")):
        return "rpm_limit"
    if any(term in text for term in ("concurrent", "parallel requests", "simultaneous")):
        return "concurrency_limit"
    return "rate_limit_unknown"

def _raise_openrouter_http_error(response):
    if getattr(response, "status_code", 200) < 400:
        return
    details = {}
    try:
        details = response.json()
    except Exception:
        pass
    raise OpenRouterHTTPError(response.status_code, details, getattr(response, "headers", None))

def get_last_provider_metrics() -> dict:
    """Return thread-local token and timing metrics from the most recent provider call."""
    return dict(getattr(_PROVIDER_USAGE, "last", {}) or {})

def _capture_provider_usage(response):
    """Keep token counts only; provider response content is never logged here."""
    if isinstance(response, dict):
        usage = response.get("usage_metadata") or response.get("usage")
        metadata = response.get("response_metadata")
    else:
        usage = getattr(response, "usage_metadata", None) or getattr(response, "usage", None)
        metadata = getattr(response, "response_metadata", None)
    if isinstance(metadata, dict):
        usage = usage or metadata.get("token_usage") or metadata.get("usage")
    if not isinstance(usage, dict):
        usage = {name: getattr(usage, name, None) for name in (
            "prompt_token_count", "candidates_token_count", "prompt_tokens",
            "completion_tokens", "input_tokens", "output_tokens",
        )}
    input_tokens = next((usage.get(name) for name in (
        "prompt_token_count", "prompt_tokens", "input_tokens",
    ) if isinstance(usage.get(name), int)), None)
    output_tokens = next((usage.get(name) for name in (
        "candidates_token_count", "completion_tokens", "output_tokens",
    ) if isinstance(usage.get(name), int)), None)
    recorded = getattr(_PROVIDER_USAGE, "last", {}).copy()
    if input_tokens is not None:
        recorded["input_tokens"] = input_tokens
    if output_tokens is not None:
        recorded["output_tokens"] = output_tokens
    _PROVIDER_USAGE.last = recorded

def _capture_finish_reason(reason):
    if reason is not None:
        recorded = getattr(_PROVIDER_USAGE, "last", {}).copy()
        recorded["finish_reason"] = str(getattr(reason, "name", reason))
        _PROVIDER_USAGE.last = recorded

class ProviderOutputTruncatedError(RuntimeError):
    """Raised when a provider reports stopping before completing its output."""

class PromptBudgetExceededError(ValueError):
    """Raised before dispatch when a prompt cannot fit the provider TPM budget."""

def _response_finish_reason(response):
    metadata = getattr(response, "response_metadata", None) or {}
    if isinstance(metadata, dict):
        reason = metadata.get("finish_reason") or metadata.get("stop_reason")
        if reason:
            return reason
    candidates = getattr(response, "candidates", None) or []
    return getattr(candidates[0], "finish_reason", None) if candidates else None

def _is_truncated_finish_reason(reason):
    if reason is None:
        return False
    normalized = str(getattr(reason, "name", reason)).casefold()
    return any(marker in normalized for marker in ("max_tokens", "length", "token_limit"))

def _provider_concurrency_limit(name: str) -> int:
    """Return per-provider concurrency limit, honoring AI_PROVIDER_MAX_CONCURRENCY if set."""
    configured = os.getenv("AI_PROVIDER_MAX_CONCURRENCY", "").strip()
    if configured:
        try:
            return max(1, min(int(configured), 10))
        except ValueError:
            pass
    return 1 if name == "Groq" else 2

_PROVIDER_LOCKS = {
    name: threading.BoundedSemaphore(_provider_concurrency_limit(name))
    for name in ("Gemini", "Groq", "OpenRouter", "Mistral")
}

_CIRCUIT_LOCK = threading.Lock()

_CIRCUITS: dict[str, tuple[int, float]] = {}

_PROVIDER_AVAILABILITY: dict[str, dict[str, object]] = {}

_PROVIDER_LATENCIES: dict[str, float] = {}

_USAGE_LOCK = threading.Lock()

_REQUEST_COUNTERS: dict[tuple[str, str], dict[str, int]] = {}

_TPM_WINDOWS: dict[str, deque[tuple[float, int]]] = {}

_CLIENTS_LOCK = threading.Lock()

_CLIENTS = deque(maxlen=64)

def _track_client(client):
    with _CLIENTS_LOCK:
        _CLIENTS.append(client)
    return client

def close_provider_clients():
    """Close cached SDK clients during backend shutdown when supported."""
    from .providers import _gemini_client, _groq_client, _mistral_client, _openrouter_client

    _gemini_client.cache_clear()
    _groq_client.cache_clear()
    _openrouter_client.cache_clear()
    _mistral_client.cache_clear()
    with _CLIENTS_LOCK:
        clients = list(reversed(_CLIENTS))
        _CLIENTS.clear()
    for client in clients:
        close = getattr(client, "close", None)
        if callable(close):
            try:
                close()
            except Exception as error:
                logger.warning("provider_client_close_failed client_type=%s error_type=%s",
                               type(client).__name__, type(error).__name__)

def _provider_timeout_seconds():
    """Backward-compatible shared response timeout accessor."""
    return _timeout_setting("AI_REQUEST_TIMEOUT_SECONDS", 30.0, 5.0, 120.0)

def _timeout_setting(name: str, default: float, minimum: float, maximum: float) -> float:
    try:
        return max(minimum, min(float(os.getenv(name, str(default))), maximum))
    except (TypeError, ValueError):
        return default

def _provider_timeouts(provider_name: str) -> dict[str, float]:
    """Resolve provider-specific phase timeouts with legacy shared fallbacks."""
    prefix = re.sub(r"[^A-Za-z0-9]+", "_", provider_name).upper()
    common_connect = _timeout_setting("AI_CONNECT_TIMEOUT_SECONDS", 5.0, 1.0, 120.0)
    common_read = _provider_timeout_seconds()
    connect = _timeout_setting(f"{prefix}_CONNECT_TIMEOUT_SECONDS", common_connect, 1.0, 120.0)
    read = _timeout_setting(f"{prefix}_READ_TIMEOUT_SECONDS", common_read, 5.0, 120.0)
    return {"connect": connect, "read": read, "write": read, "pool": connect}

def _provider_http_timeout(provider_name: str) -> httpx.Timeout:
    """Build the split timeout understood by the HTTPX-based provider clients."""
    return httpx.Timeout(**_provider_timeouts(provider_name))

def _provider_queue_timeout_seconds(provider_name: str, deadline_at: float | None = None) -> float:
    """Return a bounded provider-specific wait for local concurrency capacity."""
    prefix = re.sub(r"[^A-Za-z0-9]+", "_", provider_name).upper()
    default_wait = 20.0 if provider_name.casefold() == "groq" else 10.0
    common = _timeout_setting("AI_PROVIDER_QUEUE_TIMEOUT_SECONDS", default_wait, 0.05, 60.0)
    configured = _timeout_setting(f"{prefix}_PROVIDER_QUEUE_TIMEOUT_SECONDS", common, 0.05, 60.0)
    if deadline_at is None:
        return configured
    remaining = deadline_at - time.monotonic()
    return max(0.01, min(configured, remaining))

def _request_deadline_seconds() -> float:
    return _timeout_setting("AI_REQUEST_DEADLINE_SECONDS", 90.0, 5.0, 300.0)

def _estimate_input_tokens(text: str) -> int:
    """Use a conservative character estimate without adding tokenizer dependencies."""
    return (len(text) + 2) // 3

def _safe_error(error, api_key):
    message = str(error).strip() or error.__class__.__name__
    if api_key:
        message = message.replace(api_key, "[redacted]")
    # Provider exceptions can include account identifiers; keep those out of
    # API responses and logs while retaining the useful status and reason.
    message = re.sub(r"\borg_[A-Za-z0-9_-]+\b", "[redacted organization]", message)
    return f"{error.__class__.__name__}: {message}"

def _retry_delay(error):
    """Read an advertised retry delay, bounded for transient retry sleeps."""
    delay = _advertised_retry_delay(error, _max_retry_delay_seconds())
    if delay is not None:
        return delay
    status_code = _error_status_code(error)
    if status_code == 503 or "unavailable" in str(error).lower():
        return min(1.0, _max_retry_delay_seconds())
    return None

def _error_status_code(error):
    response = getattr(error, "response", None)
    status_code = getattr(error, "status_code", None) or getattr(response, "status_code", None)
    return status_code or getattr(error, "code", None)

def _advertised_retry_delay(error, maximum):
    """Read provider reset hints without applying the short transient retry cap."""
    status_code = _error_status_code(error)
    response = getattr(error, "response", None)
    headers = getattr(error, "rate_limit_headers", None) or _normalized_headers(getattr(response, "headers", {}) or {})
    candidates = (
        headers.get("retry-after"),
        headers.get("x-ratelimit-reset-tokens"),
        headers.get("x-ratelimit-reset-requests"),
    )
    for value in candidates:
        seconds = _parse_retry_time(value)
        if seconds is not None:
            return min(max(0.0, seconds), maximum)
    message = str(error)
    if status_code == 429 or "rate_limit_exceeded" in message.lower() or "resource_exhausted" in message.lower():
        match = re.search(
            r"(?:try again in|retry after|retry\s*delay|retryDelay)\s*[:=]?\s*['\"]?([0-9.]+\s*(?:ms|s|seconds?))",
            message,
            re.IGNORECASE,
        )
        if match:
            parsed = _parse_retry_time(match.group(1))
            return min(parsed, maximum) if parsed is not None else None
        match = re.search(r"try again in\s+([0-9.]+)s", message, re.IGNORECASE)
        return min(float(match.group(1)), maximum) if match else None
    return None

def _normalized_headers(headers):
    """Normalize provider header names without retaining unrelated header data."""
    return {str(key).casefold(): str(value).strip() for key, value in headers.items()}

def _parse_retry_time(value):
    """Parse Retry-After seconds/date and common provider reset duration forms."""
    if value is None:
        return None
    raw = str(value).strip()
    duration = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(ms|s|sec|seconds?|m|min|minutes?|h|hours?)?", raw, re.I)
    if duration:
        amount = float(duration.group(1))
        unit = (duration.group(2) or "s").casefold()
        multiplier = 0.001 if unit == "ms" else 60 if unit.startswith("m") else 3600 if unit.startswith("h") else 1
        return max(0.0, amount * multiplier)
    try:
        retry_at = parsedate_to_datetime(raw)
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None

def _rate_limit_cooldown_seconds(error):
    """Avoid another call until provider reset, or a bounded default if absent."""
    response = getattr(error, "response", None)
    headers = getattr(error, "rate_limit_headers", None) or _normalized_headers(getattr(response, "headers", {}) or {})
    for header in ("retry-after", "x-ratelimit-reset-tokens", "x-ratelimit-reset-requests"):
        seconds = _parse_retry_time(headers.get(header))
        if seconds is not None:
            return min(max(1.0, seconds), _max_rate_limit_cooldown_seconds())
    delay = _advertised_retry_delay(error, _max_rate_limit_cooldown_seconds())
    if delay is not None:
        return min(max(1.0, delay), _max_rate_limit_cooldown_seconds())
    return _default_rate_limit_cooldown_seconds()

def _daily_quota_cooldown_seconds(error):
    """Use provider reset hints, otherwise quarantine Gemini for one day."""
    delay = _advertised_retry_delay(error, 172800.0)
    if delay is not None:
        return min(max(1.0, delay), 172800.0)
    try:
        return max(3600.0, min(float(os.getenv("AI_DAILY_QUOTA_COOLDOWN_SECONDS", "86400")), 172800.0))
    except ValueError:
        return 86400.0

def _reset_at_iso(seconds: float) -> str:
    return datetime.fromtimestamp(time.time() + seconds, timezone.utc).isoformat()

def get_provider_availability() -> dict[str, dict[str, object]]:
    """Return the last known provider availability and estimated reset times."""
    with _CIRCUIT_LOCK:
        return {name: details.copy() for name, details in _PROVIDER_AVAILABILITY.items()}

def revalidate_provider(name: str, *, verification_succeeded: bool) -> None:
    """Clear a permanent provider quarantine after an operator's successful check."""
    if not verification_succeeded:
        raise ValueError("Provider quarantine requires successful configuration verification.")
    with _CIRCUIT_LOCK:
        _CIRCUITS.pop(name, None)
        _PROVIDER_AVAILABILITY[name] = {
            "status": "available",
            "reason": "configuration_revalidated",
            "reset_at": None,
            "reset_estimated": False,
            "verified": True,
            "last_success_at": datetime.now(timezone.utc).isoformat(),
        }

def _default_rate_limit_cooldown_seconds():
    try:
        return max(1.0, min(float(os.getenv("AI_RATE_LIMIT_COOLDOWN_SECONDS", "30")), 300.0))
    except ValueError:
        return 30.0

def _max_rate_limit_cooldown_seconds():
    try:
        return max(1.0, min(float(os.getenv("AI_MAX_RATE_LIMIT_COOLDOWN_SECONDS", "300")), 900.0))
    except ValueError:
        return 300.0

def _error_category(error):
    if isinstance(error, ProviderCancelledError):
        return "cancelled"
    if isinstance(error, ProviderQueueTimeoutError):
        return "queue_timeout"
    if isinstance(error, OpenRouterHTTPError):
        classified = {
            "account_quota": "account_quota",
            "tpm_limit": "tpm_rate_limit",
            "rpm_limit": "rpm_rate_limit",
            "concurrency_limit": "concurrency_limit",
            "rate_limit_unknown": "rate_limit",
        }.get(error.rate_limit_classification)
        if classified:
            return classified
    status = getattr(error, "status_code", None)
    response = getattr(error, "response", None)
    status = status or getattr(response, "status_code", None) or getattr(error, "code", None)
    message = str(error).casefold()
    if isinstance(error, OpenRouterHTTPError):
        message = f"{message} {' '.join(str(value) for value in error.details.values()).casefold()}"
    if response is not None and hasattr(response, "text"):
        try:
            message = f"{message} {str(response.text).casefold()}"
        except Exception:
            pass
    # HTTP status is authoritative here: provider error text can include
    # billing links even when the actual failure is a temporary rate limit.
    if status == 402:
        return "billing"
    daily_quota = (
        re.search(r"per[ _-]?day|daily|requests?\s*/\s*day|requests?\s+per\s+day|rpd", message)
        or re.search(r"generate_requests_per_day|requestsperday|quota.*exhausted.*day", message)
    )
    if daily_quota:
        return "daily_quota"
    if status == 429:
        if "concurrent" in message or "parallel" in message or "too many simultaneous" in message:
            return "concurrency_limit"
        if (
            "tokens per minute" in message
            or "tokens_per_minute" in message
            or "tpm" in message
            or "token limit" in message
            or '"type": "tokens"' in message
            or "'type': 'tokens'" in message
        ):
            return "tpm_rate_limit"
        if "requests per minute" in message or "requests_per_minute" in message or "rpm" in message:
            return "rpm_rate_limit"
        return "rate_limit"
    if isinstance(error, ProviderOutputTruncatedError):
        return "truncated_output"
    if isinstance(error, PromptBudgetExceededError):
        return "prompt_too_large"
    if isinstance(error, (ImportError, ModuleNotFoundError)):
        return "missing_dependency"
    if status == 404 or "model_not_found" in message or "model not found" in message or "model does not exist" in message:
        return "model_unavailable"
    if "billing_no_api_budget" in message or "insufficient credits" in message or "billing" in message:
        return "billing"
    if "insufficient_quota" in message or "account quota" in message or "key limit" in message or "spending limit" in message:
        return "account_quota"
    if status in {401, 403}:
        return "authentication"
    if status == 429 or "rate_limit" in message or "ratelimit" in message or "resource_exhausted" in message or "quota exceeded" in message:
        if "concurrent" in message or "parallel" in message or "too many simultaneous" in message:
            return "concurrency_limit"
        if "tokens per minute" in message or "tokens_per_minute" in message or "tpm" in message or "token limit" in message:
            return "tpm_rate_limit"
        if "requests per minute" in message or "requests_per_minute" in message or "rpm" in message:
            return "rpm_rate_limit"
        return "rate_limit"
    if "provider returned error" in message or "overloaded" in message or "upstream" in message or "capacity" in message:
        return "upstream_capacity"
    if status == 400:
        return "invalid_request"
    error_type = type(error).__name__.casefold()
    if "connecttimeout" in error_type or "connect timeout" in message:
        return "connection_timeout"
    if "readtimeout" in error_type or "read timeout" in message:
        return "read_timeout"
    if status == 504 or isinstance(error, (TimeoutError,)) or "deadline_exceeded" in message or "timed out" in message:
        return "timeout"
    if status in {500, 502, 503, 520, 522, 524, 529}:
        return "provider_unavailable"
    return "provider_error"

def _circuit_available(name):
    with _CIRCUIT_LOCK:
        failures, until = _CIRCUITS.get(name, (0, 0.0))
        return time.monotonic() >= until

def _record_provider_result(name, success, category=None, error=None, duration_ms=None):
    with _CIRCUIT_LOCK:
        failures, until = _CIRCUITS.get(name, (0, 0.0))
        if duration_ms is not None:
            previous = _PROVIDER_LATENCIES.get(name)
            _PROVIDER_LATENCIES[name] = duration_ms if previous is None else previous * 0.7 + duration_ms * 0.3
        if success:
            _CIRCUITS.pop(name, None)
            _PROVIDER_AVAILABILITY[name] = {
                "status": "available",
                "reason": "last_request_succeeded",
                "reset_at": None,
                "reset_estimated": False,
                "verified": True,
                "last_latency_ms": round(_PROVIDER_LATENCIES[name], 2),
                "last_success_at": datetime.now(timezone.utc).isoformat(),
            }
        elif category == "daily_quota":
            delay = _daily_quota_cooldown_seconds(error) if error is not None else 86400.0
            reset_at = _reset_at_iso(delay)
            _CIRCUITS[name] = (failures, time.monotonic() + delay)
            _PROVIDER_AVAILABILITY[name] = {
                "status": "unavailable",
                "reason": "daily_quota_exhausted",
                "reset_at": reset_at,
                "reset_estimated": _retry_delay(error) is None if error is not None else True,
            }
        elif category == "missing_dependency":
            _CIRCUITS[name] = (failures + 1, float("inf"))
            _PROVIDER_AVAILABILITY[name] = {
                "status": "unavailable",
                "reason": "dependency_missing",
                "reset_at": None,
                "reset_estimated": False,
            }
        elif category in {"billing", "account_quota"}:
            _CIRCUITS[name] = (failures + 1, float("inf"))
            _PROVIDER_AVAILABILITY[name] = {
                "status": "unavailable",
                "reason": "account_quota_exhausted" if category == "account_quota" else "billing_configuration_required",
                "error_code": "2314" if "2314" in str(error) else None,
                "user_message": (
                    f"{name} account quota is exhausted. Restore its API budget and explicitly revalidate the provider."
                    if category == "account_quota"
                    else f"{name} billing is not configured. Restore its API budget and explicitly revalidate the provider."
                ),
                "reset_at": None,
                "requires_revalidation": True,
            }
        elif category == "model_unavailable":
            _CIRCUITS[name] = (failures + 1, float("inf"))
            _PROVIDER_AVAILABILITY[name] = {
                "status": "unavailable",
                "reason": "configured_model_unavailable",
                "reset_at": None,
                "requires_revalidation": True,
            }
        elif category in {"rate_limit", "tpm_rate_limit", "rpm_rate_limit", "concurrency_limit"}:
            delay = _rate_limit_cooldown_seconds(error) if error is not None else _default_rate_limit_cooldown_seconds()
            _CIRCUITS[name] = (failures, time.monotonic() + delay)
            _PROVIDER_AVAILABILITY[name] = {
                "status": "unavailable",
                "reason": "rate_limit_exhausted",
                "rate_limit_category": category,
                "reset_at": _reset_at_iso(delay),
                "reset_estimated": _retry_delay(error) is None if error is not None else True,
            }
        elif category in {
            "authentication", "provider_unavailable", "upstream_capacity", "timeout",
            "connection_timeout", "read_timeout", "provider_error",
        }:
            failures += 1
            _CIRCUITS[name] = (failures, time.monotonic() + 30 if failures >= 3 else 0.0)

def _attempt_count(provider_name: str | None = None):
    provider_key = (
        f"{re.sub(r'[^A-Za-z0-9]+', '_', provider_name).upper()}_MAX_ATTEMPTS"
        if provider_name
        else "AI_PROVIDER_MAX_ATTEMPTS"
    )
    raw_value = os.getenv(provider_key)
    provider_override = raw_value is not None
    if raw_value is None and provider_key != "AI_PROVIDER_MAX_ATTEMPTS":
        raw_value = os.getenv("AI_PROVIDER_MAX_ATTEMPTS", "2")
    try:
        maximum = 3 if provider_override or (provider_name or "").casefold() != "gemini" else 2
        return max(1, min(int(raw_value or "2"), maximum))
    except ValueError:
        return 2

def _groq_output_budget(prompt, requested_tokens):
    """Keep the estimated Groq input plus output within its soft TPM budget."""
    try:
        token_budget = max(1, min(int(os.getenv("GROQ_TPM_BUDGET", "8000")), 100000))
    except ValueError:
        token_budget = 8000
    input_estimate = _estimate_input_tokens(prompt)
    available = token_budget - input_estimate
    if available < 128:
        raise PromptBudgetExceededError(
            f"Estimated Groq prompt usage ({input_estimate} tokens) leaves insufficient "
            f"room under the configured {token_budget} TPM budget."
        )
    return min(max(1, int(requested_tokens)), available)

def _reserve_provider_tokens(name: str, model: str, estimated_tokens: int) -> None:
    """Track per-provider/per-model counters and enforce shared 60s TPM window for Groq."""
    now = time.monotonic()
    with _USAGE_LOCK:
        key = (name, model)
        counter = _REQUEST_COUNTERS.setdefault(
            key, {"requests": 0, "input_tokens": 0, "output_tokens": 0, "rate_limit_hits": 0}
        )
        counter["requests"] += 1
        counter["input_tokens"] += max(0, estimated_tokens)

        budget_env = f"{name.upper()}_TPM_BUDGET"
        raw_budget = os.getenv(budget_env, "").strip()
        if not raw_budget:
            return
        try:
            tpm_budget = max(1, min(int(raw_budget), 1000000))
        except ValueError:
            return
        window = _TPM_WINDOWS.setdefault(name, deque())
        while window and now - window[0][0] >= 60.0:
            window.popleft()
        used = sum(tokens for _, tokens in window)
        if used + estimated_tokens > tpm_budget and used > 0:
            raise PromptBudgetExceededError(
                f"Shared {name} TPM window ({used}/{tpm_budget}) cannot fit {estimated_tokens} estimated tokens."
            )
        window.append((now, estimated_tokens))

def _record_usage_metrics(name: str, model: str, input_tokens: int | None, output_tokens: int | None, rate_limited: bool = False) -> None:
    with _USAGE_LOCK:
        counter = _REQUEST_COUNTERS.setdefault(
            (name, model), {"requests": 0, "input_tokens": 0, "output_tokens": 0, "rate_limit_hits": 0}
        )
        if isinstance(output_tokens, int):
            counter["output_tokens"] += output_tokens
        if rate_limited:
            counter["rate_limit_hits"] += 1

def get_provider_metrics() -> dict[str, dict[str, int]]:
    """Return per-provider/per-model request and token counters."""
    with _USAGE_LOCK:
        return {f"{prov}:{mod}": dict(stats) for (prov, mod), stats in _REQUEST_COUNTERS.items()}

def clear_provider_metrics() -> None:
    """Reset shared provider request counters and TPM windows (for tests)."""
    with _USAGE_LOCK:
        _REQUEST_COUNTERS.clear()
        _TPM_WINDOWS.clear()

def _acquire_provider_lock(
    lock,
    provider_name: str,
    deadline_at: float | None = None,
    cancel_event: threading.Event | None = None,
):
    """Acquire a provider slot with a bounded wait and return elapsed queue time."""
    if cancel_event is not None and cancel_event.is_set():
        raise ProviderCancelledError(f"{provider_name} request was cancelled.")
    wait_started = time.perf_counter()
    timeout = _provider_queue_timeout_seconds(provider_name, deadline_at=deadline_at)
    acquired = lock.acquire(timeout=timeout)
    elapsed_ms = (time.perf_counter() - wait_started) * 1000
    if not acquired:
        error = ProviderQueueTimeoutError(
            f"{provider_name} concurrency queue timed out after {elapsed_ms:.2f} ms."
        )
        error.wait_ms = elapsed_ms
        raise error
    if cancel_event is not None and cancel_event.is_set():
        lock.release()
        raise ProviderCancelledError(f"{provider_name} request was cancelled.")
    return elapsed_ms

def _log_provider_skip(provider_name: str, model: str, reason: str, fallback_count: int) -> None:
    """Record an unavailable configured provider without affecting breaker state."""
    log_stage(
        "provider_skipped",
        0.0,
        success=False,
        provider=provider_name,
        model=model,
        failure_category=reason,
        fallback_count=fallback_count,
    )

def _max_retry_delay_seconds():
    try:
        return max(0.0, min(float(os.getenv("AI_MAX_RETRY_DELAY_SECONDS", "2")), 10.0))
    except ValueError:
        return 2.0

def _earliest_reset_hint(provider_names: list[str]) -> str | None:
    """Return the earliest known reset_at ISO timestamp across unavailable providers."""
    with _CIRCUIT_LOCK:
        resets = [
            str(_PROVIDER_AVAILABILITY[name]["reset_at"])
            for name in provider_names
            if _PROVIDER_AVAILABILITY.get(name, {}).get("reset_at")
        ]
    return min(resets) if resets else None
