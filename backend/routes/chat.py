"""Q&A chat endpoint grounded in study material."""

from fastapi import APIRouter, Depends, HTTPException

from backend.ai.llm_client import generate_response
from backend.core.security import AuthenticatedUser, get_current_user
from backend.models.chat import ChatRequest, ChatResponse
from backend.utils import MAX_LECTURE_CHARS, normalize_difficulty

router = APIRouter()

_QA_PROMPT_TEMPLATE = """You are an educational Q&A tutor.
Answer the student's question using ONLY the provided study context.
Adapt your explanation to {difficulty} level. If the answer is not in the context, state that clearly.

STUDY CONTEXT:
{context}

STUDENT QUESTION:
{question}
"""


@router.post("/chat", response_model=ChatResponse)
def chat_qa(
    payload: ChatRequest,
    _user: AuthenticatedUser = Depends(get_current_user),
):
    """Answer a student's question grounded in the provided study context."""
    if not payload.question.strip() or not payload.context.strip():
        raise HTTPException(
            status_code=400,
            detail="Both question and context are required.",
        )

    level = normalize_difficulty(payload.difficulty)
    prompt = _QA_PROMPT_TEMPLATE.format(
        difficulty=level,
        context=payload.context[:MAX_LECTURE_CHARS],
        question=payload.question.strip(),
    )
    answer, error, provider = generate_response(prompt, max_tokens=1500)
    if error or not answer:
        raise HTTPException(
            status_code=502,
            detail=error or "Failed to generate an answer.",
        )

    return ChatResponse(answer=answer.strip(), provider=provider or "Unknown")
