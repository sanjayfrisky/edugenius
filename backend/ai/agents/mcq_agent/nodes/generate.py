"""Generation node for the MCQ Agent subgraph."""

from typing import Any

from backend.ai.agents.mcq_agent.state import MCQState
from backend.ai.llm_client import generate_response, generate_response_with_callback, stream_was_cancelled
from backend.utils import MAX_LECTURE_CHARS, logger, normalize_difficulty

MAX_MCQ_GENERATION_ATTEMPTS = 3

MCQ_PROMPT_TEMPLATE = """
You are Agent 2 (MCQ Generation Agent) in an educational AI system.

Create multiple-choice assessment questions using ONLY the supplied lecture or syllabus content.

Student difficulty level: {difficulty}

Return your response as valid JSON only.
Do not use Markdown code fences.

Use exactly this JSON structure:

{{
    "mcqs": [
        {{
            "question": "Question text",
            "options": {{
                "A": "Option A",
                "B": "Option B",
                "C": "Option C",
                "D": "Option D"
            }},
            "answer": "A",
            "explanation": "Clear explanation of why A is correct"
        }}
    ]
}}

Requirements:
1. Generate EXACTLY {question_count} NEW unique MCQs (no duplicate or reworded identical questions).
2. Do not repeat or rephrase any question in the existing list below.
3. Every MCQ must have four options: A, B, C, and D.
4. Every MCQ must include the correct answer key ("A", "B", "C", or "D") and an explanation.
5. Adapt question complexity and phrasing to {difficulty} level.
6. Stay strictly grounded in the uploaded source material; do NOT invent facts.
7. Return valid JSON only, with no extra text.

EXISTING QUESTIONS TO AVOID:
{previous_questions}

LECTURE CONTENT:
{lecture_text}
"""


def generate_mcqs_node(state: MCQState) -> dict[str, Any]:
    """Invoke the LLM provider to generate 20 unique MCQs."""
    lecture_text = state.get("lecture_text", "")
    if not lecture_text or not lecture_text.strip():
        return {
            "raw_response": None,
            "mcqs_data": None,
            "mcq_provider": None,
            "mcq_error": "MCQ Agent received empty lecture content.",
        }

    level = normalize_difficulty(state.get("difficulty"))
    existing_mcqs = state.get("mcqs_data") or []
    question_count = max(20 - len(existing_mcqs), 0)
    if question_count == 0:
        return {"raw_response": None}

    previous_questions = (
        "\n".join(f"- {mcq['question']}" for mcq in existing_mcqs)
        if existing_mcqs
        else "None. This is the initial set."
    )
    prompt = MCQ_PROMPT_TEMPLATE.format(
        difficulty=level,
        question_count=question_count,
        previous_questions=previous_questions,
        lecture_text=lecture_text[:MAX_LECTURE_CHARS],
    )

    attempts = state.get("generation_attempts", 0) + 1
    logger.info(
        "MCQ Generation Agent started (difficulty=%s, requested=%d, attempt=%d).",
        level,
        question_count,
        attempts,
    )
    stream_callback = state.get("stream_callback")
    if stream_callback and stream_was_cancelled(stream_callback):
        return {"raw_response": None, "mcqs_data": None, "mcq_error": "Generation was stopped."}
    if stream_callback:
        stream_callback({"type": "agent_start", "agent": "Multiple-choice questions", "attempt": attempts})
        raw_response, error, provider = generate_response_with_callback(
            prompt,
            5000,
            lambda event: stream_callback({**event, "agent": "Multiple-choice questions", "attempt": attempts}),
        )
    else:
        raw_response, error, provider = generate_response(prompt, max_tokens=5000)

    if error or not raw_response:
        logger.error("MCQ Generation Agent provider failure: %s", error)
        return {
            "raw_response": None,
            "mcqs_data": None,
            "mcq_provider": provider,
            "mcq_error": f"MCQ Generation Agent failed: {error or 'Empty response.'}",
            "generation_attempts": attempts,
        }

    return {
        "raw_response": raw_response,
        "mcq_provider": provider,
        "mcq_error": None,
        "generation_attempts": attempts,
    }
