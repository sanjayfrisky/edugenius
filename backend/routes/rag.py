"""Authenticated RAG question-answer endpoint."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from backend.ai.rag.rag_chain import RAGChainError, answer_with_rag, stream_answer_with_rag
from backend.core.security import AuthenticatedUser, get_current_user
from backend.models.rag import RAGRequest, RAGResponse
from backend.utils.sse import encode_sse
from backend.utils.performance import timed_stream

router = APIRouter(prefix="/rag", tags=["RAG"])


def _stream_rag_answer(user: AuthenticatedUser, payload: RAGRequest):
    try:
        events = timed_stream(stream_answer_with_rag(
            user,
            payload.question,
            document_id=payload.document_id,
            top_k=payload.top_k,
            difficulty=payload.difficulty,
        ), log_llm_generation=False)
        for event in events:
            yield encode_sse(event)
            if event.get("type") in {"done", "error"}:
                return
    except Exception:
        yield encode_sse({"type": "error", "error": "The RAG response stream was interrupted."})


@router.post("/ask", response_model=RAGResponse)
def ask_rag(
    payload: RAGRequest,
    authenticated_user: AuthenticatedUser = Depends(get_current_user),
) -> RAGResponse:
    """Answer using the user's indexed study chunks and return citations."""
    if payload.stream:
        return StreamingResponse(
            _stream_rag_answer(authenticated_user, payload),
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
