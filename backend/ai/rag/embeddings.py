"""Gemini text embeddings for RAG documents and user queries."""

from collections import OrderedDict
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import os
import re
import threading
import time
from typing import Any, Sequence

from google import genai
from google.genai import types

from backend.core.config import get_settings
from backend.utils.logger import logger
from backend.utils.performance import current_request_id, measure_stage

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 768
DEFAULT_MAX_RETRIES = 3
DEFAULT_RETRY_DELAY_SECONDS = 0.5
_MAX_CACHE_ENTRIES = 2048

_CACHE_LOCK = threading.Lock()
_EMBEDDING_CACHE: OrderedDict[tuple[str, str, str], list[float]] = OrderedDict()
_EMBEDDING_LOCK = threading.BoundedSemaphore(
    max(1, min(int(os.getenv("EMBEDDING_MAX_CONCURRENCY", "2") or "2"), 8))
)
_METRICS_LOCK = threading.Lock()
_EMBEDDING_METRICS: dict[str, Any] = {
    "requests": 0,
    "cache_hits": 0,
    "estimated_tokens": 0,
    "rate_limit_hits": 0,
    "last_reset_at": None,
}


class EmbeddingGenerationError(RuntimeError):
    """Raised when Gemini cannot produce a valid embedding."""


@lru_cache(maxsize=4)
def _get_embedding_client(api_key: str) -> Any:
    """Reuse a single Gemini client per API key for embedding requests."""
    return genai.Client(api_key=api_key)


def clear_embedding_cache() -> None:
    """Clear cached embedding vectors, clients, and counters (for tests/reset)."""
    with _CACHE_LOCK:
        _EMBEDDING_CACHE.clear()
    _get_embedding_client.cache_clear()
    with _METRICS_LOCK:
        _EMBEDDING_METRICS.update(
            {
                "requests": 0,
                "cache_hits": 0,
                "estimated_tokens": 0,
                "rate_limit_hits": 0,
                "last_reset_at": None,
            }
        )


def get_embedding_metrics() -> dict[str, Any]:
    """Return a snapshot of dedicated embedding request and token metrics."""
    with _METRICS_LOCK:
        return dict(_EMBEDDING_METRICS)


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 2) // 3)


def _classify_embedding_error(exc: Exception) -> tuple[str, int | None, str | None]:
    response = getattr(exc, "response", None)
    status = getattr(exc, "status_code", None) or getattr(response, "status_code", None) or getattr(exc, "code", None)
    message = str(exc).casefold()
    reset_at: str | None = None
    if re.search(r"per[ _-]?day|daily|rpd", message):
        category = "daily_quota"
    elif status == 429 or "rate_limit" in message or "resource_exhausted" in message or "quota" in message:
        category = "rate_limit"
        match = re.search(r"(?:try again in|retry after|retry\s*delay)\s*[:=]?\s*([0-9.]+)\s*s", message)
        if match:
            reset_at = datetime.fromtimestamp(time.time() + float(match.group(1)), timezone.utc).isoformat()
    elif status in {401, 403}:
        category = "authentication"
    elif status == 504 or isinstance(exc, TimeoutError) or "timed out" in message:
        category = "timeout"
    elif status in {500, 502, 503}:
        category = "provider_unavailable"
    else:
        category = "provider_error"
    return category, int(status) if isinstance(status, int) else None, reset_at


def _validate_embedding(values: Sequence[float] | None) -> list[float]:
    if values is None:
        raise EmbeddingGenerationError("Gemini returned no embedding values.")
    result = [float(value) for value in values]
    if len(result) != EMBEDDING_DIMENSIONS:
        raise EmbeddingGenerationError(
            f"Expected a {EMBEDDING_DIMENSIONS}-dimension embedding; received {len(result)}."
        )
    return result


def _resolve_client(client: Any | None) -> Any:
    if client is not None:
        return client
    api_key = get_settings().gemini_api_key
    if not api_key:
        raise EmbeddingGenerationError("GEMINI_API_KEY is not configured.")
    return _get_embedding_client(api_key)


def _cache_get(key: tuple[str, str, str]) -> list[float] | None:
    with _CACHE_LOCK:
        cached = _EMBEDDING_CACHE.get(key)
        if cached is not None:
            _EMBEDDING_CACHE.move_to_end(key)
            return list(cached)
    return None


def _cache_put(key: tuple[str, str, str], vector: list[float]) -> None:
    with _CACHE_LOCK:
        _EMBEDDING_CACHE[key] = list(vector)
        _EMBEDDING_CACHE.move_to_end(key)
        while len(_EMBEDDING_CACHE) > _MAX_CACHE_ENTRIES:
            _EMBEDDING_CACHE.popitem(last=False)


def _prepare_embedding_inputs(
    texts: Sequence[str], task_type: str
) -> tuple[list[list[float] | None], list[str], list[tuple[str, str, str]], dict[tuple[str, str, str], list[int]], int]:
    """Normalize input and split cached, duplicate, and uncached entries."""
    normalized: list[str] = []
    keys: list[tuple[str, str, str]] = []
    for text in texts:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text must contain non-whitespace characters")
        cleaned = text.strip()
        normalized.append(cleaned)
        keys.append((_content_hash(cleaned), EMBEDDING_MODEL, task_type))

    results: list[list[float] | None] = [None] * len(normalized)
    indices: dict[tuple[str, str, str], list[int]] = {}
    uncached: list[str] = []
    uncached_keys: list[tuple[str, str, str]] = []
    cache_hits = 0
    for idx, (cleaned, key) in enumerate(zip(normalized, keys)):
        cached = _cache_get(key)
        if cached is not None:
            results[idx] = cached
            cache_hits += 1
        elif key not in indices:
            indices[key] = [idx]
            uncached.append(cleaned)
            uncached_keys.append(key)
        else:
            indices[key].append(idx)
            cache_hits += 1
    if cache_hits:
        with _METRICS_LOCK:
            _EMBEDDING_METRICS["cache_hits"] += cache_hits
    return results, uncached, uncached_keys, indices, cache_hits


def _request_embeddings(
    client: Any, contents: str | list[str], task_type: str, *,
    cache_hits: int, estimated_tokens: int, retry_count: int,
) -> Any:
    """Make one instrumented Gemini embedding request."""
    metrics = {"batch_size": len(contents) if isinstance(contents, list) else 1, "cache_hits": cache_hits}
    with measure_stage(
        "embedding_api_request", provider="Gemini", model=EMBEDDING_MODEL,
        estimated_input_tokens=estimated_tokens, retry_count=retry_count, metrics=metrics
    ) as stage:
        try:
            return client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=contents,
                config=types.EmbedContentConfig(
                    task_type=task_type, output_dimensionality=EMBEDDING_DIMENSIONS
                ),
            )
        except Exception as exc:
            category, _, _ = _classify_embedding_error(exc)
            metrics["rate_limit_event"] = category in {"rate_limit", "daily_quota"}
            stage.fail("RateLimit" if metrics["rate_limit_event"] else type(exc).__name__)
            raise


def _fill_embedding_results(
    response: Any,
    uncached: list[str],
    keys: list[tuple[str, str, str]],
    indices: dict[tuple[str, str, str], list[int]],
    results: list[list[float] | None],
) -> None:
    embeddings = getattr(response, "embeddings", None)
    if not embeddings or len(embeddings) != len(uncached):
        raise EmbeddingGenerationError("Gemini returned an unexpected number of embeddings.")
    for key, item in zip(keys, embeddings):
        vector = _validate_embedding(getattr(item, "values", None))
        _cache_put(key, vector)
        for target_idx in indices[key]:
            results[target_idx] = list(vector)


def embed_text(
    text: str,
    *,
    task_type: str = "RETRIEVAL_DOCUMENT",
    max_retries: int = DEFAULT_MAX_RETRIES,
    retry_delay_seconds: float = DEFAULT_RETRY_DELAY_SECONDS,
    client: Any | None = None,
    document_id: str | None = None,
) -> list[float]:
    """Embed one text using Gemini with a guaranteed 768-value result.

    Use ``RETRIEVAL_DOCUMENT`` for stored chunks and ``RETRIEVAL_QUERY`` for
    questions. ``client`` is injectable to keep unit tests offline.
    """
    return embed_texts(
        [text],
        task_type=task_type,
        max_retries=max_retries,
        retry_delay_seconds=retry_delay_seconds,
        client=client,
        document_id=document_id,
    )[0]


def embed_texts(
    texts: Sequence[str],
    *,
    task_type: str = "RETRIEVAL_DOCUMENT",
    max_retries: int = DEFAULT_MAX_RETRIES,
    retry_delay_seconds: float = DEFAULT_RETRY_DELAY_SECONDS,
    client: Any | None = None,
    document_id: str | None = None,
) -> list[list[float]]:
    """Embed multiple texts in a single batched Gemini call with content-hash caching."""
    if max_retries < 1:
        raise ValueError("max_retries must be at least one")
    if retry_delay_seconds < 0:
        raise ValueError("retry_delay_seconds cannot be negative")
    if not texts:
        return []

    results, uncached_texts, uncached_keys, uncached_indices, cache_hits = _prepare_embedding_inputs(texts, task_type)

    if not uncached_texts:
        return [vec for vec in results if vec is not None]

    resolved_client = _resolve_client(client)
    request_id = current_request_id()
    est_tokens = sum(_estimate_tokens(item) for item in uncached_texts)
    contents_arg: str | list[str] = uncached_texts[0] if len(uncached_texts) == 1 else uncached_texts
    last_error: Exception | None = None
    started = time.perf_counter()

    for attempt in range(max_retries):
        try:
            with _EMBEDDING_LOCK:
                response = _request_embeddings(
                    resolved_client, contents_arg, task_type, cache_hits=cache_hits,
                    estimated_tokens=est_tokens, retry_count=attempt,
                )
            _fill_embedding_results(response, uncached_texts, uncached_keys, uncached_indices, results)

            with _METRICS_LOCK:
                _EMBEDDING_METRICS["requests"] += 1
                _EMBEDDING_METRICS["estimated_tokens"] += est_tokens
            logger.info(
                "embedding_request request_id=%s document_id_present=%s provider=Gemini model=%s task_type=%s batch_size=%d cache_hits=%d input_tokens_est=%d duration_ms=%.2f retry_count=%d http_status=200 rate_limit_category=none reset_at=none status=success",
                request_id,
                bool(document_id),
                EMBEDDING_MODEL,
                task_type,
                len(uncached_texts),
                cache_hits,
                est_tokens,
                (time.perf_counter() - started) * 1000,
                attempt,
            )
            return [vec for vec in results if vec is not None]
        except EmbeddingGenerationError:
            raise
        except Exception as exc:
            last_error = exc
            category, http_status, reset_at = _classify_embedding_error(exc)
            if category in {"rate_limit", "daily_quota"}:
                with _METRICS_LOCK:
                    _EMBEDDING_METRICS["rate_limit_hits"] += 1
                    _EMBEDDING_METRICS["last_reset_at"] = reset_at
            retryable = category not in {"authentication", "daily_quota"}
            logger.warning(
                "embedding_request request_id=%s document_id_present=%s provider=Gemini model=%s task_type=%s batch_size=%d cache_hits=%d input_tokens_est=%d duration_ms=%.2f retry_count=%d http_status=%s rate_limit_category=%s reset_at=%s status=failure",
                request_id,
                bool(document_id),
                EMBEDDING_MODEL,
                task_type,
                len(uncached_texts),
                cache_hits,
                est_tokens,
                (time.perf_counter() - started) * 1000,
                attempt,
                http_status,
                category,
                reset_at,
            )
            if not retryable or attempt + 1 >= max_retries:
                break
            time.sleep(retry_delay_seconds * (2**attempt))

    # Do not include provider exception text: SDK errors can contain request details.
    raise EmbeddingGenerationError(
        f"Gemini embedding request failed after {max_retries} attempt(s)."
    ) from last_error
