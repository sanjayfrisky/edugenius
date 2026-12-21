"""Privacy-safe trace cleaning and LangSmith tracing helpers."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import wraps
import os
import re
import time
from typing import Any, Callable, Iterator

from backend.core.config import get_settings
from backend.utils.logger import logger

try:
    from langsmith import trace as _langsmith_trace
except Exception:  # pragma: no cover - optional runtime fallback
    _langsmith_trace = None  # type: ignore[assignment]

DEFAULT_LANGSMITH_PROJECT = "edugenius-ai"
DEFAULT_MAX_TRACE_CHARS = 2000

_SENSITIVE_KEY_FRAGMENTS = (
    "api_key",
    "apikey",
    "token",
    "authorization",
    "password",
    "secret",
    "credential",
    "private_key",
    "email",
)

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), "Bearer [REDACTED]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"), "[REDACTED_JWT]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bgsk_[0-9A-Za-z]{16,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\blsv2_[0-9A-Za-z_]{16,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bls__[0-9A-Za-z_]{16,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\bsk-[0-9A-Za-z_-]{16,}\b"), "[REDACTED_KEY]"),
    (
        re.compile(r"((?:api[_-]?key|token|secret|password)\s*[=:]\s*)([^\s,;\"']+)", re.IGNORECASE),
        r"\1[REDACTED]",
    ),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
)


def clean_trace_text(text: str | None, max_chars: int = DEFAULT_MAX_TRACE_CHARS) -> str:
    """Redact secrets/PII, normalize whitespace, and bound text length for traces."""
    if not text:
        return ""
    if max_chars < 1:
        raise ValueError("max_chars must be greater than zero")

    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(text))
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()

    for pattern, replacement in _SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)

    if len(cleaned) > max_chars:
        omitted = len(cleaned) - max_chars
        cleaned = f"{cleaned[:max_chars]}...[truncated {omitted} chars]"
    return cleaned


def _is_sensitive_key(key: str) -> bool:
    lowered = key.casefold()
    return any(fragment in lowered for fragment in _SENSITIVE_KEY_FRAGMENTS)


def clean_trace_payload(
    value: Any,
    *,
    max_chars: int = DEFAULT_MAX_TRACE_CHARS,
    max_depth: int = 4,
    _depth: int = 0,
) -> Any:
    """Recursively sanitize dicts, lists, and objects before sending to LangSmith."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return clean_trace_text(value, max_chars=max_chars)
    if _depth >= max_depth:
        return "[TRUNCATED_DEPTH]"

    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for raw_key, item in value.items():
            key = str(raw_key)
            if _is_sensitive_key(key):
                sanitized[key] = "[REDACTED]"
            elif key in {"stream_callback", "callback"} or callable(item):
                sanitized[key] = "<callback>"
            else:
                sanitized[key] = clean_trace_payload(
                    item,
                    max_chars=max_chars,
                    max_depth=max_depth,
                    _depth=_depth + 1,
                )
        return sanitized

    if isinstance(value, (list, tuple, set)):
        items = list(value)[:50]
        cleaned_items = [
            clean_trace_payload(
                item,
                max_chars=max_chars,
                max_depth=max_depth,
                _depth=_depth + 1,
            )
            for item in items
        ]
        if len(value) > 50:
            cleaned_items.append(f"...[{len(value) - 50} more items]")
        return cleaned_items

    if hasattr(value, "access_token") or (hasattr(value, "id") and hasattr(value, "email")):
        return {"authenticated": True}

    if hasattr(value, "model_dump") and callable(value.model_dump):
        return clean_trace_payload(
            value.model_dump(),
            max_chars=max_chars,
            max_depth=max_depth,
            _depth=_depth + 1,
        )

    return clean_trace_text(repr(value), max_chars=max_chars)


def is_tracing_enabled() -> bool:
    """Return True when LangSmith tracing is enabled and an API key is configured."""
    if _langsmith_trace is None:
        return False
    flag = (
        os.getenv("LANGSMITH_TRACING")
        or os.getenv("LANGCHAIN_TRACING_V2")
        or ""
    ).strip().lower()
    if flag not in {"1", "true", "yes", "on"}:
        return False
    api_key = (
        os.getenv("LANGSMITH_API_KEY")
        or os.getenv("LANGCHAIN_API_KEY")
        or ""
    ).strip()
    return bool(api_key)


def configure_langsmith() -> bool:
    """Load environment defaults and return whether LangSmith tracing is active."""
    try:
        get_settings()
    except Exception as exc:
        logger.warning("Failed to load settings during LangSmith configuration: %s", exc)

    if not os.getenv("LANGSMITH_PROJECT", "").strip():
        os.environ["LANGSMITH_PROJECT"] = DEFAULT_LANGSMITH_PROJECT
    return is_tracing_enabled()


@dataclass
class TraceRunHandle:
    """Mutable handle allowing traced blocks to attach sanitized outputs and metadata."""

    outputs: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def set_outputs(self, outputs: dict[str, Any]) -> None:
        cleaned = clean_trace_payload(outputs)
        if isinstance(cleaned, dict):
            self.outputs.update(cleaned)

    def add_metadata(self, **kwargs: Any) -> None:
        cleaned = clean_trace_payload(kwargs)
        if isinstance(cleaned, dict):
            self.metadata.update(cleaned)


@contextmanager
def trace_operation(
    name: str,
    *,
    run_type: str = "chain",
    inputs: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> Iterator[TraceRunHandle]:
    """Trace a synchronous operation in LangSmith with safe fallback on SDK errors."""
    handle = TraceRunHandle()
    started = time.perf_counter()
    if not configure_langsmith() or _langsmith_trace is None:
        yield handle
        return

    safe_inputs = clean_trace_payload(inputs or {})
    safe_metadata = clean_trace_payload(metadata or {})
    project_name = os.getenv("LANGSMITH_PROJECT", DEFAULT_LANGSMITH_PROJECT).strip() or DEFAULT_LANGSMITH_PROJECT

    run_cm = None
    run_obj = None
    try:
        run_cm = _langsmith_trace(
            name=name,
            run_type=run_type,
            inputs=safe_inputs if isinstance(safe_inputs, dict) else {"input": safe_inputs},
            metadata=safe_metadata if isinstance(safe_metadata, dict) else {},
            project_name=project_name,
        )
        run_obj = run_cm.__enter__()
    except Exception as exc:
        logger.warning("LangSmith trace start failed for '%s': %s", name, exc)
        yield handle
        return

    caught_exc: BaseException | None = None
    try:
        yield handle
    except BaseException as exc:
        caught_exc = exc
        raise
    finally:
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        try:
            end_kwargs: dict[str, Any] = {}
            outputs = {**handle.outputs, "duration_ms": duration_ms}
            if handle.metadata:
                outputs["trace_metadata"] = handle.metadata
            if caught_exc is not None:
                end_kwargs["error"] = clean_trace_text(f"{type(caught_exc).__name__}: {caught_exc}")
            end_kwargs["outputs"] = outputs
            if run_obj is not None and hasattr(run_obj, "end"):
                run_obj.end(**end_kwargs)
            if run_cm is not None:
                run_cm.__exit__(
                    type(caught_exc) if caught_exc else None,
                    caught_exc,
                    caught_exc.__traceback__ if caught_exc else None,
                )
        except Exception as exc:
            logger.warning("LangSmith trace finish failed for '%s': %s", name, exc)


def traced(
    name: str | None = None,
    *,
    run_type: str = "chain",
    redact_args: tuple[str, ...] = ("authenticated_user", "lecture_text", "file_bytes"),
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator to trace a function call in LangSmith with automatic redaction."""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        op_name = name or func.__name__

        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            raw_inputs: dict[str, Any] = {}
            if args:
                raw_inputs["arg_count"] = len(args)
            for key, val in kwargs.items():
                raw_inputs[key] = "[REDACTED_ARG]" if key in redact_args else val

            with trace_operation(op_name, run_type=run_type, inputs=raw_inputs) as span:
                result = func(*args, **kwargs)
                span.set_outputs({"result": result})
                return result

        return wrapper

    return decorator
