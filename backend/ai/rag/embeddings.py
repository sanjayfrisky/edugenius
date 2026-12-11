"""Gemini text embeddings for RAG documents and user queries."""

import time
from typing import Any, Sequence

from google import genai
from google.genai import types

from backend.core.config import get_settings

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 768
DEFAULT_MAX_RETRIES = 3
DEFAULT_RETRY_DELAY_SECONDS = 0.5


class EmbeddingGenerationError(RuntimeError):
    """Raised when Gemini cannot produce a valid embedding."""


def _validate_embedding(values: Sequence[float] | None) -> list[float]:
    if values is None:
        raise EmbeddingGenerationError("Gemini returned no embedding values.")
    result = [float(value) for value in values]
    if len(result) != EMBEDDING_DIMENSIONS:
        raise EmbeddingGenerationError(
            f"Expected a {EMBEDDING_DIMENSIONS}-dimension embedding; received {len(result)}."
        )
    return result


def embed_text(
    text: str,
    *,
    task_type: str = "RETRIEVAL_DOCUMENT",
    max_retries: int = DEFAULT_MAX_RETRIES,
    retry_delay_seconds: float = DEFAULT_RETRY_DELAY_SECONDS,
    client: Any | None = None,
) -> list[float]:
    """Embed one text using Gemini with a guaranteed 768-value result.

    Use ``RETRIEVAL_DOCUMENT`` for stored chunks and ``RETRIEVAL_QUERY`` for
    questions. ``client`` is injectable to keep unit tests offline.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must contain non-whitespace characters")
    if max_retries < 1:
        raise ValueError("max_retries must be at least one")
    if retry_delay_seconds < 0:
        raise ValueError("retry_delay_seconds cannot be negative")

    if client is None:
        api_key = get_settings().gemini_api_key
        if not api_key:
            raise EmbeddingGenerationError("GEMINI_API_KEY is not configured.")
        client = genai.Client(api_key=api_key)

    last_error: Exception | None = None
    for attempt in range(max_retries):
        try:
            response = client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=text.strip(),
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=EMBEDDING_DIMENSIONS,
                ),
            )
            embeddings = getattr(response, "embeddings", None)
            if not embeddings:
                raise EmbeddingGenerationError("Gemini returned no embedding result.")
            return _validate_embedding(getattr(embeddings[0], "values", None))
        except EmbeddingGenerationError:
            raise
        except Exception as exc:
            last_error = exc
            if attempt + 1 < max_retries:
                time.sleep(retry_delay_seconds * (2**attempt))

    # Do not include provider exception text: SDK errors can contain request details.
    raise EmbeddingGenerationError(
        f"Gemini embedding request failed after {max_retries} attempt(s)."
    ) from last_error


def embed_texts(
    texts: Sequence[str],
    *,
    task_type: str = "RETRIEVAL_DOCUMENT",
    max_retries: int = DEFAULT_MAX_RETRIES,
    retry_delay_seconds: float = DEFAULT_RETRY_DELAY_SECONDS,
    client: Any | None = None,
) -> list[list[float]]:
    """Embed multiple texts individually; batching orchestration is Phase 5."""
    return [
        embed_text(
            text,
            task_type=task_type,
            max_retries=max_retries,
            retry_delay_seconds=retry_delay_seconds,
            client=client,
        )
        for text in texts
    ]
