
import io
import csv
from html import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle
)


def generate_pdf(study_pack):
    """Create a PDF containing the complete study pack."""

    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40
    )

    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph("EduGenius AI - Study Guide", styles["Title"]))
    story.append(Spacer(1, 20))

    # Summary
    story.append(Paragraph("1. Summary Notes", styles["Heading1"]))

    for item in study_pack.get("summary", []):
        story.append(Paragraph(escape(str(item)), styles["BodyText"]))
        story.append(Spacer(1, 8))

    # MCQs
    story.append(Paragraph("2. Multiple Choice Questions", styles["Heading1"]))

    for index, question in enumerate(study_pack.get("mcqs", []), 1):
        story.append(Paragraph(
            f"<b>Q{index}. {escape(str(question['question']))}</b>",
            styles["BodyText"]
        ))

        for key, value in question["options"].items():
            story.append(Paragraph(
                f"{escape(str(key))}. {escape(str(value))}",
                styles["BodyText"]
            ))

        story.append(Paragraph(
            f"<b>Answer:</b> {escape(str(question['answer']))}",
            styles["BodyText"]
        ))

        story.append(Paragraph(
            f"<b>Explanation:</b> {escape(str(question['explanation']))}",
            styles["BodyText"]
        ))

        story.append(Spacer(1, 12))

    # Short-answer questions
    story.append(Paragraph("3. Short-Answer Questions", styles["Heading1"]))

    for index, item in enumerate(study_pack.get("short_questions", []), 1):
        story.append(Paragraph(
            f"<b>Q{index}. {escape(str(item['question']))}</b>",
            styles["BodyText"]
        ))

        story.append(Paragraph(
            f"<b>Answer:</b> {escape(str(item['answer']))}",
            styles["BodyText"]
        ))

        story.append(Spacer(1, 10))

    # Glossary
    story.append(Paragraph("4. Key Terms Glossary", styles["Heading1"]))

    for item in study_pack.get("glossary", []):
        story.append(Paragraph(
            f"<b>{escape(str(item['term']))}:</b> "
            f"{escape(str(item['definition']))}",
            styles["BodyText"]
        ))
        story.append(Spacer(1, 6))

    # Study order
    story.append(Paragraph("5. Suggested Study Order", styles["Heading1"]))

    for index, item in enumerate(study_pack.get("study_order", []), 1):
        story.append(Paragraph(
            f"{index}. {escape(str(item))}",
            styles["BodyText"]
        ))

    doc.build(story)

    buffer.seek(0)
    return buffer.getvalue()


def generate_mcq_csv(study_pack):
    """Create a CSV file containing all MCQs."""

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Question",
        "Option A",
        "Option B",
        "Option C",
        "Option D",
        "Correct Answer",
        "Explanation"
    ])

    for question in study_pack.get("mcqs", []):
        options = question.get("options", {})

        writer.writerow([
            question.get("question", ""),
            options.get("A", ""),
            options.get("B", ""),
            options.get("C", ""),
            options.get("D", ""),
            question.get("answer", ""),
            question.get("explanation", "")
        ])

    return output.getvalue().encode("utf-8-sig")


def generate_short_answers_txt(study_pack):
    """Create a text file containing short-answer questions."""

    lines = ["EduGenius AI - Short Answer Questions", ""]

    for index, item in enumerate(
        study_pack.get("short_questions", []), 1
    ):
        lines.append(f"Q{index}. {item['question']}")
        lines.append(f"Answer: {item['answer']}")
        lines.append("")

    return "\n".join(lines).encode("utf-8")
