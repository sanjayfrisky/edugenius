from typing import Literal
from pydantic import BaseModel, Field


DifficultyLevel = Literal["Beginner", "Intermediate", "Advanced"]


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
    mcqs: list[MCQItem]
    short_questions: list[ShortQuestionItem]
    glossary: list[GlossaryItem]
    study_order: list[str]


class GenerateStudyPackRequest(BaseModel):
    lecture_text: str = Field(..., min_length=1)
    difficulty: DifficultyLevel = "Beginner"


class GenerateStudyPackResponse(BaseModel):
    study_pack: StudyPack
    provider: str


class UploadPdfResponse(BaseModel):
    extracted_text: str
    filename: str
    character_count: int


class HealthResponse(BaseModel):
    status: str
    configured_providers: list[str]
