"""Authenticated RAG question-answer endpoint."""

import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from backend.ai.rag.rag_chain import RAGChainError, answer_with_rag, stream_answer_with_rag
from backend.core.security import AuthenticatedUser, get_current_user
from backend.models.rag import RAGRequest, RAGResponse
from backend.utils.sse import encode_sse
from backend.utils.performance import current_request_id, timed_stream
from modules.ai_generator import RateLimitBackendError, UserRateLimitError, enforce_user_rate_limit

router = APIRouter(prefix="/rag", tags=["RAG"])
logger = logging.getLogger("edugenius.rag")


def _rag_error_category(error: Exception, stage: str) -> str:
    """Return a safe coarse category without logging provider error contents."""
    response = getattr(error, "response", None)
    status_code = getattr(error, "status_code", None) or getattr(response, "status_code", None)
    error_type = type(error).__name__.casefold()
    if status_code == 429:
        return "rate_limit"
    if status_code in {401, 403}:
        return "authentication_or_authorization"
    if "timeout" in error_type or isinstance(error, TimeoutError):
        return "timeout"
    if stage in {"query_embedding", "vector_retrieval"}:
        return "retrieval_failure"
    if stage == "context_preparation":
        return "context_preparation_failure"
    if stage in {"generation_start", "generation_streaming"}:
        return "generation_failure"
    return "internal_failure"


def _log_rag_stage(request_id: str, stage: str, status: str = "started") -> None:
    logger.info("rag_stream request_id=%s stage=%s status=%s", request_id, stage, status)


def _stream_rag_answer(user: AuthenticatedUser, payload: RAGRequest, request_id: str):
    current_stage = "request_received"

    def mark_stage(stage: str) -> None:
        nonlocal current_stage
        current_stage = stage
        _log_rag_stage(request_id, stage)

    try:
        events = timed_stream(stream_answer_with_rag(
            user,
            payload.question,
            document_id=payload.document_id,
            top_k=payload.top_k,
            difficulty=payload.difficulty,
            stage_callback=mark_stage,
        ), log_llm_generation=False)
        for event in events:
            if event.get("type") == "error":
                logger.warning(
                    "rag_stream request_id=%s stage=%s status=failure error_category=provider_stream_error",
                    request_id,
                    current_stage,
                )
            yield encode_sse(event)
            if event.get("type") in {"done", "error"}:
                return
    except Exception as exc:
        logger.error(
            "rag_stream request_id=%s stage=%s status=failure exception_type=%s error_category=%s",
            request_id,
            current_stage,
            type(exc).__name__,
            _rag_error_category(exc, current_stage),
        )
        yield encode_sse({"type": "error", "error": "The RAG response stream was interrupted."})


@router.post("/ask", response_model=RAGResponse)
def ask_rag(
    payload: RAGRequest,
    authenticated_user: AuthenticatedUser = Depends(get_current_user),
) -> RAGResponse:
    """Answer using the user's indexed study chunks and return citations."""
    request_id = current_request_id()
    _log_rag_stage(request_id, "request_received")
    try:
        enforce_user_rate_limit(authenticated_user)
    except UserRateLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc
    except RateLimitBackendError as exc:
        raise HTTPException(status_code=503, detail="Rate limiting is temporarily unavailable.") from exc
    if payload.stream:
        return StreamingResponse(
            _stream_rag_answer(authenticated_user, payload, request_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
        )
    try:
        result = answer_with_rag(
            authenticated_user,
            payload.question,
            document_id=payload.document_id,
            top_k=payload.top_k,
            difficulty=payload.difficulty,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RAGChainError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return RAGResponse.model_validate(result)
