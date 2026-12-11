"""Q&A chat endpoint grounded in study material."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from backend.ai.llm_client import generate_response, stream_response
from backend.core.security import AuthenticatedUser, get_current_user
from backend.models.chat import ChatRequest, ChatResponse
from backend.utils import MAX_LECTURE_CHARS, normalize_difficulty
from backend.utils.sse import encode_sse

router = APIRouter()


def _stream_chat_answer(prompt: str):
    try:
        for event in stream_response(prompt, max_tokens=1500):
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

    level = normalize_difficulty(payload.difficulty)
    context = payload.context.strip()
    if context:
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
            _stream_chat_answer(prompt),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
            },
        )
    answer, error, provider = generate_response(prompt, max_tokens=1500)
    if error or not answer:
        raise HTTPException(
            status_code=502,
            detail=error or "Failed to generate an answer.",
        )

    return ChatResponse(answer=answer.strip(), provider=provider or "Unknown")
