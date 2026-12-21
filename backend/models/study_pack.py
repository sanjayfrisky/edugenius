"""Pydantic models for study pack generation and export."""

from pydantic import BaseModel, Field, field_validator, model_validator

from backend.models.common import DifficultyLevel


class SummarySubheading(BaseModel):
    title: str
    points: list[str]


class SummarySection(BaseModel):
    heading: str
    overview: str = ""
    subheadings: list[SummarySubheading] = []


class MCQItem(BaseModel):
    question: str = Field(min_length=1)
    options: dict[str, str]
    answer: str
    explanation: str = Field(min_length=1)

    @field_validator("question", "explanation")
    @classmethod
    def require_nonblank_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("MCQ question and explanation must not be blank.")
        return value

    @model_validator(mode="after")
    def validate_options_and_answer(self):
        required = {"A", "B", "C", "D"}
        if set(self.options) != required or any(not value.strip() for value in self.options.values()):
            raise ValueError("MCQ options must contain non-empty A, B, C, and D values only.")
        if self.answer not in required:
            raise ValueError("MCQ answer must be one of A, B, C, or D.")
        return self


class ShortQuestionItem(BaseModel):
    question: str = Field(min_length=1)
    answer: str = Field(min_length=1)

    @field_validator("question", "answer")
    @classmethod
    def require_nonblank_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Short-answer question and model answer must not be blank.")
        return value


class GlossaryItem(BaseModel):
    term: str
    definition: str


class StudyPack(BaseModel):
    summary: list[str] = Field(min_length=1)
    sections: list[SummarySection] = Field(default_factory=list)
    mcqs: list[MCQItem] = Field(min_length=20, max_length=20)
    short_questions: list[ShortQuestionItem] = Field(min_length=5, max_length=5)
    glossary: list[GlossaryItem] = Field(default_factory=list)
    study_order: list[str] = Field(min_length=1)


class GenerateStudyPackRequest(BaseModel):
    lecture_text: str = Field(..., min_length=1)
    difficulty: DifficultyLevel = "Beginner"
    stream: bool = False


class GenerateStudyPackResponse(BaseModel):
    study_pack: StudyPack
    provider: str
    agent_providers: dict[str, str] | None = None
