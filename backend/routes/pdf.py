"""PDF upload and text extraction endpoint."""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from backend.core.security import AuthenticatedUser, get_current_user
from backend.models.pdf import UploadPdfResponse
from modules.pdf_extractor import extract_pdf_text

router = APIRouter()


@router.post("/upload-pdf", response_model=UploadPdfResponse)
async def upload_pdf(
    file: UploadFile = File(...),
    _user: AuthenticatedUser = Depends(get_current_user),
):
    """Upload a PDF (max 15 pages) and extract its text."""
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
