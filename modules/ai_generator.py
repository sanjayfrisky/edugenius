import json
import logging
import os
import re
import time
import random
import uuid
import threading
from functools import lru_cache
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from collections import deque
import httpx

from dotenv import load_dotenv
from backend.utils.performance import log_stage, measure_stage
from backend.utils.logger import logger


load_dotenv()
_PROVIDER_USAGE = threading.local()


class ProviderQueueTimeoutError(TimeoutError):
    """Raised when a provider's local concurrency queue stays full too long."""


class ProviderCancelledError(RuntimeError):
    """Raised when an AI request is cancelled before or during provider dispatch."""


class _GeminiPhaseTimeoutClient(httpx.Client):
    """Preserve connect/read timeout phases despite Gemini's scalar request timeout."""

    def __init__(self, timeout: httpx.Timeout, **kwargs):
        self._phase_timeout = timeout
        super().__init__(timeout=timeout, **kwargs)

    def build_request(self, *args, **kwargs):
        # google-genai passes one scalar HttpOptions timeout on every request.
        if kwargs.get("timeout") is not None:
            kwargs["timeout"] = self._phase_timeout
        return super().build_request(*args, **kwargs)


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


def _generate_with_gemini(prompt, max_tokens, api_key, model):
    client = _gemini_client(api_key)
    from google.genai import types
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(max_output_tokens=max_tokens),
    )
    _capture_provider_usage(response)
    finish_reason = _response_finish_reason(response)
    _capture_finish_reason(finish_reason)
    if _is_truncated_finish_reason(finish_reason):
        raise ProviderOutputTruncatedError("Gemini stopped at its output token limit.")
    return response.text


def _generate_with_groq(prompt, max_tokens, api_key, model):
    client = _groq_client(api_key)
    request = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_completion_tokens": max_tokens,
    }
    if "gpt-oss" in (model or "").casefold():
        request["reasoning_effort"] = "low"
    try:
        response = client.chat.completions.create(**request)
    except TypeError as exc:
        if "reasoning_effort" in str(exc) and "reasoning_effort" in request:
            request.pop("reasoning_effort", None)
        if "max_completion_tokens" in str(exc):
            request["max_tokens"] = request.pop("max_completion_tokens")
        elif "reasoning_effort" not in str(exc):
            raise
        response = client.chat.completions.create(**request)
    _capture_provider_usage(response)
    choice = response.choices[0]
    finish_reason = getattr(choice, "finish_reason", None)
    _capture_finish_reason(finish_reason)
    if _is_truncated_finish_reason(finish_reason):
        raise ProviderOutputTruncatedError("Groq stopped at its output token limit.")
    return choice.message.content



def _generate_with_mistral(prompt, max_tokens, api_key, model):
    client = _mistral_client(model, api_key, max_tokens)

    response = client.invoke(prompt)
    _capture_provider_usage(response)
    finish_reason = _response_finish_reason(response)
    _capture_finish_reason(finish_reason)
    if _is_truncated_finish_reason(finish_reason):
        raise ProviderOutputTruncatedError("Mistral stopped at its output token limit.")
    return response.content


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


def _stream_with_gemini(prompt, max_tokens, api_key, model):
    client = _gemini_client(api_key)
    from google.genai import types
    response_stream = client.models.generate_content_stream(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(max_output_tokens=max_tokens),
    )
    for chunk in response_stream:
        _capture_provider_usage(chunk)
        _capture_finish_reason(_response_finish_reason(chunk))
        text = getattr(chunk, "text", None)
        if text:
            yield text


def _stream_with_groq(prompt, max_tokens, api_key, model):
    client = _groq_client(api_key)
    request = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_completion_tokens": max_tokens,
        "stream": True,
    }
    try:
        stream = client.chat.completions.create(**request)
    except TypeError as exc:
        if "max_completion_tokens" not in str(exc):
            raise
        request["max_tokens"] = request.pop("max_completion_tokens")
        stream = client.chat.completions.create(**request)
    for chunk in stream:
        _capture_provider_usage(chunk)
        choices = getattr(chunk, "choices", None) or []
        if not choices:
            continue
        _capture_finish_reason(getattr(choices[0], "finish_reason", None))
        text = getattr(getattr(choices[0], "delta", None), "content", None)
        if text:
            yield text


def _stream_with_mistral(prompt, max_tokens, api_key, model):
    llm = _mistral_client(model, api_key, max_tokens)
    for chunk in llm.stream(prompt):
        _capture_provider_usage(chunk)
        _capture_finish_reason(_response_finish_reason(chunk))
        content = getattr(chunk, "content", "")
        if isinstance(content, str) and content:
            yield content
        elif isinstance(content, list):
            for block in content:
                text = block.get("text") if isinstance(block, dict) else None
                if text:
                    yield text



def _generate_with_openrouter(prompt, max_tokens, api_key, model):
    client = _openrouter_client(api_key)
    response = client.post(
        "/chat/completions",
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
        },
    )
    _raise_openrouter_http_error(response)
    payload = response.json()
    _capture_provider_usage(payload)
    choices = payload.get("choices") or []
    if not choices:
        raise ValueError("OpenRouter returned no completion choices.")
    choice = choices[0]
    finish_reason = choice.get("finish_reason")
    _capture_finish_reason(finish_reason)
    if _is_truncated_finish_reason(finish_reason):
        raise ProviderOutputTruncatedError("OpenRouter stopped at its output token limit.")
    message = choice.get("message") or {}
    return message.get("content")


def _stream_with_openrouter(prompt, max_tokens, api_key, model):
    client = _openrouter_client(api_key)
    with client.stream(
        "POST",
        "/chat/completions",
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "stream": True,
        },
    ) as response:
        _raise_openrouter_http_error(response)
        for raw_line in response.iter_lines():
            if not raw_line:
                continue
            line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                chunk = json.loads(data_str)
            except ValueError:
                continue
            _capture_provider_usage(chunk)
            choices = chunk.get("choices") or []
            if not choices:
                continue
            _capture_finish_reason(choices[0].get("finish_reason"))
            delta = choices[0].get("delta") or {}
            text = delta.get("content")
            if text:
                yield text


_PROVIDERS = (
    {
        "name": "Gemini",
        "key_env": "GEMINI_API_KEY",
        "model_env": "GEMINI_MODEL",
        "default_model": "gemini-3.8-flash",
        "generate": _generate_with_gemini,
        "stream": _stream_with_gemini,
    },
    {
        "name": "Groq",
        "key_env": "GROQ_API_KEY",
        "model_env": "GROQ_MODEL",
        "default_model": "openai/gpt-oss-120b",
        "generate": _generate_with_groq,
        "stream": _stream_with_groq,
    },
    {
        "name": "OpenRouter",
        "key_env": "OPENROUTER_API_KEY",
        "model_env": "OPENROUTER_MODEL",
        "default_model": "nvidia/nemotron-3-super-120b-a12b:free",
        "generate": _generate_with_openrouter,
        "stream": _stream_with_openrouter,
    },
)

_OPTIONAL_PROVIDERS = (
    {
        "name": "Mistral",
        "key_env": "MISTRAL_API_KEY",
        "model_env": "MISTRAL_MODEL",
        "default_model": "mistral-small-latest",
        "generate": _generate_with_mistral,
        "stream": _stream_with_mistral,
    },
)


@lru_cache(maxsize=12)
def _gemini_client(api_key):
    from google import genai
    from google.genai import types
    return _track_client(genai.Client(api_key=api_key, http_options=_gemini_http_options(types)))


@lru_cache(maxsize=12)
def _groq_client(api_key):
    from groq import Groq
    timeout = _provider_http_timeout("Groq")
    return _track_client(Groq(api_key=api_key, timeout=timeout, max_retries=0))


@lru_cache(maxsize=12)
def _openrouter_client(api_key):
    import httpx
    base_url = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
    return _track_client(
        httpx.Client(
            base_url=base_url,
            timeout=_provider_http_timeout("OpenRouter"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "X-Title": "EduGenius AI",
            },
        )
    )


@lru_cache(maxsize=24)
def _mistral_client(model, api_key, max_tokens):
    from langchain_mistralai import ChatMistralAI
    return _track_client(ChatMistralAI(model=model, api_key=api_key, max_tokens=max_tokens,
                                       temperature=0.3, max_retries=0,
                                       timeout=int(_provider_timeouts("Mistral")["read"])))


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
_CLIENTS_LOCK = threading.Lock()
_CLIENTS = deque(maxlen=64)


def _track_client(client):
    with _CLIENTS_LOCK:
        _CLIENTS.append(client)
    return client


def close_provider_clients():
    """Close cached SDK clients during backend shutdown when supported."""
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


def _gemini_http_options(types):
    """Apply distinct HTTPX connect/read timeouts and disable hidden SDK retries."""
    timeout_values = _provider_timeouts("Gemini")
    phase_timeout = httpx.Timeout(**timeout_values)
    options = {"timeout": int(timeout_values["read"] * 1000)}
    try:
        options["httpx_client"] = _track_client(_GeminiPhaseTimeoutClient(phase_timeout))
    except Exception as exc:
        # Keep the SDK's regular client fallback if a custom client cannot initialize.
        logger.warning("gemini_split_timeout_client_unavailable error_type=%s", type(exc).__name__)
    return types.HttpOptions(
        **options,
        retry_options=types.HttpRetryOptions(attempts=1),
    )


def _ordered_providers(order: str | None = None):
    """Order configured providers with fixed default priority: Gemini -> Groq -> OpenRouter."""
    configured = order or os.getenv("AI_PROVIDER_ORDER", "Gemini,Groq,OpenRouter")
    names = [name.strip().casefold() for name in configured.split(",") if name.strip()]
    all_providers = (*_OPTIONAL_PROVIDERS, *_PROVIDERS)
    by_name = {provider["name"].casefold(): provider for provider in all_providers}
    preferred = [by_name[name] for name in names if name in by_name]
    seen = {provider["name"] for provider in preferred}
    preferred.extend(provider for provider in _PROVIDERS if provider["name"] not in seen)
    return tuple(preferred)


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
    daily_quota = (
        re.search(r"per[ _-]?day|daily|requests?\s*/\s*day|requests?\s+per\s+day|rpd", message)
        or re.search(r"generate_requests_per_day|requestsperday|quota.*exhausted.*day", message)
    )
    if daily_quota:
        return "daily_quota"
    if isinstance(error, ProviderOutputTruncatedError):
        return "truncated_output"
    if isinstance(error, PromptBudgetExceededError):
        return "prompt_too_large"
    if isinstance(error, (ImportError, ModuleNotFoundError)):
        return "missing_dependency"
    if status == 404 or "model_not_found" in message or "model not found" in message or "model does not exist" in message:
        return "model_unavailable"
    if status in {402} or "billing_no_api_budget" in message or "insufficient credits" in message or "billing" in message:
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


def _run_provider(
    provider,
    prompt,
    max_tokens,
    api_key,
    model,
    request_id,
    fallback_count,
    agent_name,
    fallback_duration_ms=0.0,
    fallback_started_at=None,
    deadline_at=None,
    cancel_event=None,
):
    name = provider["name"]
    provider_sequence_started = time.perf_counter()
    attempts = _attempt_count(name)
    last_error = None
    retry_duration_ms = 0.0
    for attempt in range(attempts):
        if cancel_event is not None and cancel_event.is_set():
            return None, ProviderCancelledError(f"{name} request was cancelled.")
        if deadline_at is not None and time.monotonic() >= deadline_at:
            return None, TimeoutError(f"{name} skipped because the overall request deadline elapsed.")
        started = time.perf_counter()
        category = "success"
        queue_wait_ms = 0.0
        attempt_ms = 0.0
        try:
            provider_max_tokens = (
                _groq_output_budget(prompt, max_tokens) if name.casefold() == "groq" else max_tokens
            )
            _reserve_provider_tokens(name, model, _estimate_input_tokens(prompt))
            _PROVIDER_USAGE.last = {}
            lock = _PROVIDER_LOCKS.setdefault(name, threading.BoundedSemaphore(_provider_concurrency_limit(name)))
            queue_wait_ms = _acquire_provider_lock(
                lock, name, deadline_at=deadline_at, cancel_event=cancel_event
            )
            try:
                attempt_started = time.perf_counter()
                try:
                    result = provider["generate"](prompt, provider_max_tokens, api_key, model)
                finally:
                    attempt_ms = (time.perf_counter() - attempt_started) * 1000
            finally:
                lock.release()
            if not isinstance(result, str) or not result.strip():
                raise ValueError("The provider returned an empty response.")
            _record_provider_result(name, True, duration_ms=attempt_ms)
            usage = getattr(_PROVIDER_USAGE, "last", {})
            completed_fallback_ms = (
                fallback_duration_ms + (time.perf_counter() - provider_sequence_started) * 1000
                if fallback_count else 0.0
            )
            _record_usage_metrics(name, model, usage.get("input_tokens"), usage.get("output_tokens"))
            _PROVIDER_USAGE.last = {
                **usage,
                "queue_wait_ms": round(queue_wait_ms, 2),
                "retry_duration_ms": round(retry_duration_ms, 2),
                "fallback_duration_ms": round(completed_fallback_ms, 2),
                "retry_count": attempt,
                "fallback_count": fallback_count,
            }
            log_stage(
                "provider_attempt",
                attempt_ms,
                success=True,
                provider=name,
                model=model,
                queue_wait_ms=queue_wait_ms,
                retry_duration_ms=retry_duration_ms,
                fallback_duration_ms=completed_fallback_ms if fallback_count else None,
                retry_count=attempt,
                fallback_count=fallback_count,
                provider_response_duration_ms=attempt_ms,
                provider_connection_duration_ms=attempt_ms if category == "connection_timeout" else None,
                fallback_started_at=fallback_started_at,
                fallback_completed_at=datetime.now(timezone.utc).isoformat() if fallback_count else None,
                final_successful_provider=name,
                input_tokens=usage.get("input_tokens"),
                output_tokens=usage.get("output_tokens"),
                estimated_input_tokens=_estimate_input_tokens(prompt),
                agent_name=agent_name,
                finish_reason=usage.get("finish_reason"),
            )
            logger.info(
                "llm_request request_id=%s provider=%s model=%s agent=%s duration_ms=%.2f queue_wait_ms=%.2f retry_duration_ms=%.2f fallback_duration_ms=%.2f input_tokens_actual=%s output_tokens_actual=%s input_tokens_est=%d output_token_limit=%d retry_count=%d fallback_count=%d finish_reason=%s status=success error_category=none",
                request_id, name, model, agent_name, (time.perf_counter() - started) * 1000,
                queue_wait_ms, retry_duration_ms, completed_fallback_ms,
                usage.get("input_tokens"), usage.get("output_tokens"),
                _estimate_input_tokens(prompt), max_tokens, attempt, fallback_count,
                usage.get("finish_reason"),
            )
            return result.strip(), None
        except Exception as error:
            last_error = error
            category = _error_category(error)
            if category == "queue_timeout":
                queue_wait_ms = getattr(error, "wait_ms", 0.0)
            attempt_total_ms = (time.perf_counter() - started) * 1000
            if category in {"cancelled", "queue_timeout"}:
                if category == "cancelled":
                    return None, error
            else:
                _record_provider_result(name, False, category, error, attempt_ms or attempt_total_ms)
            _record_usage_metrics(
                name, model, None, None,
                rate_limited=category in {
                    "rate_limit", "tpm_rate_limit", "rpm_rate_limit", "concurrency_limit",
                    "daily_quota", "account_quota",
                },
            )
            retryable = category in {
                "timeout", "connection_timeout", "read_timeout", "provider_unavailable", "upstream_capacity"
            }
            response = getattr(error, "response", None)
            http_status = getattr(error, "status_code", None) or getattr(response, "status_code", None)
            cooldown = (
                _rate_limit_cooldown_seconds(error)
                if category in {"rate_limit", "tpm_rate_limit", "rpm_rate_limit", "concurrency_limit"}
                else _daily_quota_cooldown_seconds(error) if category == "daily_quota" else None
            )
            log_stage(
                "provider_attempt",
                attempt_ms,
                success=False,
                provider=name,
                model=model,
                queue_wait_ms=queue_wait_ms,
                retry_duration_ms=retry_duration_ms,
                retry_count=attempt,
                fallback_count=fallback_count,
                finish_reason=getattr(_PROVIDER_USAGE, "last", {}).get("finish_reason"),
                failure_category=category,
                http_status=http_status,
                provider_response_duration_ms=attempt_ms if category != "queue_timeout" else 0.0,
                provider_connection_duration_ms=attempt_ms if category == "connection_timeout" else None,
                queue_timeout=category == "queue_timeout",
                cooldown_duration_ms=cooldown * 1000 if cooldown is not None else None,
                fallback_started_at=fallback_started_at,
                estimated_input_tokens=_estimate_input_tokens(prompt),
                agent_name=agent_name,
                metrics={"rate_limit_event": category in {
                    "rate_limit", "tpm_rate_limit", "rpm_rate_limit", "concurrency_limit", "daily_quota"
                }},
            )
            logger.warning(
                "llm_request request_id=%s provider=%s model=%s agent=%s duration_ms=%.2f queue_wait_ms=%.2f input_tokens_est=%d retry_count=%d fallback_count=%d status=failure error_category=%s http_status=%s cooldown_seconds=%s reset_at=%s finish_reason=%s error_type=%s",
                request_id, name, model, agent_name, attempt_total_ms, queue_wait_ms,
                _estimate_input_tokens(prompt), attempt, fallback_count, category, http_status,
                cooldown,
                _PROVIDER_AVAILABILITY.get(name, {}).get("reset_at"),
                getattr(_PROVIDER_USAGE, "last", {}).get("finish_reason"),
                type(error).__name__,
            )
            if not retryable or attempt + 1 >= attempts:
                break
            sleep_seconds = min(0.25 * (2 ** attempt) + random.uniform(0, 0.2), _max_retry_delay_seconds())
            if deadline_at is not None:
                remaining = deadline_at - time.monotonic()
                if remaining <= 0.05:
                    break
                sleep_seconds = min(sleep_seconds, remaining * 0.5)
            retry_duration_ms += attempt_total_ms + (sleep_seconds * 1000)
            if cancel_event is not None:
                if cancel_event.wait(timeout=sleep_seconds):
                    return None, ProviderCancelledError(f"{name} request was cancelled.")
            else:
                time.sleep(sleep_seconds)
    return None, last_error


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


def generate_ai_response(
    prompt,
    max_tokens=2000,
    provider_order=None,
    agent_name="unknown",
    deadline_seconds: float | None = None,
    cancel_event: threading.Event | None = None,
):
    """Generate a response with the first configured provider that succeeds.

    Returns (response_text, error_message, provider_name). The provider name is
    None when no provider succeeds.
    """
    failures = []
    attempted_providers: list[str] = []
    configured_count = 0
    request_id = str(uuid.uuid4())
    fallback_started = None
    fallback_started_at = None
    effective_deadline = (
        time.monotonic() + (deadline_seconds if deadline_seconds is not None else _request_deadline_seconds())
    )

    for provider in _ordered_providers(provider_order):
        if cancel_event is not None and cancel_event.is_set():
            return None, "Generation was stopped.", None
        if time.monotonic() >= effective_deadline:
            failures.append(f"{provider['name']}: skipped (request deadline elapsed)")
            break

        api_key = os.getenv(provider["key_env"], "").strip()
        if not api_key:
            skipped_model = os.getenv(provider["model_env"], provider["default_model"]).strip() or provider["default_model"]
            _log_provider_skip(provider["name"], skipped_model, "missing_credentials", len(failures))
            continue

        configured_count += 1
        attempted_providers.append(provider["name"])
        model = os.getenv(provider["model_env"], provider["default_model"]).strip()
        if not model:
            model = provider["default_model"]
        if not _circuit_available(provider["name"]):
            state = _PROVIDER_AVAILABILITY.get(provider["name"], {})
            reason = state.get("reason", "circuit_open")
            _log_provider_skip(provider["name"], model, reason, len(failures))
            reset_at = state.get("reset_at")
            reset_text = f"; reset_at={reset_at}" if reset_at else ""
            status_message = state.get("user_message")
            detail = f"; {status_message}" if status_message else ""
            failures.append(f"{provider['name']}: unavailable ({reason}{reset_text}{detail})")
            continue
        if failures and fallback_started is None:
            fallback_started = time.perf_counter()
            fallback_started_at = datetime.now(timezone.utc).isoformat()
        fallback_duration_ms = (time.perf_counter() - fallback_started) * 1000 if fallback_started else 0.0
        result, error = _run_provider(
            provider, prompt, max_tokens, api_key, model, request_id, len(failures), agent_name,
            fallback_duration_ms, fallback_started_at,
            deadline_at=effective_deadline, cancel_event=cancel_event,
        )
        if error is None:
            return result, None, provider["name"]
        else:
            if isinstance(error, ProviderCancelledError):
                return None, "Generation was stopped.", None
            if fallback_started is None:
                fallback_started = time.perf_counter()
                fallback_started_at = datetime.now(timezone.utc).isoformat()
            availability = _PROVIDER_AVAILABILITY.get(provider["name"], {})
            reset_at = availability.get("reset_at")
            if availability.get("status") == "unavailable":
                state_message = availability.get("user_message")
                reset_text = f" until {reset_at}" if reset_at else ""
                detail = f"; {state_message}" if state_message else ""
                failures.append(
                    f"{provider['name']} [{availability.get('reason')}{reset_text}{detail}]: "
                    f"{_safe_error(error, api_key)}"
                )
                continue
            failures.append(
                f"{provider['name']} [{_error_category(error)}]: {_safe_error(error, api_key)}"
            )

    if configured_count == 0:
        return (
            None,
            "No AI provider API keys are configured. Add GEMINI_API_KEY, "
            "GROQ_API_KEY, or OPENROUTER_API_KEY to your .env file.",
            None,
        )

    earliest_reset = _earliest_reset_hint(attempted_providers)
    reset_line = f"\nEarliest provider reset: {earliest_reset}" if earliest_reset else ""
    details = "\n".join(f"- {failure}" for failure in failures)
    return (
        None,
        "All configured AI providers failed. Check the provider keys and "
        f"model settings, then try again.{reset_line}\n" + details,
        None,
    )


def generate_ai_response_stream(
    prompt,
    max_tokens=2000,
    provider_order=None,
    agent_name="unknown",
    deadline_seconds: float | None = None,
    cancel_event: threading.Event | None = None,
):
    """Yield provider, text delta, done, or safe error events for one answer.

    Provider fallback is allowed until the first text delta. Once text is sent,
    switching providers could duplicate or contradict visible answer content.
    """
    failures = []
    configured_count = 0
    request_id = str(uuid.uuid4())
    fallback_started = None
    fallback_started_at = None
    effective_deadline = (
        time.monotonic() + (deadline_seconds if deadline_seconds is not None else _request_deadline_seconds())
    )

    for provider in _ordered_providers(provider_order):
        if cancel_event is not None and cancel_event.is_set():
            yield {"type": "error", "error": "Generation was stopped."}
            return
        if time.monotonic() >= effective_deadline:
            break
        api_key = os.getenv(provider["key_env"], "").strip()
        if not api_key:
            skipped_model = os.getenv(provider["model_env"], provider["default_model"]).strip() or provider["default_model"]
            _log_provider_skip(provider["name"], skipped_model, "missing_credentials", len(failures))
            continue
        configured_count += 1
        model = os.getenv(provider["model_env"], provider["default_model"]).strip()
        if not model:
            model = provider["default_model"]

        if not _circuit_available(provider["name"]):
            state = _PROVIDER_AVAILABILITY.get(provider["name"], {})
            _log_provider_skip(provider["name"], model, state.get("reason", "circuit_open"), len(failures))
            reset_text = f"; reset_at={state['reset_at']}" if state.get("reset_at") else ""
            failures.append(
                f"{provider['name']}: unavailable ({state.get('reason', 'circuit_open')}{reset_text})"
            )
            continue
        if failures and fallback_started is None:
            fallback_started = time.perf_counter()
            fallback_started_at = datetime.now(timezone.utc).isoformat()
        retry_duration_ms = 0.0
        fallback_duration_ms = (time.perf_counter() - fallback_started) * 1000 if fallback_started else 0.0
        attempt_limit = _attempt_count(provider["name"])
        for attempt in range(attempt_limit):
            if cancel_event is not None and cancel_event.is_set():
                yield {"type": "error", "error": "Generation was stopped."}
                return
            has_output = False
            started = time.perf_counter()
            queue_wait_ms = 0.0
            provider_started = None
            attempt_ms = 0.0
            try:
                _PROVIDER_USAGE.last = {}
                stream_max_tokens = (
                    _groq_output_budget(prompt, max_tokens)
                    if provider["name"].casefold() == "groq" else max_tokens
                )
                _reserve_provider_tokens(provider["name"], model, _estimate_input_tokens(prompt))
                lock = _PROVIDER_LOCKS.setdefault(
                    provider["name"],
                    threading.BoundedSemaphore(_provider_concurrency_limit(provider["name"])),
                )
                queue_wait_ms = _acquire_provider_lock(
                    lock, provider["name"], deadline_at=effective_deadline, cancel_event=cancel_event
                )
                provider_started = time.perf_counter()
                try:
                    chunks = provider["stream"](prompt, stream_max_tokens, api_key, model)
                    for text in chunks:
                        if not isinstance(text, str) or not text:
                            continue
                        if not has_output:
                            has_output = True
                            log_stage(
                                "provider_first_token_latency",
                                (time.perf_counter() - provider_started) * 1000,
                                provider=provider["name"],
                                model=model,
                                agent_name=agent_name,
                                estimated_input_tokens=_estimate_input_tokens(prompt),
                            )
                            yield {"type": "provider", "provider": provider["name"]}
                        yield {"type": "delta", "content": text}
                finally:
                    attempt_ms = (time.perf_counter() - provider_started) * 1000
                    lock.release()
                if not has_output:
                    raise ValueError("The provider returned an empty response.")
                finish_reason = getattr(_PROVIDER_USAGE, "last", {}).get("finish_reason")
                if _is_truncated_finish_reason(finish_reason):
                    raise ProviderOutputTruncatedError("Provider stream stopped at its output token limit.")
                _record_provider_result(
                    provider["name"], True,
                    duration_ms=attempt_ms,
                )
                usage = getattr(_PROVIDER_USAGE, "last", {})
                completed_fallback_ms = (
                    fallback_duration_ms + retry_duration_ms + queue_wait_ms + attempt_ms
                    if failures else 0.0
                )
                _PROVIDER_USAGE.last = {
                    **usage,
                    "queue_wait_ms": round(queue_wait_ms, 2),
                    "retry_duration_ms": round(retry_duration_ms, 2),
                    "fallback_duration_ms": round(completed_fallback_ms, 2),
                    "retry_count": attempt,
                    "fallback_count": len(failures),
                }
                log_stage(
                    "provider_attempt",
                    attempt_ms,
                    provider=provider["name"],
                    model=model,
                    agent_name=agent_name,
                    retry_count=attempt,
                    fallback_count=len(failures),
                    queue_wait_ms=queue_wait_ms,
                    retry_duration_ms=retry_duration_ms,
                    fallback_duration_ms=completed_fallback_ms if failures else None,
                    provider_response_duration_ms=attempt_ms,
                    provider_connection_duration_ms=None,
                    fallback_started_at=fallback_started_at,
                    fallback_completed_at=datetime.now(timezone.utc).isoformat() if failures else None,
                    final_successful_provider=provider["name"],
                    input_tokens=usage.get("input_tokens"),
                    output_tokens=usage.get("output_tokens"),
                    estimated_input_tokens=_estimate_input_tokens(prompt),
                    finish_reason=finish_reason,
                )
                logger.info(
                    "llm_stream request_id=%s provider=%s model=%s agent=%s duration_ms=%.2f queue_wait_ms=%.2f retry_duration_ms=%.2f fallback_duration_ms=%.2f input_tokens_actual=%s output_tokens_actual=%s input_tokens_est=%d output_token_limit=%d retry_count=%d fallback_count=%d finish_reason=%s status=success error_category=none",
                    request_id, provider["name"], model, agent_name,
                    (time.perf_counter() - started) * 1000, queue_wait_ms, retry_duration_ms, completed_fallback_ms,
                    usage.get("input_tokens"), usage.get("output_tokens"), _estimate_input_tokens(prompt),
                    max_tokens, attempt, len(failures), usage.get("finish_reason"),
                )
                yield {"type": "done"}
                return
            except Exception as error:
                category = _error_category(error)
                if category == "queue_timeout":
                    queue_wait_ms = getattr(error, "wait_ms", 0.0)
                elif provider_started is not None:
                    attempt_ms = (time.perf_counter() - provider_started) * 1000
                attempt_total_ms = (time.perf_counter() - started) * 1000
                if category != "queue_timeout":
                    _record_provider_result(provider["name"], False, category, error, attempt_ms or attempt_total_ms)
                response = getattr(error, "response", None)
                http_status = getattr(error, "status_code", None) or getattr(response, "status_code", None)
                cooldown = (
                    _rate_limit_cooldown_seconds(error)
                    if category in {"rate_limit", "tpm_rate_limit", "rpm_rate_limit", "concurrency_limit"}
                    else _daily_quota_cooldown_seconds(error) if category == "daily_quota" else None
                )
                log_stage(
                    "provider_attempt",
                    attempt_ms,
                    success=False,
                    provider=provider["name"],
                    model=model,
                    agent_name=agent_name,
                    retry_count=attempt,
                    fallback_count=len(failures),
                    queue_wait_ms=queue_wait_ms,
                    retry_duration_ms=retry_duration_ms,
                    failure_category=category,
                    http_status=http_status,
                    provider_response_duration_ms=attempt_ms if category != "queue_timeout" else 0.0,
                    provider_connection_duration_ms=attempt_ms if category == "connection_timeout" else None,
                    queue_timeout=category == "queue_timeout",
                    cooldown_duration_ms=cooldown * 1000 if cooldown is not None else None,
                    fallback_started_at=fallback_started_at,
                    estimated_input_tokens=_estimate_input_tokens(prompt),
                    metrics={"rate_limit_event": category in {
                        "rate_limit", "tpm_rate_limit", "rpm_rate_limit", "concurrency_limit", "daily_quota"
                    }},
                )
                logger.warning(
                    "llm_stream request_id=%s provider=%s model=%s agent=%s duration_ms=%.2f queue_wait_ms=%.2f retry_count=%d fallback_count=%d status=failure error_category=%s http_status=%s cooldown_seconds=%s finish_reason=%s error_type=%s",
                    request_id, provider["name"], model, agent_name,
                    attempt_total_ms, queue_wait_ms, attempt,
                    len(failures), category, http_status, cooldown,
                    getattr(_PROVIDER_USAGE, "last", {}).get("finish_reason"), type(error).__name__,
                )
                if has_output:
                    stream_error = "truncated_output: Provider stream stopped before the JSON response was complete." if category == "truncated_output" else "The response stream was interrupted."
                    yield {"type": "error", "error": stream_error}
                    return
                if category in {
                    "timeout", "connection_timeout", "read_timeout", "provider_unavailable", "upstream_capacity"
                } and attempt + 1 < attempt_limit:
                    sleep_seconds = min(0.25 * (2 ** attempt) + random.uniform(0, 0.2), _max_retry_delay_seconds())
                    retry_duration_ms += attempt_total_ms + (sleep_seconds * 1000)
                    time.sleep(sleep_seconds)
                    continue
                failures.append(f"{provider['name']} [{category}]: {_safe_error(error, api_key)}")
                break

    if configured_count == 0:
        message = "No AI provider API keys are configured."
    else:
        message = "All configured AI providers failed before response streaming began."
    yield {"type": "error", "error": message}
