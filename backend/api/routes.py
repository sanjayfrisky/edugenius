import os
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import Response

from backend.schemas import (
    GenerateStudyPackRequest,
    GenerateStudyPackResponse,
    HealthResponse,
    StudyPack,
    UploadPdfResponse,
)
from modules.export_manager import (
    generate_mcq_csv,
    generate_pdf,
    generate_short_answers_txt,
)
from modules.pdf_extractor import extract_pdf_text
from modules.study_materials import generate_study_pack

router = APIRouter(prefix="/api", tags=["EduGenius AI"])

_PROVIDER_ENV_MAP = (
    ("Gemini", "GEMINI_API_KEY"),
    ("Groq", "GROQ_API_KEY"),
    ("Mistral", "MISTRAL_API_KEY"),
)


@router.get("/health", response_model=HealthResponse)
def health_check():
    """Check backend availability and list configured AI providers (names only)."""
    configured = [
        name
        for name, env_var in _PROVIDER_ENV_MAP
        if os.getenv(env_var, "").strip()
    ]
    return HealthResponse(status="ok", configured_providers=configured)


@router.post("/upload-pdf", response_model=UploadPdfResponse)
async def upload_pdf(file: UploadFile = File(...)):
    """Upload a PDF (max 15 pages) and extract its text using existing logic."""
    filename = file.filename or "uploaded.pdf"
    if not filename.lower().endswith(".pdf") and file.content_type != "application/pdf":
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are supported.",
        )

    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    extracted_text, error = extract_pdf_text(pdf_bytes)
    if error:
        raise HTTPException(status_code=400, detail=error)

    return UploadPdfResponse(
        extracted_text=extracted_text,
        filename=filename,
        character_count=len(extracted_text),
    )


@router.post("/generate-study-pack", response_model=GenerateStudyPackResponse)
def create_study_pack(payload: GenerateStudyPackRequest):
    """Generate a complete study pack using the existing AI generator and parser."""
    if not payload.lecture_text.strip():
        raise HTTPException(
            status_code=400,
            detail="Please provide lecture or syllabus content.",
        )

    study_pack, error, provider = generate_study_pack(
        payload.lecture_text,
        payload.difficulty,
    )
    if error:
        raise HTTPException(status_code=502, detail=error)

    return GenerateStudyPackResponse(
        study_pack=StudyPack(**study_pack),
        provider=provider or "Unknown",
    )


@router.post("/export/pdf")
def export_pdf(study_pack: StudyPack):
    """Export the complete study guide as a PDF."""
    pdf_bytes = generate_pdf(study_pack.model_dump())
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="edugenius_study_guide.pdf"'
        },
    )


@router.post("/export/csv")
def export_csv(study_pack: StudyPack):
    """Export all MCQs as a CSV file."""
    csv_bytes = generate_mcq_csv(study_pack.model_dump())
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="edugenius_mcqs.csv"'
        },
    )


@router.post("/export/txt")
def export_txt(study_pack: StudyPack):
    """Export short-answer questions as a TXT file."""
    txt_bytes = generate_short_answers_txt(study_pack.model_dump())
    return Response(
        content=txt_bytes,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="edugenius_short_answers.txt"'
        },
    )
