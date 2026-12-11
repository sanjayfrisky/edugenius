"""Generation node for the Two-Mark Q&A Agent subgraph."""

from typing import Any

from backend.ai.agents.short_qa_agent.state import ShortQAState
from backend.ai.llm_client import generate_response, generate_response_with_callback, stream_was_cancelled
from backend.utils import MAX_LECTURE_CHARS, logger, normalize_difficulty

SHORT_QA_PROMPT_TEMPLATE = """
You are Agent 3 (Two-Mark Q&A Agent) in an educational AI system.

Create concise two-mark short-answer questions and model answers using ONLY the supplied lecture or syllabus content.

Student difficulty level: {difficulty}

Return your response as valid JSON only.
Do not use Markdown code fences.

Use exactly this JSON structure:

{{
    "short_questions": [
        {{
            "question": "Short-answer question text",
            "answer": "Clear, concise two-mark model answer grounded in the source"
        }}
    ]
}}

Requirements:
1. Generate EXACTLY 5 unique two-mark short-answer questions with clear, concise model answers.
2. Adapt question complexity and phrasing to {difficulty} level.
3. Stay strictly grounded in the uploaded source material; do NOT invent facts.
4. Return valid JSON only, with no extra text.

LECTURE CONTENT:
{lecture_text}
"""


def generate_short_qa_node(state: ShortQAState) -> dict[str, Any]:
    """Invoke the LLM provider to generate 5 two-mark short-answer questions."""
    lecture_text = state.get("lecture_text", "")
    if not lecture_text or not lecture_text.strip():
        return {
            "raw_response": None,
            "short_qa_data": None,
            "short_qa_provider": None,
            "short_qa_error": "Two-Mark Q&A Agent received empty lecture content.",
        }

    level = normalize_difficulty(state.get("difficulty"))
    prompt = SHORT_QA_PROMPT_TEMPLATE.format(
        difficulty=level,
        lecture_text=lecture_text[:MAX_LECTURE_CHARS],
    )

    logger.info("Two-Mark Q&A Agent started (difficulty=%s).", level)
    stream_callback = state.get("stream_callback")
    if stream_callback and stream_was_cancelled(stream_callback):
        return {"raw_response": None, "short_qa_data": None, "short_qa_error": "Generation was stopped."}
    if stream_callback:
        stream_callback({"type": "agent_start", "agent": "Short-answer questions"})
        raw_response, error, provider = generate_response_with_callback(
            prompt,
            2000,
            lambda event: stream_callback({**event, "agent": "Short-answer questions"}),
        )
    else:
        raw_response, error, provider = generate_response(prompt, max_tokens=2000)

    if error or not raw_response:
        logger.error("Two-Mark Q&A Agent provider failure: %s", error)
        return {
            "raw_response": None,
            "short_qa_data": None,
            "short_qa_provider": provider,
            "short_qa_error": f"Two-Mark Q&A Agent failed: {error or 'Empty response.'}",
        }

    return {
        "raw_response": raw_response,
        "short_qa_provider": provider,
        "short_qa_error": None,
    }
