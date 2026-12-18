"""PDF document ingestion service for the EduGenius AI RAG pipeline."""

from datetime import datetime, timezone
from io import BytesIO
from typing import Any

from pypdf import PdfReader

from backend.ai.rag.schemas import ExtractedPage, IngestedDocument, IngestionResult
from backend.ai.rag.text_cleaner import clean_page_text
from backend.core.tracing import trace_operation
from backend.db.client import get_user_storage_client
from backend.db.crud import (
    create_ingestion_job,
    fetch_study_document,
    update_ingestion_job,
)
from backend.utils.logger import logger

STORAGE_BUCKET = "study-materials"
DEFAULT_MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB


class DocumentIngestionError(Exception):
    """Raised when PDF validation, download, or extraction fails."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def validate_pdf_file(
    file_bytes: bytes,
    filename: str | None = None,
    content_type: str | None = None,
    max_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
) -> None:
    """Validate PDF file extension/content-type, magic header, and size."""
    if not file_bytes:
        raise DocumentIngestionError("Uploaded PDF file is empty.", status_code=400)

    if len(file_bytes) > max_size_bytes:
        max_mb = max_size_bytes // (1024 * 1024)
        raise DocumentIngestionError(
            f"PDF exceeds the maximum allowed size of {max_mb} MB.",
            status_code=400,
        )

    name_ok = bool(filename and filename.lower().endswith(".pdf"))
    mime_ok = content_type == "application/pdf"
    if filename or content_type:
        if not name_ok and not mime_ok:
            raise DocumentIngestionError(
                "Only PDF files are supported.",
                status_code=400,
            )

    if not file_bytes.lstrip().startswith(b"%PDF-"):
        raise DocumentIngestionError(
            "Invalid PDF file: missing PDF header signature.",
            status_code=400,
        )


def extract_pdf_pages(pdf_bytes: bytes) -> list[ExtractedPage]:
    """Extract and clean text from each PDF page while preserving page numbers."""
    try:
        reader = PdfReader(BytesIO(pdf_bytes))
    except Exception as exc:
        raise DocumentIngestionError(
            f"PDF extraction failed: {exc}",
            status_code=400,
        ) from exc

    total_pages = len(reader.pages)
    if total_pages == 0:
        raise DocumentIngestionError("The uploaded PDF has 0 pages.", status_code=400)

    pages: list[ExtractedPage] = []
    for page_number, page in enumerate(reader.pages, start=1):
        try:
            raw_text = page.extract_text() or ""
        except Exception as exc:
            logger.warning("Failed to extract page %d: %s", page_number, exc)
            raw_text = ""

        cleaned = clean_page_text(raw_text)
        if cleaned:
            pages.append(
                ExtractedPage(
                    page_number=page_number,
                    text=cleaned,
                    char_count=len(cleaned),
                )
            )

    if not pages:
        raise DocumentIngestionError(
            "No readable text found in this PDF (it may be scanned or empty).",
            status_code=400,
        )

    return pages


def download_pdf_from_storage(
    authenticated_user: Any,
    file_path: str,
) -> bytes:
    """Download a PDF from the private study-materials Supabase Storage bucket."""
    try:
        storage = get_user_storage_client(authenticated_user)
        data = storage.from_(STORAGE_BUCKET).download(file_path)
    except Exception as exc:
        raise DocumentIngestionError(
            f"Failed to download PDF from storage: {exc}",
            status_code=502,
        ) from exc

    if not isinstance(data, (bytes, bytearray)) or not data:
        raise DocumentIngestionError(
            "Downloaded PDF file from storage is empty.",
            status_code=404,
        )

    return bytes(data)


def ingest_document(
    authenticated_user: Any,
    document_id: str,
    file_bytes: bytes | None = None,
    existing_job_id: str | None = None,
) -> IngestionResult:
    """Ingest a study_documents record: create job, download PDF, extract & clean pages."""
    doc_row = fetch_study_document(authenticated_user, document_id)
    if not doc_row:
        raise DocumentIngestionError(
            "Study document not found or access denied.",
            status_code=404,
        )

    if existing_job_id is None:
        started_at = datetime.now(timezone.utc).isoformat()
        job_row = create_ingestion_job(
            authenticated_user,
            document_id=document_id,
            status_value="processing",
            started_at=started_at,
        )
        job_id = str(job_row["id"])
    else:
        job_id = existing_job_id

    with trace_operation(
        "rag_document_ingestion",
        run_type="tool",
        inputs={"document_id": document_id, "has_inline_bytes": file_bytes is not None},
    ) as span:
        try:
            raw_bytes = (
                file_bytes
                if file_bytes is not None
                else download_pdf_from_storage(authenticated_user, doc_row["file_path"])
            )
            validate_pdf_file(
                raw_bytes,
                filename=doc_row.get("file_name"),
                content_type="application/pdf",
            )
            pages = extract_pdf_pages(raw_bytes)
            total_chars = sum(page.char_count for page in pages)

            ingested = IngestedDocument(
                document_id=str(doc_row["id"]),
                user_id=str(doc_row["user_id"]),
                title=str(doc_row.get("title") or doc_row.get("file_name") or "Untitled"),
                file_name=str(doc_row.get("file_name") or "document.pdf"),
                file_path=str(doc_row.get("file_path") or ""),
                total_pages=len(pages),
                total_characters=total_chars,
                pages=pages,
            )

            logger.info(
                "Document %s ingested (job=%s, pages=%d, chars=%d).",
                document_id,
                job_id,
                ingested.total_pages,
                ingested.total_characters,
            )
            span.set_outputs(
                {
                    "job_id": job_id,
                    "total_pages": ingested.total_pages,
                    "total_characters": ingested.total_characters,
                }
            )

            return IngestionResult(
                job_id=job_id,
                status="processing",
                document=ingested,
            )
        except Exception as exc:
            update_ingestion_job(
                authenticated_user,
                job_id=job_id,
                updates={
                    "status": "failed",
                    "error_message": str(exc),
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            if isinstance(exc, DocumentIngestionError):
                raise
            raise DocumentIngestionError(f"Ingestion failed: {exc}", status_code=500) from exc
