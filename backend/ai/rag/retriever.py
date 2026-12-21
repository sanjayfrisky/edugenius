"""Authenticated semantic retrieval for document chunks."""

import logging
import re
from typing import Any, Callable

from backend.ai.rag.embeddings import EMBEDDING_DIMENSIONS, embed_text
from backend.ai.rag.schemas import RetrievedChunk
from backend.core.tracing import trace_operation
from backend.db.client import get_user_supabase_client
from backend.utils.performance import current_request_id, measure_stage

MATCH_CHUNKS_RPC = "match_document_chunks"
DEFAULT_TOP_K = 5
MAX_TOP_K = 100
logger = logging.getLogger("edugenius.rag.retrieval")


class RetrievalError(RuntimeError):
    """Raised when semantic retrieval cannot return valid results."""


def _extract_supabase_error_fields(error: Exception) -> dict[str, str | int | None]:
    """Extract allowlisted structured fields without using exception text."""
    code = getattr(error, "code", None)
    if not isinstance(code, str):
        code = getattr(error, "error_code", None)
    safe_code = code.strip().upper() if isinstance(code, str) else None
    if not safe_code or not re.fullmatch(r"[A-Z0-9_-]{1,32}", safe_code):
        safe_code = None

    response = getattr(error, "response", None)
    status = getattr(error, "status_code", None)
    if status is None:
        status = getattr(response, "status_code", None)
    if status is None:
        status = getattr(error, "status", None)
    try:
        http_status = int(status)
    except (TypeError, ValueError):
        http_status = None
    if http_status is not None and not 100 <= http_status <= 599:
        http_status = None

    exception_class = type(error).__name__
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", exception_class):
        exception_class = "UnknownException"
    return {
        "error_code": safe_code,
        "http_status": http_status,
        "exception_class": exception_class,
        "request_id": current_request_id(),
    }


def _call_match_rpc(authenticated_user: Any, params: dict[str, Any]) -> list[dict[str, Any]]:
    client = get_user_supabase_client(authenticated_user)
    response = client.rpc(MATCH_CHUNKS_RPC, params).execute()
    return response.data or []


def retrieve_chunks(
    authenticated_user: Any,
    query: str,
    *,
    top_k: int = DEFAULT_TOP_K,
    similarity_threshold: float = 0.0,
    document_id: str | None = None,
    embedding_fn: Callable[..., list[float]] = embed_text,
    rpc_fn: Callable[..., list[dict[str, Any]]] = _call_match_rpc,
    stage_callback: Callable[[str], None] | None = None,
) -> list[RetrievedChunk]:
    """Embed a question and retrieve its nearest owner-visible chunks.

    The SQL RPC enforces ``auth.uid()`` independently of this Python layer.
    Pass a document ID to limit search to one selected study document.
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must contain non-whitespace characters")
    if not 1 <= top_k <= MAX_TOP_K:
        raise ValueError(f"top_k must be between 1 and {MAX_TOP_K}")
    if not -1.0 <= similarity_threshold <= 1.0:
        raise ValueError("similarity_threshold must be between -1 and 1")

    with trace_operation(
        "rag_retrieve_chunks",
        run_type="retriever",
        inputs={
            "query": query.strip(),
            "top_k": top_k,
            "similarity_threshold": similarity_threshold,
            "document_id": document_id,
        },
    ) as span:
        try:
            if stage_callback:
                stage_callback("query_embedding")
            with measure_stage(
                "retrieval_query_embedding", provider="Gemini", model="gemini-embedding-001",
                metrics={"batch_size": 1},
            ):
                vector = embedding_fn(query.strip(), task_type="RETRIEVAL_QUERY")
        except Exception as exc:
            raise RetrievalError("Could not embed the search query.") from exc
        if len(vector) != EMBEDDING_DIMENSIONS:
            raise RetrievalError(f"Query embedding must contain {EMBEDDING_DIMENSIONS} values.")

        params: dict[str, Any] = {
            "query_embedding": vector,
            "match_count": top_k,
            "similarity_threshold": similarity_threshold,
            "filter_document_id": document_id,
        }
        if stage_callback:
            stage_callback("vector_retrieval")
        retrieval_metrics = {"retrieved_chunk_count": 0}
        try:
            with measure_stage("supabase_retrieval", metrics=retrieval_metrics):
                rows = rpc_fn(authenticated_user, params)
                retrieval_metrics["retrieved_chunk_count"] = len(rows)
        except Exception as exc:
            fields = _extract_supabase_error_fields(exc)
            logger.error(
                "supabase_vector_rpc_failure request_id=%s error_code=%s http_status=%s exception_class=%s",
                fields["request_id"],
                fields["error_code"] or "unavailable",
                fields["http_status"] or "unavailable",
                fields["exception_class"],
            )
            raise RetrievalError("Semantic retrieval failed.") from exc

        try:
            chunks = [RetrievedChunk.model_validate(row) for row in rows]
            span.set_outputs({"chunk_count": len(chunks)})
            return chunks
        except Exception as exc:
            raise RetrievalError("Semantic retrieval failed.") from exc
