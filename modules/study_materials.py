
import json
import re

from modules.ai_generator import generate_ai_response


def generate_study_pack(lecture_text, difficulty="Beginner"):
    """
    Generate a complete study pack from lecture or syllabus content.

    Returns:
        (study_pack, error, provider)
    """

    if not lecture_text or not lecture_text.strip():
        return None, "Please provide lecture or syllabus content.", None

    prompt = f"""
You are an expert educational assistant.

Create a complete study pack using ONLY the supplied lecture content.

Student difficulty level: {difficulty}

Return your response as valid JSON only.
Do not use Markdown code fences.

Use exactly this JSON structure:

{{
    "summary": [
        "Summary point 1",
        "Summary point 2"
    ],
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
            "explanation": "Explanation"
        }}
    ],
    "short_questions": [
        {{
            "question": "Question text",
            "answer": "Model answer"
        }}
    ],
    "glossary": [
        {{
            "term": "Important term",
            "definition": "Simple definition"
        }}
    ],
    "study_order": [
        "First topic to study",
        "Second topic to study"
    ]
}}

Requirements:
1. Generate comprehensive summary notes.
2. Generate exactly 20 MCQs.
3. Each MCQ must have four options (A, B, C, D).
4. Give the correct answer and explanation for every MCQ.
5. Generate exactly 5 short-answer questions with model answers.
6. Include important terms and their definitions in the glossary.
7. Suggest a logical order for studying the topics.
8. Adjust vocabulary and complexity to the selected difficulty.
9. Do not invent facts that are absent from the lecture.
10. Return valid JSON without extra text.

LECTURE CONTENT:
{lecture_text[:12000]}
"""

    result, error, provider = generate_ai_response(
        prompt,
        max_tokens=8000
    )

    if error:
        return None, error, provider

    try:
        # Remove Markdown fences if the model includes them.
        cleaned = re.sub(
            r"^\s*```(?:json)?\s*|\s*```\s*$",
            "",
            result.strip(),
            flags=re.IGNORECASE
        )

        study_pack = json.loads(cleaned)

        required_keys = [
            "summary",
            "mcqs",
            "short_questions",
            "glossary",
            "study_order"
        ]

        for key in required_keys:
            if key not in study_pack:
                raise ValueError(f"Missing section: {key}")

        if len(study_pack["mcqs"]) != 20:
            raise ValueError("The AI did not generate exactly 20 MCQs.")

        if len(study_pack["short_questions"]) != 5:
            raise ValueError(
                "The AI did not generate exactly 5 short-answer questions."
            )

        return study_pack, None, provider

    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        return None, f"Could not process the generated study pack: {exc}", provider
