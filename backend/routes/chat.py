"""Q&A chat endpoint grounded in study material."""

import os
import time

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from backend.ai.llm_client import generate_response, stream_response
from backend.core.security import AuthenticatedUser, get_current_user
from backend.models.chat import ChatRequest, ChatResponse
from backend.utils import MAX_LECTURE_CHARS, normalize_difficulty
from backend.utils.sse import encode_sse
from backend.utils.performance import log_stage, measure_stage, timed_stream

router = APIRouter()


def _preferred_chat_order() -> str | None:
    """Return an optional chat-only provider priority without changing defaults."""
    return os.getenv("CHAT_AI_PROVIDER_ORDER", "").strip() or None


def _stream_chat_answer(prompt: str, provider_order: str | None = None):
    try:
        if provider_order:
            source = stream_response(prompt, max_tokens=1500, provider_order=provider_order)
        else:
            source = stream_response(prompt, max_tokens=1500)
        events = timed_stream(source)
        for event in events:
            yield encode_sse(event)
            if event.get("type") in {"done", "error"}:
                return
    except Exception:
        yield encode_sse({"type": "error", "error": "The response stream was interrupted."})

_GROUNDED_PROMPT_TEMPLATE = """You are an educational Q&A tutor.
Answer the student's question using ONLY the provided study context.
Adapt your explanation to {difficulty} level. If the answer is not in the context, state that clearly.

STUDY CONTEXT:
{context}

STUDENT QUESTION:
{question}
"""

_GENERAL_PROMPT_TEMPLATE = """You are EduGenius AI, a helpful educational study tutor.
Answer the student's question clearly, accurately, and concisely.
Adapt your explanation to {difficulty} level.

STUDENT QUESTION:
{question}
"""


@router.post("/chat", response_model=ChatResponse)
def chat_qa(
    payload: ChatRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
):
    """Answer a student's question (grounded in study context when provided)."""
    if not payload.question.strip():
        raise HTTPException(
            status_code=400,
            detail="A question is required.",
        )

    intent_started = time.perf_counter()
    context = payload.context.strip()
    intent = "document_context" if context else "general_chat"
    log_stage(
        "intent_classification",
        (time.perf_counter() - intent_started) * 1000,
    )
    level = normalize_difficulty(payload.difficulty)
    if intent == "document_context":
        prompt = _GROUNDED_PROMPT_TEMPLATE.format(
            difficulty=level,
            context=context[:MAX_LECTURE_CHARS],
            question=payload.question.strip(),
        )
    else:
        prompt = _GENERAL_PROMPT_TEMPLATE.format(
            difficulty=level,
            question=payload.question.strip(),
        )
    if payload.stream:
        return StreamingResponse(
            _stream_chat_answer(prompt, _preferred_chat_order()),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
            },
        )
    with measure_stage("total_response_generation"):
        with measure_stage("llm_generation"):
            preferred_order = _preferred_chat_order()
            if preferred_order:
                answer, error, provider = generate_response(
                    prompt,
                    max_tokens=1500,
                    provider_order=preferred_order,
                )
            else:
                answer, error, provider = generate_response(prompt, max_tokens=1500)
    if error or not answer:
        raise HTTPException(
            status_code=502,
            detail=error or "Failed to generate an answer.",
        )

    return ChatResponse(answer=answer.strip(), provider=provider or "Unknown")
