"""Generation node for the MCQ Agent subgraph."""

from typing import Any

from backend.ai.agents.mcq_agent.state import MCQState
from backend.ai.llm_client import generate_response
from backend.utils import MAX_LECTURE_CHARS, logger, normalize_difficulty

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
1. Generate EXACTLY 20 unique MCQs (no duplicate or reworded identical questions).
2. Every MCQ must have four options: A, B, C, and D.
3. Every MCQ must include the correct answer key ("A", "B", "C", or "D") and an explanation.
4. Adapt question complexity and phrasing to {difficulty} level.
5. Stay strictly grounded in the uploaded source material; do NOT invent facts.
6. Return valid JSON only, with no extra text.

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
    prompt = MCQ_PROMPT_TEMPLATE.format(
        difficulty=level,
        lecture_text=lecture_text[:MAX_LECTURE_CHARS],
    )

    logger.info("MCQ Generation Agent started (difficulty=%s).", level)
    raw_response, error, provider = generate_response(prompt, max_tokens=5000)

    if error or not raw_response:
        logger.error("MCQ Generation Agent provider failure: %s", error)
        return {
            "raw_response": None,
            "mcqs_data": None,
            "mcq_provider": provider,
            "mcq_error": f"MCQ Generation Agent failed: {error or 'Empty response.'}",
        }

    return {
        "raw_response": raw_response,
        "mcq_provider": provider,
        "mcq_error": None,
    }
