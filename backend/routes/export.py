"""Study pack export endpoints (PDF, CSV, TXT)."""

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from backend.utils.performance import measure_stage

from backend.core.security import AuthenticatedUser, get_current_user
from backend.models.study_pack import StudyPack
from modules.export_manager import (
    generate_mcq_csv,
    generate_pdf,
    generate_short_answers_txt,
)

router = APIRouter(prefix="/export")


@router.post("/pdf")
def export_pdf(
    study_pack: StudyPack,
    _user: AuthenticatedUser = Depends(get_current_user),
):
    """Export the complete study guide as a PDF."""
    export_metrics = {}
    with measure_stage("pdf_export", metrics=export_metrics):
        pdf_bytes = generate_pdf(study_pack.model_dump())
        export_metrics["output_bytes"] = len(pdf_bytes)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="edugenius_study_guide.pdf"'
        },
    )


@router.post("/csv")
def export_csv(
    study_pack: StudyPack,
    _user: AuthenticatedUser = Depends(get_current_user),
):
    """Export all MCQs as a CSV file."""
    export_metrics = {}
    with measure_stage("csv_export", metrics=export_metrics):
        csv_bytes = generate_mcq_csv(study_pack.model_dump())
        export_metrics["output_bytes"] = len(csv_bytes)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="edugenius_mcqs.csv"'
        },
    )


@router.post("/txt")
def export_txt(
    study_pack: StudyPack,
    _user: AuthenticatedUser = Depends(get_current_user),
):
    """Export short-answer questions as a TXT file."""
    export_metrics = {}
    with measure_stage("txt_export", metrics=export_metrics):
        txt_bytes = generate_short_answers_txt(study_pack.model_dump())
        export_metrics["output_bytes"] = len(txt_bytes)
    return Response(
        content=txt_bytes,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="edugenius_short_answers.txt"'
        },
    )
