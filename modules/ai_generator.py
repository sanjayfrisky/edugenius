import json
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

from dotenv import load_dotenv
from backend.utils.performance import log_stage, measure_stage
from backend.utils.logger import logger


load_dotenv()
_PROVIDER_USAGE = threading.local()


def get_last_provider_metrics() -> dict:
    """Return thread-local token and timing metrics from the most recent provider call."""
    return dict(getattr(_PROVIDER_USAGE, "last", {}) or {})


def _capture_provider_usage(response):
    """Keep token counts only; provider response content is never logged here."""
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
    models_to_try = [model, *_configured_openrouter_fallbacks(model)]
    last_error = None
    for candidate_model in models_to_try:
        try:
            response = client.post(
                "/chat/completions",
                json={
                    "model": candidate_model,
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": max_tokens,
                },
            )
            response.raise_for_status()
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
        except Exception as exc:
            last_error = exc
            category = _error_category(exc)
            if category in {"account_quota", "billing", "authentication"} or candidate_model == models_to_try[-1]:
                raise
    raise last_error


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
        response.raise_for_status()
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


def _configured_openrouter_fallbacks(primary_model: str) -> list[str]:
    """Return explicitly configured OpenRouter fallback model IDs only (never unverified auto-selection)."""
    raw = os.getenv("OPENROUTER_FALLBACK_MODELS", "").strip()
    if not raw:
        return []
    models = [item.strip() for item in raw.split(",") if item.strip() and item.strip() != primary_model]
    return models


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
    return _track_client(Groq(api_key=api_key, timeout=_provider_timeout_seconds(), max_retries=0))


@lru_cache(maxsize=12)
def _openrouter_client(api_key):
    import httpx
    base_url = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
    return _track_client(
        httpx.Client(
            base_url=base_url,
            timeout=_provider_timeout_seconds(),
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
                                       timeout=_provider_timeout_seconds()))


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
    try:
        return max(5.0, min(float(os.getenv("AI_REQUEST_TIMEOUT_SECONDS", "30")), 120.0))
    except ValueError:
        return 30.0


def _estimate_input_tokens(text: str) -> int:
    """Use a conservative character estimate without adding tokenizer dependencies."""
    return (len(text) + 2) // 3


def _gemini_http_options(types):
    """Apply a finite timeout and disable hidden SDK retries for bounded fallback."""
    return types.HttpOptions(
        timeout=_provider_timeout_seconds() * 1000,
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
    headers = _normalized_headers(getattr(response, "headers", {}) or {})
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
    headers = _normalized_headers(getattr(response, "headers", {}) or {})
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
    status = getattr(error, "status_code", None)
    response = getattr(error, "response", None)
    status = status or getattr(response, "status_code", None) or getattr(error, "code", None)
    message = str(error).casefold()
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
        elif category in {"authentication", "provider_unavailable", "upstream_capacity", "timeout", "provider_error"}:
            failures += 1
            _CIRCUITS[name] = (failures, time.monotonic() + 30 if failures >= 3 else 0.0)


def _attempt_count():
    try:
        return max(1, min(int(os.getenv("AI_PROVIDER_MAX_ATTEMPTS", "2")), 3))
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


def _acquire_provider_lock(lock):
    """Acquire a provider semaphore and return the queue wait duration in ms."""
    wait_started = time.perf_counter()
    lock.acquire()
    return (time.perf_counter() - wait_started) * 1000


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
):
    name = provider["name"]
    attempts = min(_attempt_count(), 2) if name.casefold() == "gemini" else _attempt_count()
    last_error = None
    retry_duration_ms = 0.0
    for attempt in range(attempts):
        started = time.perf_counter()
        category = "success"
        queue_wait_ms = 0.0
        try:
            provider_max_tokens = (
                _groq_output_budget(prompt, max_tokens) if name.casefold() == "groq" else max_tokens
            )
            _reserve_provider_tokens(name, model, _estimate_input_tokens(prompt))
            _PROVIDER_USAGE.last = {}
            lock = _PROVIDER_LOCKS.setdefault(name, threading.BoundedSemaphore(_provider_concurrency_limit(name)))
            queue_wait_ms = _acquire_provider_lock(lock)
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
            _record_usage_metrics(name, model, usage.get("input_tokens"), usage.get("output_tokens"))
            _PROVIDER_USAGE.last = {
                **usage,
                "queue_wait_ms": round(queue_wait_ms, 2),
                "retry_duration_ms": round(retry_duration_ms, 2),
                "fallback_duration_ms": round(fallback_duration_ms, 2),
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
                fallback_duration_ms=fallback_duration_ms if fallback_count else None,
                retry_count=attempt,
                fallback_count=fallback_count,
                input_tokens=usage.get("input_tokens"),
                output_tokens=usage.get("output_tokens"),
                finish_reason=usage.get("finish_reason"),
            )
            logger.info(
                "llm_request request_id=%s provider=%s model=%s agent=%s duration_ms=%.2f queue_wait_ms=%.2f retry_duration_ms=%.2f fallback_duration_ms=%.2f input_tokens_actual=%s output_tokens_actual=%s input_tokens_est=%d output_token_limit=%d retry_count=%d fallback_count=%d finish_reason=%s status=success error_category=none",
                request_id, name, model, agent_name, (time.perf_counter() - started) * 1000,
                queue_wait_ms, retry_duration_ms, fallback_duration_ms,
                usage.get("input_tokens"), usage.get("output_tokens"),
                _estimate_input_tokens(prompt), max_tokens, attempt, fallback_count,
                usage.get("finish_reason"),
            )
            return result.strip(), None
        except Exception as error:
            last_error = error
            category = _error_category(error)
            attempt_total_ms = (time.perf_counter() - started) * 1000
            _record_provider_result(name, False, category, error, attempt_total_ms)
            _record_usage_metrics(
                name, model, None, None,
                rate_limited=category in {"rate_limit", "tpm_rate_limit", "rpm_rate_limit", "concurrency_limit", "daily_quota"},
            )
            retryable = category in {"timeout", "provider_unavailable", "upstream_capacity"}
            response = getattr(error, "response", None)
            http_status = getattr(error, "status_code", None) or getattr(response, "status_code", None)
            cooldown = _rate_limit_cooldown_seconds(error) if category == "rate_limit" else None
            log_stage(
                "provider_attempt",
                attempt_total_ms,
                success=False,
                provider=name,
                model=model,
                queue_wait_ms=queue_wait_ms,
                retry_duration_ms=retry_duration_ms,
                retry_count=attempt,
                fallback_count=fallback_count,
                finish_reason=getattr(_PROVIDER_USAGE, "last", {}).get("finish_reason"),
                failure_category=category,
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
            retry_duration_ms += attempt_total_ms + (sleep_seconds * 1000)
            time.sleep(sleep_seconds)
    return None, last_error


def _max_retry_delay_seconds():
    try:
        return max(0.0, min(float(os.getenv("AI_MAX_RETRY_DELAY_SECONDS", "2")), 10.0))
    except ValueError:
        return 2.0


def generate_ai_response(prompt, max_tokens=2000, provider_order=None, agent_name="unknown"):
    """Generate a response with the first configured provider that succeeds.

    Returns (response_text, error_message, provider_name). The provider name is
    None when no provider succeeds.
    """
    failures = []
    configured_count = 0
    request_id = str(uuid.uuid4())
    fallback_started = time.perf_counter()

    for provider in _ordered_providers(provider_order):
        api_key = os.getenv(provider["key_env"], "").strip()
        if not api_key:
            continue

        configured_count += 1
        model = os.getenv(provider["model_env"], provider["default_model"]).strip()
        if not model:
            model = provider["default_model"]
        if not _circuit_available(provider["name"]):
            state = _PROVIDER_AVAILABILITY.get(provider["name"], {})
            reason = state.get("reason", "circuit_open")
            reset_at = state.get("reset_at")
            reset_text = f"; reset_at={reset_at}" if reset_at else ""
            status_message = state.get("user_message")
            detail = f"; {status_message}" if status_message else ""
            failures.append(f"{provider['name']}: unavailable ({reason}{reset_text}{detail})")
            continue
        fallback_duration_ms = (time.perf_counter() - fallback_started) * 1000 if failures else 0.0
        result, error = _run_provider(
            provider, prompt, max_tokens, api_key, model, request_id, len(failures), agent_name, fallback_duration_ms
        )
        if error is None:
            return result, None, provider["name"]
        else:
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

    details = "\n".join(f"- {failure}" for failure in failures)
    return (
        None,
        "All configured AI providers failed. Check the provider keys and "
        "model settings, then try again.\n" + details,
        None,
    )


def generate_ai_response_stream(prompt, max_tokens=2000, provider_order=None, agent_name="unknown"):
    """Yield provider, text delta, done, or safe error events for one answer.

    Provider fallback is allowed until the first text delta. Once text is sent,
    switching providers could duplicate or contradict visible answer content.
    """
    failures = []
    configured_count = 0
    request_id = str(uuid.uuid4())
    fallback_started = time.perf_counter()

    for provider in _ordered_providers(provider_order):
        api_key = os.getenv(provider["key_env"], "").strip()
        if not api_key:
            continue
        configured_count += 1
        model = os.getenv(provider["model_env"], provider["default_model"]).strip()
        if not model:
            model = provider["default_model"]

        if not _circuit_available(provider["name"]):
            state = _PROVIDER_AVAILABILITY.get(provider["name"], {})
            reset_text = f"; reset_at={state['reset_at']}" if state.get("reset_at") else ""
            failures.append(
                f"{provider['name']}: unavailable ({state.get('reason', 'circuit_open')}{reset_text})"
            )
            continue
        retry_duration_ms = 0.0
        fallback_duration_ms = (time.perf_counter() - fallback_started) * 1000 if failures else 0.0
        attempt_limit = min(_attempt_count(), 2) if provider["name"].casefold() == "gemini" else _attempt_count()
        for attempt in range(attempt_limit):
            has_output = False
            started = time.perf_counter()
            queue_wait_ms = 0.0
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
                queue_wait_ms = _acquire_provider_lock(lock)
                try:
                    chunks = provider["stream"](prompt, stream_max_tokens, api_key, model)
                    for text in chunks:
                        if not isinstance(text, str) or not text:
                            continue
                        if not has_output:
                            has_output = True
                            yield {"type": "provider", "provider": provider["name"]}
                        yield {"type": "delta", "content": text}
                finally:
                    lock.release()
                if not has_output:
                    raise ValueError("The provider returned an empty response.")
                finish_reason = getattr(_PROVIDER_USAGE, "last", {}).get("finish_reason")
                if _is_truncated_finish_reason(finish_reason):
                    raise ProviderOutputTruncatedError("Provider stream stopped at its output token limit.")
                _record_provider_result(
                    provider["name"], True,
                    duration_ms=(time.perf_counter() - started) * 1000,
                )
                usage = getattr(_PROVIDER_USAGE, "last", {})
                _PROVIDER_USAGE.last = {
                    **usage,
                    "queue_wait_ms": round(queue_wait_ms, 2),
                    "retry_duration_ms": round(retry_duration_ms, 2),
                    "fallback_duration_ms": round(fallback_duration_ms, 2),
                    "retry_count": attempt,
                    "fallback_count": len(failures),
                }
                logger.info(
                    "llm_stream request_id=%s provider=%s model=%s agent=%s duration_ms=%.2f queue_wait_ms=%.2f retry_duration_ms=%.2f fallback_duration_ms=%.2f input_tokens_actual=%s output_tokens_actual=%s input_tokens_est=%d output_token_limit=%d retry_count=%d fallback_count=%d finish_reason=%s status=success error_category=none",
                    request_id, provider["name"], model, agent_name,
                    (time.perf_counter() - started) * 1000, queue_wait_ms, retry_duration_ms, fallback_duration_ms,
                    usage.get("input_tokens"), usage.get("output_tokens"), _estimate_input_tokens(prompt),
                    max_tokens, attempt, len(failures), usage.get("finish_reason"),
                )
                yield {"type": "done"}
                return
            except Exception as error:
                category = _error_category(error)
                attempt_total_ms = (time.perf_counter() - started) * 1000
                _record_provider_result(provider["name"], False, category, error, attempt_total_ms)
                response = getattr(error, "response", None)
                http_status = getattr(error, "status_code", None) or getattr(response, "status_code", None)
                cooldown = _rate_limit_cooldown_seconds(error) if category == "rate_limit" else None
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
                if category in {"timeout", "provider_unavailable", "upstream_capacity"} and attempt + 1 < attempt_limit:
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
