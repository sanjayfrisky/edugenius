"""Pydantic models for study pack generation and export."""

from pydantic import BaseModel, Field

from backend.models.common import DifficultyLevel


class SummarySubheading(BaseModel):
    title: str
    points: list[str]


class SummarySection(BaseModel):
    heading: str
    overview: str = ""
    subheadings: list[SummarySubheading] = []


class MCQItem(BaseModel):
    question: str
    options: dict[str, str]
    answer: str
    explanation: str


class ShortQuestionItem(BaseModel):
    question: str
    answer: str


class GlossaryItem(BaseModel):
    term: str
    definition: str


class StudyPack(BaseModel):
    summary: list[str]
    sections: list[SummarySection] = []
    mcqs: list[MCQItem]
    short_questions: list[ShortQuestionItem]
    glossary: list[GlossaryItem]
    study_order: list[str]


class GenerateStudyPackRequest(BaseModel):
    lecture_text: str = Field(..., min_length=1)
    difficulty: DifficultyLevel = "Beginner"
    stream: bool = False


class GenerateStudyPackResponse(BaseModel):
    study_pack: StudyPack
    provider: str
    agent_providers: dict[str, str] | None = None
