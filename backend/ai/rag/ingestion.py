"""PDF document ingestion service for the EduGenius AI RAG pipeline."""

from datetime import datetime, timezone
from contextlib import nullcontext
from io import BytesIO
from typing import Any

from pypdf import PdfReader

from backend.ai.rag.schemas import ExtractedPage, IngestedDocument, IngestionResult
from backend.ai.rag.diagnostics import USER_ERROR, ingestion_stage
from backend.ai.rag.text_cleaner import clean_page_text
from backend.core.tracing import trace_operation
from backend.db.client import get_user_storage_client
from backend.db.crud import (
    create_ingestion_job,
    fetch_study_document,
    update_ingestion_job,
)
from backend.utils.logger import logger
from backend.utils.performance import measure_stage

STORAGE_BUCKET = "study-materials"
DEFAULT_MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB
MAX_PDF_PAGES = 15


class DocumentIngestionError(Exception):
    """Raised when PDF validation, download, or extraction fails."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _open_pdf_reader(pdf_bytes: bytes) -> tuple[PdfReader, int]:
    """Open and count pages, translating only PDF reader failures."""
    try:
        with measure_stage("pdf_reader_open", metrics={"pdf_bytes": len(pdf_bytes)}):
            reader = PdfReader(BytesIO(pdf_bytes))
        with measure_stage("pdf_page_count", metrics={"pdf_bytes": len(pdf_bytes)}):
            total_pages = len(reader.pages)
        return reader, total_pages
    except Exception as exc:
        logger.error("PDF parsing failed (error_type=%s).", type(exc).__name__)
        raise DocumentIngestionError(
            "The PDF could not be read. Please check the file and try again.",
            status_code=400,
        ) from exc


def _extract_raw_pdf_pages(
    reader: PdfReader,
    total_pages: int,
    pdf_bytes_size: int,
    job_id: str | None,
    document_id: str | None,
) -> list[tuple[int, str]]:
    """Extract page text while keeping individual page failures bounded."""
    raw_pages: list[tuple[int, str]] = []
    try:
        with measure_stage(
            "pdf_extraction",
            metrics={"pdf_bytes": pdf_bytes_size, "page_count": total_pages},
        ):
            for page_number, page in enumerate(reader.pages, start=1):
                try:
                    raw_pages.append((page_number, page.extract_text() or ""))
                except Exception as exc:
                    logger.warning(
                        "ingestion_stage job_id=%s document_id=%s stage=pdf_extraction "
                        "page_number=%d status=partial_failure error_type=%s",
                        job_id or "untracked",
                        document_id or "untracked",
                        page_number,
                        type(exc).__name__,
                    )
                    raw_pages.append((page_number, ""))
    except Exception as exc:
        logger.error("PDF parsing failed (error_type=%s).", type(exc).__name__)
        raise DocumentIngestionError(
            "The PDF could not be read. Please check the file and try again.",
            status_code=400,
        ) from exc
    return raw_pages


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


def extract_pdf_pages(
    pdf_bytes: bytes,
    authenticated_user: Any | None = None,
    job_id: str | None = None,
    document_id: str | None = None,
) -> list[ExtractedPage]:
    """Extract and clean text from each PDF page while preserving page numbers."""
    diagnostic = (
        ingestion_stage(authenticated_user, job_id, document_id, "pdf_extraction")
        if authenticated_user is not None and job_id and document_id
        else nullcontext()
    )
    with diagnostic:
        reader, total_pages = _open_pdf_reader(pdf_bytes)
        if total_pages > MAX_PDF_PAGES:
            raise DocumentIngestionError(
                f"PDF exceeds the maximum limit of {MAX_PDF_PAGES} pages.",
                status_code=400,
            )
        raw_pages = _extract_raw_pdf_pages(
            reader, total_pages, len(pdf_bytes), job_id, document_id
        )

    if total_pages == 0:
        raise DocumentIngestionError("The uploaded PDF has 0 pages.", status_code=400)

    pages: list[ExtractedPage] = []
    diagnostic = (
        ingestion_stage(authenticated_user, job_id, document_id, "text_cleaning")
        if authenticated_user is not None and job_id and document_id
        else nullcontext()
    )
    with diagnostic:
        with measure_stage("text_cleaning", metrics={"page_count": total_pages}):
            for page_number, raw_text in raw_pages:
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
        logger.error("PDF storage retrieval failed (error_type=%s).", type(exc).__name__)
        raise DocumentIngestionError(
            "Could not retrieve the PDF from private storage.",
            status_code=502,
        ) from exc

    if not isinstance(data, (bytes, bytearray)) or not data:
        raise DocumentIngestionError(
            "Downloaded PDF file from storage is empty.",
            status_code=404,
        )

    return bytes(data)


def _get_document_and_job(
    authenticated_user: Any, document_id: str, existing_job_id: str | None
) -> tuple[dict[str, Any], str]:
    """Resolve an owned study document and create or reuse its ingestion job."""
    doc_row = fetch_study_document(authenticated_user, document_id)
    if not doc_row:
        raise DocumentIngestionError("Study document not found or access denied.", status_code=404)
    if existing_job_id is not None:
        return doc_row, existing_job_id
    job_row = create_ingestion_job(
        authenticated_user,
        document_id=document_id,
        status_value="processing",
        started_at=datetime.now(timezone.utc).isoformat(),
    )
    return doc_row, str(job_row["id"])


def _ingest_document_content(
    authenticated_user: Any, document_id: str, job_id: str,
    doc_row: dict[str, Any], file_bytes: bytes | None, span: Any,
) -> IngestionResult:
    """Download, validate, extract, and describe a document's searchable text."""
    if file_bytes is not None:
        raw_bytes = file_bytes
    else:
        with ingestion_stage(authenticated_user, job_id, document_id, "storage_retrieval"):
            raw_bytes = download_pdf_from_storage(authenticated_user, doc_row["file_path"])
    with ingestion_stage(authenticated_user, job_id, document_id, "pdf_validation"):
        with measure_stage("pdf_validation", metrics={"pdf_bytes": len(raw_bytes)}):
            validate_pdf_file(raw_bytes, filename=doc_row.get("file_name"), content_type="application/pdf")
    pages = extract_pdf_pages(raw_bytes, authenticated_user, job_id, document_id)
    total_chars = sum(page.char_count for page in pages)
    ingested = IngestedDocument(
        document_id=str(doc_row["id"]), user_id=str(doc_row["user_id"]),
        title=str(doc_row.get("title") or doc_row.get("file_name") or "Untitled"),
        file_name=str(doc_row.get("file_name") or "document.pdf"),
        file_path=str(doc_row.get("file_path") or ""), total_pages=len(pages),
        total_characters=total_chars, pages=pages,
    )
    logger.info(
        "Document %s ingested (job=%s, pages=%d, chars=%d).",
        document_id, job_id, ingested.total_pages, ingested.total_characters,
    )
    span.set_outputs({
        "job_id": job_id, "total_pages": ingested.total_pages,
        "total_characters": ingested.total_characters,
    })
    return IngestionResult(job_id=job_id, status="processing", document=ingested)


def ingest_document(
    authenticated_user: Any,
    document_id: str,
    file_bytes: bytes | None = None,
    existing_job_id: str | None = None,
) -> IngestionResult:
    """Ingest a study_documents record: create job, download PDF, extract & clean pages."""
    doc_row, job_id = _get_document_and_job(authenticated_user, document_id, existing_job_id)

    with trace_operation(
        "rag_document_ingestion",
        run_type="tool",
        inputs={"document_id": document_id, "has_inline_bytes": file_bytes is not None},
    ) as span:
        try:
            return _ingest_document_content(
                authenticated_user, document_id, job_id, doc_row, file_bytes, span,
            )
        except Exception as exc:
            update_ingestion_job(
                authenticated_user,
                job_id=job_id,
                updates={
                    "status": "failed",
                    "error_message": USER_ERROR,
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            if isinstance(exc, DocumentIngestionError):
                raise
            raise DocumentIngestionError(f"Ingestion failed: {exc}", status_code=500) from exc
