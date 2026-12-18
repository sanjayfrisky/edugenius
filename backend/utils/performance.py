"""Privacy-safe request and AI stage timing helpers."""

from __future__ import annotations

from contextvars import ContextVar
from contextlib import contextmanager
import json
import logging
import time
import uuid
from typing import Any, Iterator

from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("edugenius.performance")
if not logger.handlers:
    performance_handler = logging.StreamHandler()
    performance_handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(performance_handler)
logger.setLevel(logging.INFO)
logger.propagate = False
_request_id: ContextVar[str] = ContextVar("edugenius_request_id", default="-")
_endpoint: ContextVar[Scope | None] = ContextVar("edugenius_endpoint", default=None)
_PROVIDER_MODELS = {
    "gemini": ("GEMINI_MODEL", "gemini-3.8-flash"),
    "groq": ("GROQ_MODEL", "openai/gpt-oss-120b"),
    "openrouter": ("OPENROUTER_MODEL", "nvidia/nemotron-3-super-120b-a12b:free"),
    "mistral": ("MISTRAL_MODEL", "mistral-small-latest"),
}


def _model_for_provider(provider: str | None) -> str | None:
    if not provider:
        return None
    import os

    model_config = _PROVIDER_MODELS.get(provider.casefold())
    return os.getenv(model_config[0], model_config[1]) if model_config else None


def log_stage(
    stage: str,
    duration_ms: float,
    *,
    success: bool = True,
    provider: str | None = None,
    model: str | None = None,
    queue_wait_ms: float | None = None,
    retry_duration_ms: float | None = None,
    fallback_duration_ms: float | None = None,
    retry_count: int | None = None,
    fallback_count: int | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    estimated_input_tokens: int | None = None,
    agent_name: str | None = None,
    document_id: str | None = None,
    chunk_index: int | None = None,
    chunk_count: int | None = None,
    finish_reason: str | None = None,
    failure_category: str | None = None,
    fallback_provider: str | None = None,
    task_type: str | None = None,
    http_status: int | None = None,
    rate_limit_category: str | None = None,
    reset_at: str | None = None,
) -> None:
    """Write one JSON log record without request contents or user identifiers."""
    scope = _endpoint.get()
    route = scope.get("route") if scope else None
    endpoint = (
        f"{scope.get('method', 'GET')} {route.path}"
        if route and hasattr(route, "path")
        else "unmatched"
    )
    record: dict[str, Any] = {
        "request_id": _request_id.get(),
        "endpoint": endpoint,
        "execution_stage": stage,
        "duration_ms": round(duration_ms, 2),
        "provider": provider,
        "model": model,
        "status": "success" if success else "failure",
    }
    contextual_fields = {
        "agent": agent_name,
        "document_id": document_id,
        "chunk_index": chunk_index,
        "chunk_count": chunk_count,
        "finish_reason": finish_reason,
        "failure_category": failure_category,
        "fallback_provider": fallback_provider,
        "estimated_input_tokens": estimated_input_tokens,
        "task_type": task_type,
        "http_status": http_status,
        "rate_limit_category": rate_limit_category,
        "reset_at": reset_at,
    }
    record.update({key: value for key, value in contextual_fields.items() if value is not None})
    optional_metrics = {
        "queue_wait_ms": round(queue_wait_ms, 2) if queue_wait_ms is not None else None,
        "retry_duration_ms": round(retry_duration_ms, 2) if retry_duration_ms is not None else None,
        "fallback_duration_ms": round(fallback_duration_ms, 2) if fallback_duration_ms is not None else None,
        "retry_count": retry_count,
        "fallback_count": fallback_count,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
    }
    for key, value in optional_metrics.items():
        if value is not None:
            record[key] = value
    logger.info(json.dumps(record, separators=(",", ":")))


@contextmanager
def measure_stage(
    stage: str,
    *,
    provider: str | None = None,
    model: str | None = None,
) -> Iterator[None]:
    """Measure a synchronous operation and record success or failure."""
    started = time.perf_counter()
    succeeded = False
    try:
        yield
        succeeded = True
    finally:
        log_stage(
            stage,
            (time.perf_counter() - started) * 1000,
            success=succeeded,
            provider=provider,
            model=model,
        )


class PerformanceMiddleware:
    """ASGI middleware that measures the complete response, including streams."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = str(uuid.uuid4())
        headers = list(scope.get("headers", []))
        scope["headers"] = headers
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        endpoint_token = _endpoint.set(scope)
        request_token = _request_id.set(request_id)
        started = time.perf_counter()
        status_code = 500
        completed = False

        async def send_with_timing(message: Message) -> None:
            nonlocal status_code, completed
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 500))
                message_headers = list(message.get("headers", []))
                message_headers.append((b"x-request-id", request_id.encode("ascii")))
                message["headers"] = message_headers
            await send(message)
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                completed = True
                log_stage(
                    "total_api_request",
                    (time.perf_counter() - started) * 1000,
                    success=200 <= status_code < 400,
                )

        try:
            await self.app(scope, receive, send_with_timing)
        except Exception:
            if not completed:
                log_stage(
                    "total_api_request",
                    (time.perf_counter() - started) * 1000,
                    success=False,
                )
            raise
        finally:
            _request_id.reset(request_token)
            _endpoint.reset(endpoint_token)


def timed_stream(
    events,
    *,
    provider: str | None = None,
    model: str | None = None,
    log_first_token: bool = True,
    log_llm_generation: bool = True,
    log_total_generation: bool = True,
):
    """Measure stream generation and time until its first text delta."""
    started = time.perf_counter()
    first_token_logged = False
    final_success = False
    selected_provider = provider
    try:
        for event in events:
            if event.get("type") == "provider":
                selected_provider = event.get("provider") or selected_provider
                model = model or _model_for_provider(selected_provider)
            if event.get("type") == "delta" and not first_token_logged:
                log_stage(
                    "first_token_latency",
                    (time.perf_counter() - started) * 1000,
                    provider=selected_provider,
                    model=model,
                )
                first_token_logged = True
            if event.get("type") == "done":
                final_success = True
            elif event.get("type") == "error":
                final_success = False
            yield event
    finally:
        elapsed = (time.perf_counter() - started) * 1000
        close = getattr(events, "close", None)
        if close:
            close()
        if log_first_token and not first_token_logged:
            log_stage(
                "first_token_latency",
                elapsed,
                success=False,
                provider=selected_provider,
                model=model,
            )
        if log_llm_generation:
            log_stage(
                "llm_generation",
                elapsed,
                success=final_success,
                provider=selected_provider,
                model=model,
            )
        if log_total_generation:
            log_stage(
                "total_response_generation",
                elapsed,
                success=final_success,
                provider=selected_provider,
                model=model,
            )
