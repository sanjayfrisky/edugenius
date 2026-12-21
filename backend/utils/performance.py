"""Privacy-safe request and AI stage timing helpers."""

from __future__ import annotations

from contextvars import ContextVar
from contextlib import contextmanager
from datetime import datetime, timezone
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
_stage_stack: ContextVar[tuple[str, ...]] = ContextVar("edugenius_stage_stack", default=())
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


def current_request_id() -> str:
    """Return the active request correlation ID, if this code runs inside a request."""
    value = _request_id.get()
    return value if value != "-" else str(uuid.uuid4())


def capture_request_context() -> tuple[str, Scope | None]:
    """Capture correlation fields for a background worker without stage-stack leakage."""
    return current_request_id(), _endpoint.get()


@contextmanager
def request_context(context: tuple[str, Scope | None]) -> Iterator[None]:
    request_token = _request_id.set(context[0])
    endpoint_token = _endpoint.set(context[1])
    stack_token = _stage_stack.set(())
    try:
        yield
    finally:
        _stage_stack.reset(stack_token)
        _endpoint.reset(endpoint_token)
        _request_id.reset(request_token)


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
    provider_response_duration_ms: float | None = None,
    provider_connection_duration_ms: float | None = None,
    queue_timeout: bool | None = None,
    cooldown_duration_ms: float | None = None,
    fallback_started_at: str | None = None,
    fallback_completed_at: str | None = None,
    final_successful_provider: str | None = None,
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
    stage_id: str | None = None,
    parent_stage_id: str | None = None,
    started_at: str | None = None,
    ended_at: str | None = None,
    exception_category: str | None = None,
    metrics: dict[str, Any] | None = None,
) -> None:
    """Write one JSON log record without request contents or user identifiers."""
    ended_time = datetime.now(timezone.utc)
    ended_at = ended_at or ended_time.isoformat()
    if started_at is None:
        started_at = datetime.fromtimestamp(ended_time.timestamp() - max(0.0, duration_ms) / 1000.0, timezone.utc).isoformat()
    stage_id = stage_id or str(uuid.uuid4())
    scope = _endpoint.get()
    route = scope.get("route") if scope else None
    endpoint = (
        f"{scope.get('method', 'GET')} {route.path}"
        if route and hasattr(route, "path")
        else "unmatched"
    )
    record: dict[str, Any] = {
        "request_id": _request_id.get() if _request_id.get() != "-" else str(uuid.uuid4()),
        "endpoint": endpoint,
        "execution_stage": stage,
        "duration_ms": round(duration_ms, 2),
        "provider": provider,
        "model": model,
        "status": "success" if success else "failure",
    }
    contextual_fields = {
        "agent": agent_name,
        "chunk_index": chunk_index,
        "chunk_count": chunk_count,
        "finish_reason": finish_reason,
        "failure_category": failure_category,
        "fallback_provider": fallback_provider,
        "provider_response_duration_ms": round(provider_response_duration_ms, 2) if provider_response_duration_ms is not None else None,
        "provider_connection_duration_ms": round(provider_connection_duration_ms, 2) if provider_connection_duration_ms is not None else None,
        "queue_timeout": queue_timeout,
        "cooldown_duration_ms": round(cooldown_duration_ms, 2) if cooldown_duration_ms is not None else None,
        "fallback_started_at": fallback_started_at,
        "fallback_completed_at": fallback_completed_at,
        "final_successful_provider": final_successful_provider,
        "estimated_input_tokens": estimated_input_tokens,
        "task_type": task_type,
        "http_status": http_status,
        "rate_limit_category": rate_limit_category,
        "reset_at": reset_at,
        "stage_id": stage_id,
        "parent_stage_id": parent_stage_id,
        "started_at": started_at,
        "ended_at": ended_at,
        "exception_category": exception_category,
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
    if metrics:
        safe_metrics = _safe_metrics(metrics)
        record.update(safe_metrics)
    try:
        logger.info(json.dumps(record, separators=(",", ":")))
    except Exception:
        # Monitoring failures must not interrupt user-facing work.
        return


_SAFE_METRIC_KEYS = frozenset({
    "pdf_bytes", "output_bytes", "page_count", "character_count", "chunk_count", "summary_chunk_count",
    "batch_index", "batch_count", "batch_size", "vector_count", "requested_vector_count", "retrieved_chunk_count",
    "cache_hits", "attempt", "http_status", "status_code", "agent_start_order",
    "rate_limit_event",
})


class StageStatus:
    """Allow an operation that returns an error value to mark its measured span failed."""

    exception_category: str | None = None

    def fail(self, category: str) -> None:
        if category and category.isidentifier():
            self.exception_category = category[:80]


def _safe_metrics(metrics: dict[str, Any]) -> dict[str, Any]:
    """Keep only approved scalar performance fields; never accept arbitrary text."""
    safe: dict[str, Any] = {}
    for key, value in metrics.items():
        if key in _SAFE_METRIC_KEYS and isinstance(value, (int, float, bool)):
            safe[key] = value
    return safe


@contextmanager
def measure_stage(
    stage: str,
    *,
    provider: str | None = None,
    model: str | None = None,
    agent_name: str | None = None,
    metrics: dict[str, Any] | None = None,
    estimated_input_tokens: int | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    retry_count: int | None = None,
) -> Iterator[StageStatus]:
    """Measure a nested span with request-safe correlation and privacy-filtered fields."""
    stage_id = str(uuid.uuid4())
    stack = _stage_stack.get()
    stack_token = _stage_stack.set((*stack, stage_id))
    started = time.perf_counter()
    started_at = datetime.now(timezone.utc).isoformat()
    succeeded = False
    status = StageStatus()
    try:
        yield status
        succeeded = status.exception_category is None
    except Exception as exc:
        status.exception_category = type(exc).__name__
        raise
    finally:
        ended_at = datetime.now(timezone.utc).isoformat()
        try:
            log_stage(
                stage,
                (time.perf_counter() - started) * 1000,
                success=succeeded,
                provider=provider,
                model=model,
                agent_name=agent_name,
                estimated_input_tokens=estimated_input_tokens,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                retry_count=retry_count,
                stage_id=stage_id,
                parent_stage_id=stack[-1] if stack else None,
                started_at=started_at,
                ended_at=ended_at,
                exception_category=status.exception_category,
                metrics=metrics,
            )
        except Exception:
            pass
        finally:
            _stage_stack.reset(stack_token)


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
        stage_stack_token = _stage_stack.set(())
        started = time.perf_counter()
        started_at = datetime.now(timezone.utc).isoformat()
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
                    http_status=status_code,
                    started_at=started_at,
                    ended_at=datetime.now(timezone.utc).isoformat(),
                )

        try:
            await self.app(scope, receive, send_with_timing)
        except Exception:
            if not completed:
                log_stage(
                    "total_api_request",
                    (time.perf_counter() - started) * 1000,
                    success=False,
                    http_status=status_code,
                    exception_category="UnhandledAPIError",
                    started_at=started_at,
                    ended_at=datetime.now(timezone.utc).isoformat(),
                )
            raise
        finally:
            _request_id.reset(request_token)
            _endpoint.reset(endpoint_token)
            _stage_stack.reset(stage_stack_token)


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
