import os
import random
import threading
import time
import uuid
from datetime import datetime, timezone

import httpx

from backend.utils.logger import logger
from backend.utils.performance import log_stage
from .provider_state import (
    OpenRouterHTTPError,
    ProviderCancelledError,
    ProviderOutputTruncatedError,
    ProviderQueueTimeoutError,
    PromptBudgetExceededError,
    _CIRCUIT_LOCK,
    _CIRCUITS,
    close_provider_clients,
    _PROVIDER_AVAILABILITY,
    _PROVIDER_LOCKS,
    _PROVIDER_LATENCIES,
    _PROVIDER_USAGE,
    _acquire_provider_lock,
    _attempt_count,
    _circuit_available,
    _capture_provider_usage,
    _daily_quota_cooldown_seconds,
    _default_rate_limit_cooldown_seconds,
    _estimate_input_tokens,
    _earliest_reset_hint,
    _error_category,
    _groq_output_budget,
    _log_provider_skip,
    _max_retry_delay_seconds,
    _provider_http_timeout,
    _provider_concurrency_limit,
    _provider_queue_timeout_seconds,
    _provider_timeouts,
    _request_deadline_seconds,
    _record_provider_result,
    _record_usage_metrics,
    _rate_limit_cooldown_seconds,
    _retry_delay,
    _reserve_provider_tokens,
    _safe_error,
    _is_truncated_finish_reason,
    _response_finish_reason,
    clear_provider_metrics,
    get_last_provider_metrics,
    get_provider_availability,
    get_provider_metrics,
    revalidate_provider,
)
from .providers import (
    _generate_with_gemini,
    _generate_with_groq,
    _generate_with_mistral,
    _generate_with_openrouter,
    _stream_with_gemini,
    _stream_with_groq,
    _stream_with_mistral,
    _stream_with_openrouter,
    _gemini_http_options,
    _gemini_client,
    _groq_client,
    _mistral_client,
    _openrouter_client,
)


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

def _prepare_provider_attempt(
    name, prompt, max_tokens, model, deadline_at, cancel_event, reset_usage_before_reserve=False
):
    if reset_usage_before_reserve:
        _PROVIDER_USAGE.last = {}
    provider_max_tokens = _groq_output_budget(prompt, max_tokens) if name.casefold() == "groq" else max_tokens
    _reserve_provider_tokens(name, model, _estimate_input_tokens(prompt))
    if not reset_usage_before_reserve:
        _PROVIDER_USAGE.last = {}
    lock = _PROVIDER_LOCKS.setdefault(name, threading.BoundedSemaphore(_provider_concurrency_limit(name)))
    queue_wait_ms = _acquire_provider_lock(lock, name, deadline_at=deadline_at, cancel_event=cancel_event)
    return provider_max_tokens, lock, queue_wait_ms


def _record_provider_success(
    name, model, result, prompt, max_tokens, request_id, agent_name, started, attempt_ms,
    queue_wait_ms, retry_duration_ms, attempt, fallback_count, fallback_duration_ms,
    fallback_started_at, provider_sequence_started,
):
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
        "provider_attempt", attempt_ms, success=True, provider=name, model=model,
        queue_wait_ms=queue_wait_ms, retry_duration_ms=retry_duration_ms,
        fallback_duration_ms=completed_fallback_ms if fallback_count else None,
        retry_count=attempt, fallback_count=fallback_count,
        provider_response_duration_ms=attempt_ms,
        provider_connection_duration_ms=None,
        fallback_started_at=fallback_started_at,
        fallback_completed_at=datetime.now(timezone.utc).isoformat() if fallback_count else None,
        final_successful_provider=name, input_tokens=usage.get("input_tokens"),
        output_tokens=usage.get("output_tokens"), estimated_input_tokens=_estimate_input_tokens(prompt),
        agent_name=agent_name, finish_reason=usage.get("finish_reason"),
    )
    logger.info(
        "llm_request request_id=%s provider=%s model=%s agent=%s duration_ms=%.2f queue_wait_ms=%.2f retry_duration_ms=%.2f fallback_duration_ms=%.2f input_tokens_actual=%s output_tokens_actual=%s input_tokens_est=%d output_token_limit=%d retry_count=%d fallback_count=%d finish_reason=%s status=success error_category=none",
        request_id, name, model, agent_name, (time.perf_counter() - started) * 1000,
        queue_wait_ms, retry_duration_ms, completed_fallback_ms, usage.get("input_tokens"),
        usage.get("output_tokens"), _estimate_input_tokens(prompt), max_tokens,
        attempt, fallback_count, usage.get("finish_reason"),
    )
    return result.strip()


def _log_provider_failure(
    name, model, prompt, request_id, agent_name, error, started, attempt_ms,
    queue_wait_ms, retry_duration_ms, attempt, fallback_count, fallback_started_at,
):
    category = _error_category(error)
    if category == "queue_timeout":
        queue_wait_ms = getattr(error, "wait_ms", 0.0)
    attempt_total_ms = (time.perf_counter() - started) * 1000
    if category not in {"cancelled", "queue_timeout"}:
        _record_provider_result(name, False, category, error, attempt_ms or attempt_total_ms)
    _record_usage_metrics(
        name, model, None, None,
        rate_limited=category in {
            "rate_limit", "tpm_rate_limit", "rpm_rate_limit", "concurrency_limit",
            "daily_quota", "account_quota",
        },
    )
    response = getattr(error, "response", None)
    http_status = getattr(error, "status_code", None) or getattr(response, "status_code", None)
    cooldown = (
        _rate_limit_cooldown_seconds(error)
        if category in {"rate_limit", "tpm_rate_limit", "rpm_rate_limit", "concurrency_limit"}
        else _daily_quota_cooldown_seconds(error) if category == "daily_quota" else None
    )
    log_stage(
        "provider_attempt", attempt_ms, success=False, provider=name, model=model,
        queue_wait_ms=queue_wait_ms, retry_duration_ms=retry_duration_ms,
        retry_count=attempt, fallback_count=fallback_count,
        finish_reason=getattr(_PROVIDER_USAGE, "last", {}).get("finish_reason"),
        failure_category=category, http_status=http_status,
        provider_response_duration_ms=attempt_ms if category != "queue_timeout" else 0.0,
        provider_connection_duration_ms=attempt_ms if category == "connection_timeout" else None,
        queue_timeout=category == "queue_timeout",
        cooldown_duration_ms=cooldown * 1000 if cooldown is not None else None,
        fallback_started_at=fallback_started_at,
        estimated_input_tokens=_estimate_input_tokens(prompt), agent_name=agent_name,
        metrics={"rate_limit_event": category in {
            "rate_limit", "tpm_rate_limit", "rpm_rate_limit", "concurrency_limit", "daily_quota"
        }},
    )
    logger.warning(
        "llm_request request_id=%s provider=%s model=%s agent=%s duration_ms=%.2f queue_wait_ms=%.2f input_tokens_est=%d retry_count=%d fallback_count=%d status=failure error_category=%s http_status=%s cooldown_seconds=%s reset_at=%s finish_reason=%s error_type=%s",
        request_id, name, model, agent_name, attempt_total_ms, queue_wait_ms,
        _estimate_input_tokens(prompt), attempt, fallback_count, category, http_status, cooldown,
        _PROVIDER_AVAILABILITY.get(name, {}).get("reset_at"),
        getattr(_PROVIDER_USAGE, "last", {}).get("finish_reason"), type(error).__name__,
    )
    retryable = category in {
        "timeout", "connection_timeout", "read_timeout", "provider_unavailable", "upstream_capacity"
    }
    return category, attempt_total_ms, queue_wait_ms, retryable


def _run_provider(
    provider, prompt, max_tokens, api_key, model, request_id, fallback_count, agent_name,
    fallback_duration_ms=0.0, fallback_started_at=None, deadline_at=None, cancel_event=None,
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
        queue_wait_ms = 0.0
        attempt_ms = 0.0
        try:
            provider_max_tokens, lock, queue_wait_ms = _prepare_provider_attempt(
                name, prompt, max_tokens, model, deadline_at, cancel_event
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
            result = _record_provider_success(
                name, model, result, prompt, max_tokens, request_id, agent_name, started, attempt_ms,
                queue_wait_ms, retry_duration_ms, attempt, fallback_count,
                fallback_duration_ms, fallback_started_at, provider_sequence_started,
            )
            return result, None
        except Exception as error:
            last_error = error
            category, attempt_total_ms, queue_wait_ms, retryable = _log_provider_failure(
                name, model, prompt, request_id, agent_name, error, started, attempt_ms,
                queue_wait_ms, retry_duration_ms, attempt, fallback_count, fallback_started_at,
            )
            if category == "cancelled":
                return None, error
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

def _provider_credentials(provider, fallback_count):
    api_key = os.getenv(provider["key_env"], "").strip()
    if not api_key:
        skipped_model = os.getenv(provider["model_env"], provider["default_model"]).strip() or provider["default_model"]
        _log_provider_skip(provider["name"], skipped_model, "missing_credentials", fallback_count)
        return None, None
    model = os.getenv(provider["model_env"], provider["default_model"]).strip()
    return api_key, model or provider["default_model"]


def _provider_circuit_failure(provider, model, fallback_count):
    name = provider["name"]
    state = _PROVIDER_AVAILABILITY.get(name, {})
    reason = state.get("reason", "circuit_open")
    _log_provider_skip(name, model, reason, fallback_count)
    reset_text = f"; reset_at={state['reset_at']}" if state.get("reset_at") else ""
    detail = f"; {state['user_message']}" if state.get("user_message") else ""
    return f"{name}: unavailable ({reason}{reset_text}{detail})"


def _provider_failure_detail(provider, error, api_key):
    name = provider["name"]
    availability = _PROVIDER_AVAILABILITY.get(name, {})
    if availability.get("status") == "unavailable":
        reset_text = f" until {availability['reset_at']}" if availability.get("reset_at") else ""
        detail = f"; {availability['user_message']}" if availability.get("user_message") else ""
        category = f"{availability.get('reason')}{reset_text}{detail}"
    else:
        category = _error_category(error)
    return f"{name} [{category}]: {_safe_error(error, api_key)}"


def _generation_failure(configured_count, failures, attempted_providers):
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

        api_key, model = _provider_credentials(provider, len(failures))
        if not api_key:
            continue
        configured_count += 1
        attempted_providers.append(provider["name"])
        if not _circuit_available(provider["name"]):
            failures.append(_provider_circuit_failure(provider, model, len(failures)))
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
            failures.append(_provider_failure_detail(provider, error, api_key))

    return _generation_failure(configured_count, failures, attempted_providers)


def _stream_provider_chunks(
    provider, prompt, max_tokens, api_key, model, agent_name, deadline_at, cancel_event, attempt_state
):
    name = provider["name"]
    stream_max_tokens, lock, queue_wait_ms = _prepare_provider_attempt(
        name, prompt, max_tokens, model, deadline_at, cancel_event, reset_usage_before_reserve=True
    )
    attempt_state["queue_wait_ms"] = queue_wait_ms
    provider_started = time.perf_counter()
    attempt_state["provider_started"] = provider_started
    try:
        chunks = provider["stream"](prompt, stream_max_tokens, api_key, model)
        for text in chunks:
            if not isinstance(text, str) or not text:
                continue
            if not attempt_state["has_output"]:
                attempt_state["has_output"] = True
                log_stage(
                    "provider_first_token_latency", (time.perf_counter() - provider_started) * 1000,
                    provider=name, model=model, agent_name=agent_name,
                    estimated_input_tokens=_estimate_input_tokens(prompt),
                )
                yield {"type": "provider", "provider": name}
            yield {"type": "delta", "content": text}
    finally:
        attempt_state["attempt_ms"] = (time.perf_counter() - provider_started) * 1000
        lock.release()
    if not attempt_state["has_output"]:
        raise ValueError("The provider returned an empty response.")
    finish_reason = getattr(_PROVIDER_USAGE, "last", {}).get("finish_reason")
    if _is_truncated_finish_reason(finish_reason):
        raise ProviderOutputTruncatedError("Provider stream stopped at its output token limit.")
    return queue_wait_ms, attempt_state["attempt_ms"], finish_reason


def _record_stream_success(
    provider, model, prompt, request_id, agent_name, started, queue_wait_ms,
    retry_duration_ms, fallback_duration_ms, fallback_started_at, attempt, failures,
    attempt_ms, finish_reason, max_tokens,
):
    name = provider["name"]
    _record_provider_result(name, True, duration_ms=attempt_ms)
    usage = getattr(_PROVIDER_USAGE, "last", {})
    completed_fallback_ms = (
        fallback_duration_ms + retry_duration_ms + queue_wait_ms + attempt_ms if failures else 0.0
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
        "provider_attempt", attempt_ms, provider=name, model=model, agent_name=agent_name,
        retry_count=attempt, fallback_count=len(failures), queue_wait_ms=queue_wait_ms,
        retry_duration_ms=retry_duration_ms,
        fallback_duration_ms=completed_fallback_ms if failures else None,
        provider_response_duration_ms=attempt_ms, provider_connection_duration_ms=None,
        fallback_started_at=fallback_started_at,
        fallback_completed_at=datetime.now(timezone.utc).isoformat() if failures else None,
        final_successful_provider=name, input_tokens=usage.get("input_tokens"),
        output_tokens=usage.get("output_tokens"), estimated_input_tokens=_estimate_input_tokens(prompt),
        finish_reason=finish_reason,
    )
    logger.info(
        "llm_stream request_id=%s provider=%s model=%s agent=%s duration_ms=%.2f queue_wait_ms=%.2f retry_duration_ms=%.2f fallback_duration_ms=%.2f input_tokens_actual=%s output_tokens_actual=%s input_tokens_est=%d output_token_limit=%d retry_count=%d fallback_count=%d finish_reason=%s status=success error_category=none",
        request_id, name, model, agent_name, (time.perf_counter() - started) * 1000,
        queue_wait_ms, retry_duration_ms, completed_fallback_ms, usage.get("input_tokens"),
        usage.get("output_tokens"), _estimate_input_tokens(prompt), max_tokens, attempt,
        len(failures), usage.get("finish_reason"),
    )


def _log_stream_failure(
    provider, model, prompt, request_id, agent_name, error, started, attempt_state,
    attempt, failures, retry_duration_ms, fallback_started_at,
):
    name = provider["name"]
    category = _error_category(error)
    queue_wait_ms = getattr(error, "wait_ms", 0.0) if category == "queue_timeout" else attempt_state["queue_wait_ms"]
    if category != "queue_timeout":
        _record_provider_result(
            name, False, category, error, attempt_state["attempt_ms"] or (time.perf_counter() - started) * 1000
        )
    response = getattr(error, "response", None)
    http_status = getattr(error, "status_code", None) or getattr(response, "status_code", None)
    cooldown = (
        _rate_limit_cooldown_seconds(error)
        if category in {"rate_limit", "tpm_rate_limit", "rpm_rate_limit", "concurrency_limit"}
        else _daily_quota_cooldown_seconds(error) if category == "daily_quota" else None
    )
    log_stage(
        "provider_attempt", attempt_state["attempt_ms"], success=False, provider=name, model=model,
        agent_name=agent_name, retry_count=attempt, fallback_count=len(failures),
        queue_wait_ms=queue_wait_ms, retry_duration_ms=retry_duration_ms,
        failure_category=category, http_status=http_status,
        provider_response_duration_ms=attempt_state["attempt_ms"] if category != "queue_timeout" else 0.0,
        provider_connection_duration_ms=attempt_state["attempt_ms"] if category == "connection_timeout" else None,
        queue_timeout=category == "queue_timeout",
        cooldown_duration_ms=cooldown * 1000 if cooldown is not None else None,
        fallback_started_at=fallback_started_at, estimated_input_tokens=_estimate_input_tokens(prompt),
        metrics={"rate_limit_event": category in {
            "rate_limit", "tpm_rate_limit", "rpm_rate_limit", "concurrency_limit", "daily_quota"
        }},
    )
    logger.warning(
        "llm_stream request_id=%s provider=%s model=%s agent=%s duration_ms=%.2f queue_wait_ms=%.2f retry_count=%d fallback_count=%d status=failure error_category=%s http_status=%s cooldown_seconds=%s finish_reason=%s error_type=%s",
        request_id, name, model, agent_name, (time.perf_counter() - started) * 1000,
        queue_wait_ms, attempt, len(failures), category, http_status, cooldown,
        getattr(_PROVIDER_USAGE, "last", {}).get("finish_reason"), type(error).__name__,
    )
    return category, queue_wait_ms


def _stream_provider_with_retries(
    provider, prompt, max_tokens, api_key, model, request_id, agent_name,
    deadline_at, cancel_event, retry_duration_ms, fallback_duration_ms, fallback_started_at, failures,
):
    attempt_limit = _attempt_count(provider["name"])
    for attempt in range(attempt_limit):
        if cancel_event is not None and cancel_event.is_set():
            yield {"type": "error", "error": "Generation was stopped."}
            return "terminal"
        attempt_state = {"has_output": False, "queue_wait_ms": 0.0, "provider_started": None, "attempt_ms": 0.0}
        started = time.perf_counter()
        try:
            queue_wait_ms, attempt_ms, finish_reason = yield from _stream_provider_chunks(
                provider, prompt, max_tokens, api_key, model, agent_name, deadline_at,
                cancel_event, attempt_state,
            )
            _record_stream_success(
                provider, model, prompt, request_id, agent_name, started, queue_wait_ms,
                retry_duration_ms, fallback_duration_ms, fallback_started_at, attempt,
                failures, attempt_ms, finish_reason, max_tokens,
            )
            yield {"type": "done"}
            return "done"
        except Exception as error:
            category, queue_wait_ms = _log_stream_failure(
                provider, model, prompt, request_id, agent_name, error, started,
                attempt_state, attempt, failures, retry_duration_ms, fallback_started_at,
            )
            if attempt_state["has_output"]:
                stream_error = (
                    "truncated_output: Provider stream stopped before the JSON response was complete."
                    if category == "truncated_output" else "The response stream was interrupted."
                )
                yield {"type": "error", "error": stream_error}
                return "terminal"
            if category in {
                "timeout", "connection_timeout", "read_timeout", "provider_unavailable", "upstream_capacity"
            } and attempt + 1 < attempt_limit:
                sleep_seconds = min(
                    0.25 * (2 ** attempt) + random.uniform(0, 0.2), _max_retry_delay_seconds()
                )
                retry_duration_ms += (time.perf_counter() - started) * 1000 + sleep_seconds * 1000
                time.sleep(sleep_seconds)
                continue
            failures.append(f"{provider['name']} [{category}]: {_safe_error(error, api_key)}")
            break
    return "fallback"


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
    effective_deadline = time.monotonic() + (
        deadline_seconds if deadline_seconds is not None else _request_deadline_seconds()
    )
    for provider in _ordered_providers(provider_order):
        if cancel_event is not None and cancel_event.is_set():
            yield {"type": "error", "error": "Generation was stopped."}
            return
        if time.monotonic() >= effective_deadline:
            break
        api_key, model = _provider_credentials(provider, len(failures))
        if not api_key:
            continue
        configured_count += 1
        if not _circuit_available(provider["name"]):
            state = _PROVIDER_AVAILABILITY.get(provider["name"], {})
            _log_provider_skip(provider["name"], model, state.get("reason", "circuit_open"), len(failures))
            reset_text = f"; reset_at={state['reset_at']}" if state.get("reset_at") else ""
            failures.append(f"{provider['name']}: unavailable ({state.get('reason', 'circuit_open')}{reset_text})")
            continue
        if failures and fallback_started is None:
            fallback_started = time.perf_counter()
            fallback_started_at = datetime.now(timezone.utc).isoformat()
        fallback_duration_ms = (time.perf_counter() - fallback_started) * 1000 if fallback_started else 0.0
        result = yield from _stream_provider_with_retries(
            provider, prompt, max_tokens, api_key, model, request_id, agent_name,
            effective_deadline, cancel_event, 0.0, fallback_duration_ms, fallback_started_at, failures,
        )
        if result in {"done", "terminal"}:
            return
    message = (
        "No AI provider API keys are configured."
        if configured_count == 0
        else "All configured AI providers failed before response streaming began."
    )
    yield {"type": "error", "error": message}
