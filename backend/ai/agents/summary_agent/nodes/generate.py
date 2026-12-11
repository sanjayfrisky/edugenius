"""Generation node for the Summary Notes Agent subgraph."""

from typing import Any

from backend.ai.agents.summary_agent.state import SummaryState
from backend.ai.llm_client import generate_response, generate_response_with_callback, stream_was_cancelled
from backend.utils import MAX_LECTURE_CHARS, logger, normalize_difficulty

SUMMARY_PROMPT_TEMPLATE = """
You are Agent 1 (Summary Notes Agent) in an educational AI system.

Analyze ONLY the supplied lecture or syllabus content and create structured,
well-organized study notes, a key terms glossary, and a suggested study order.

Student difficulty level: {difficulty}

Return your response as valid JSON only.
Do not use Markdown code fences.

Use exactly this JSON structure:

{{
    "sections": [
        {{
            "heading": "Main Topic Heading",
            "overview": "Brief 1-2 sentence explanation of this topic",
            "subheadings": [
                {{
                    "title": "Subtopic Title",
                    "points": [
                        "Clear explanation or key takeaway grounded in the source"
                    ]
                }}
            ]
        }}
    ],
    "summary": [
        "Concise high-level summary point 1",
        "Concise high-level summary point 2"
    ],
    "glossary": [
        {{
            "term": "Important term",
            "definition": "Clear definition grounded in the lecture"
        }}
    ],
    "study_order": [
        "First topic to study",
        "Second topic to study"
    ]
}}

Requirements:
1. Organize the material logically using clear headings and subheadings.
2. Explain important concepts clearly and adapt vocabulary to {difficulty} level.
3. Stay strictly grounded in the uploaded source material; do NOT invent facts.
4. Include a comprehensive summary list, key terms glossary, and logical study order.
5. Return valid JSON only, with no extra text.

LECTURE CONTENT:
{lecture_text}
"""


def generate_summary_node(state: SummaryState) -> dict[str, Any]:
    """Invoke the LLM provider to generate structured summary notes."""
    lecture_text = state.get("lecture_text", "")
    if not lecture_text or not lecture_text.strip():
        return {
            "raw_response": None,
            "summary_data": None,
            "summary_provider": None,
            "summary_error": "Summary Agent received empty lecture content.",
        }

    level = normalize_difficulty(state.get("difficulty"))
    prompt = SUMMARY_PROMPT_TEMPLATE.format(
        difficulty=level,
        lecture_text=lecture_text[:MAX_LECTURE_CHARS],
    )

    logger.info("Summary Notes Agent started (difficulty=%s).", level)
    stream_callback = state.get("stream_callback")
    if stream_callback and stream_was_cancelled(stream_callback):
        return {"raw_response": None, "summary_data": None, "summary_error": "Generation was stopped."}
    if stream_callback:
        stream_callback({"type": "agent_start", "agent": "Summary notes"})
        raw_response, error, provider = generate_response_with_callback(
            prompt,
            4000,
            lambda event: stream_callback({**event, "agent": "Summary notes"}),
        )
    else:
        raw_response, error, provider = generate_response(prompt, max_tokens=4000)

    if error or not raw_response:
        logger.error("Summary Notes Agent provider failure: %s", error)
        return {
            "raw_response": None,
            "summary_data": None,
            "summary_provider": provider,
            "summary_error": f"Summary Notes Agent failed: {error or 'Empty response.'}",
        }

    return {
        "raw_response": raw_response,
        "summary_provider": provider,
        "summary_error": None,
    }
