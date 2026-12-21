"""Unit tests for Phase 2: RAG Document Ingestion."""

from io import BytesIO
import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from reportlab.pdfgen import canvas

from backend.ai.rag.ingestion import (
    DocumentIngestionError,
    extract_pdf_pages,
    ingest_document,
    validate_pdf_file,
)
from backend.ai.rag.text_cleaner import clean_page_text
from backend.core.security import AuthenticatedUser


def _build_sample_pdf(page_texts: list[str]) -> bytes:
    """Create a real in-memory multi-page PDF using reportlab."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    for text in page_texts:
        if text:
            pdf.drawString(72, 720, text)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


class TestTextCleaner(unittest.TestCase):
    def test_clean_page_text_normalizes_whitespace_and_control_chars(self):
        raw = "Hello   world\t!\r\n\r\n\r\nNext\x00   line  \n"
        cleaned = clean_page_text(raw)
        self.assertEqual(cleaned, "Hello world !\n\nNext line")


class TestPdfValidationAndExtraction(unittest.TestCase):
    def test_extract_pdf_pages_accepts_one_page(self):
        pages = extract_pdf_pages(_build_sample_pdf(["Water evaporates from oceans."]))
        self.assertEqual(len(pages), 1)
        self.assertIn("Water evaporates", pages[0].text)

    def test_extract_pdf_pages_accepts_fifteen_pages(self):
        pages = extract_pdf_pages(_build_sample_pdf([f"Educational page {n}" for n in range(1, 16)]))
        self.assertEqual(len(pages), 15)
        self.assertEqual(pages[-1].page_number, 15)

    def test_extract_pdf_pages_rejects_sixteen_pages_before_text_extraction(self):
        pdf_bytes = _build_sample_pdf([f"Educational page {n}" for n in range(1, 17)])
        with patch("backend.ai.rag.ingestion.PdfReader") as reader_factory:
            reader_factory.return_value.pages = [MagicMock() for _ in range(16)]
            with self.assertRaises(DocumentIngestionError) as ctx:
                extract_pdf_pages(pdf_bytes)
        self.assertIn("maximum limit of 15 pages", str(ctx.exception))
        reader_factory.return_value.pages[0].extract_text.assert_not_called()

    def test_extract_pdf_pages_preserves_page_numbers(self):
        pdf_bytes = _build_sample_pdf(
            [
                "Page one: Operating Systems introduction.",
                "Page two: Process scheduling algorithms.",
            ]
        )
        validate_pdf_file(pdf_bytes, filename="lecture.pdf", content_type="application/pdf")
        pages = extract_pdf_pages(pdf_bytes)

        self.assertEqual(len(pages), 2)
        self.assertEqual(pages[0].page_number, 1)
        self.assertIn("Operating Systems", pages[0].text)
        self.assertEqual(pages[1].page_number, 2)
        self.assertIn("Process scheduling", pages[1].text)

    def test_validate_pdf_rejects_empty_file(self):
        with self.assertRaises(DocumentIngestionError) as ctx:
            validate_pdf_file(b"", filename="empty.pdf")
        self.assertIn("empty", str(ctx.exception).lower())

    def test_validate_pdf_rejects_non_pdf_type(self):
        with self.assertRaises(DocumentIngestionError) as ctx:
            validate_pdf_file(b"plain text", filename="notes.txt", content_type="text/plain")
        self.assertIn("only pdf", str(ctx.exception).lower())

    def test_validate_pdf_rejects_oversized_file(self):
        pdf_bytes = _build_sample_pdf(["Small text"])
        with self.assertRaises(DocumentIngestionError) as ctx:
            validate_pdf_file(pdf_bytes, filename="big.pdf", max_size_bytes=10)
        self.assertIn("maximum allowed size", str(ctx.exception).lower())

    def test_extract_pdf_pages_rejects_unreadable_or_blank_pdf(self):
        blank_pdf = _build_sample_pdf(["", ""])
        with self.assertRaises(DocumentIngestionError) as ctx:
            extract_pdf_pages(blank_pdf)
        self.assertIn("no readable text", str(ctx.exception).lower())

    def test_extract_pdf_pages_rejects_corrupt_bytes(self):
        with self.assertRaises(DocumentIngestionError):
            extract_pdf_pages(b"%PDF-1.4 corrupt-payload")

    @patch("backend.ai.rag.diagnostics.update_ingestion_job")
    def test_actual_pdf_reader_failure_remains_a_pdf_ingestion_error(self, stage_update):
        pdf_bytes = b"%PDF-1.4 corrupt-payload"
        with self.assertLogs("edugenius.agents", level="ERROR") as captured:
            with self.assertRaises(DocumentIngestionError) as ctx:
                extract_pdf_pages(
                    pdf_bytes,
                    AuthenticatedUser("user-1", access_token="test-token"),
                    "job-1",
                    "doc-1",
                )

        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("PDF parsing failed (error_type=", "\n".join(captured.output))
        self.assertEqual(stage_update.call_count, 2)

    @patch("backend.ai.rag.diagnostics.update_ingestion_job")
    def test_pdf_extraction_stage_start_update_error_is_not_relabelled_as_parse_error(
        self, stage_update
    ):
        stage_update.side_effect = HTTPException(502, detail="database operation failed")
        pdf_bytes = _build_sample_pdf(["Safe sample content"])

        with self.assertLogs("edugenius.agents", level="ERROR") as captured:
            with self.assertRaises(HTTPException) as ctx:
                extract_pdf_pages(
                    pdf_bytes,
                    AuthenticatedUser("user-1", access_token="test-token"),
                    "job-1",
                    "doc-1",
                )

        self.assertEqual(ctx.exception.status_code, 502)
        self.assertIn("stage=pdf_extraction update_phase=stage_start", captured.output[-1])
        self.assertIn("http_status=502", captured.output[-1])
        self.assertIn("exception_type=HTTPException", captured.output[-1])
        self.assertNotIn("database operation failed", captured.output[-1])

    @patch("backend.ai.rag.diagnostics.update_ingestion_job")
    def test_pdf_extraction_stage_completion_update_error_is_not_relabelled_as_parse_error(
        self, stage_update
    ):
        stage_update.side_effect = [
            None,
            HTTPException(502, detail="database operation failed"),
        ]
        pdf_bytes = _build_sample_pdf(["Safe sample content"])

        with self.assertLogs("edugenius.agents", level="ERROR") as captured:
            with self.assertRaises(HTTPException) as ctx:
                extract_pdf_pages(
                    pdf_bytes,
                    AuthenticatedUser("user-1", access_token="test-token"),
                    "job-1",
                    "doc-1",
                )

        self.assertEqual(ctx.exception.status_code, 502)
        self.assertIn("stage=pdf_extraction update_phase=stage_completion", captured.output[-1])
        self.assertIn("http_status=502", captured.output[-1])
        self.assertIn("exception_type=HTTPException", captured.output[-1])
        self.assertNotIn("database operation failed", captured.output[-1])


class TestIngestDocumentWorkflow(unittest.TestCase):
    def setUp(self):
        self.user = AuthenticatedUser(
            user_id="user-123",
            email="student@example.com",
            access_token="token-abc",
        )

    @patch("backend.ai.rag.ingestion.update_ingestion_job")
    @patch("backend.ai.rag.diagnostics.update_ingestion_job")
    @patch("backend.ai.rag.ingestion.download_pdf_from_storage")
    @patch("backend.ai.rag.ingestion.create_ingestion_job")
    @patch("backend.ai.rag.ingestion.fetch_study_document")
    def test_ingest_document_downloads_from_storage_and_creates_job(
        self,
        mock_fetch_doc: MagicMock,
        mock_create_job: MagicMock,
        mock_download: MagicMock,
        mock_stage_update: MagicMock,
        mock_update_job: MagicMock,
    ):
        mock_fetch_doc.return_value = {
            "id": "doc-1",
            "user_id": "user-123",
            "title": "OS Lecture 1",
            "file_name": "os_lecture.pdf",
            "file_path": "user-123/os_lecture.pdf",
        }
        mock_create_job.return_value = {"id": "job-1", "status": "processing"}
        mock_download.return_value = _build_sample_pdf(["CPU scheduling basics"])

        result = ingest_document(self.user, "doc-1")

        mock_fetch_doc.assert_called_once_with(self.user, "doc-1")
        mock_create_job.assert_called_once()
        mock_download.assert_called_once_with(self.user, "user-123/os_lecture.pdf")
        mock_update_job.assert_not_called()

        self.assertEqual(result.job_id, "job-1")
        self.assertEqual(result.document.total_pages, 1)
        self.assertEqual(result.document.pages[0].page_number, 1)
        self.assertIn("CPU scheduling", result.document.pages[0].text)
        stages = [call.kwargs["updates"]["current_stage"] for call in mock_stage_update.call_args_list]
        self.assertIn("storage_retrieval", stages)
        self.assertIn("pdf_extraction", stages)
        self.assertIn("text_cleaning", stages)

    @patch("backend.ai.rag.ingestion.update_ingestion_job")
    @patch("backend.ai.rag.diagnostics.update_ingestion_job")
    @patch("backend.ai.rag.ingestion.download_pdf_from_storage")
    @patch("backend.ai.rag.ingestion.create_ingestion_job")
    @patch("backend.ai.rag.ingestion.fetch_study_document")
    def test_ingest_document_marks_job_failed_on_invalid_pdf(
        self,
        mock_fetch_doc: MagicMock,
        mock_create_job: MagicMock,
        mock_download: MagicMock,
        mock_stage_update: MagicMock,
        mock_update_job: MagicMock,
    ):
        mock_fetch_doc.return_value = {
            "id": "doc-2",
            "user_id": "user-123",
            "title": "Broken PDF",
            "file_name": "broken.pdf",
            "file_path": "user-123/broken.pdf",
        }
        mock_create_job.return_value = {"id": "job-2", "status": "processing"}
        mock_download.return_value = _build_sample_pdf([""])

        with self.assertRaises(DocumentIngestionError):
            ingest_document(self.user, "doc-2")

        mock_update_job.assert_called_once()
        call_kwargs = mock_update_job.call_args.kwargs
        self.assertEqual(call_kwargs["job_id"], "job-2")
        self.assertEqual(call_kwargs["updates"]["status"], "failed")
        self.assertEqual(call_kwargs["updates"]["error_message"], "Document ingestion failed.")
        diagnostic_updates = [call.kwargs["updates"] for call in mock_stage_update.call_args_list]
        self.assertTrue(any(update.get("failed_stage") == "text_cleaning" for update in diagnostic_updates))
        self.assertTrue(any(update.get("error_category") == "pdf_text_error" for update in diagnostic_updates))

    @patch("backend.ai.rag.ingestion.update_ingestion_job")
    @patch("backend.ai.rag.diagnostics.update_ingestion_job")
    @patch("backend.ai.rag.ingestion.download_pdf_from_storage")
    @patch("backend.ai.rag.ingestion.create_ingestion_job")
    @patch("backend.ai.rag.ingestion.fetch_study_document")
    def test_existing_job_retry_reuses_file_and_records_storage_failure(
        self,
        mock_fetch_doc: MagicMock,
        mock_create_job: MagicMock,
        mock_download: MagicMock,
        mock_stage_update: MagicMock,
        mock_update_job: MagicMock,
    ):
        mock_fetch_doc.return_value = {
            "id": "doc-1", "user_id": "user-123", "title": "OS Lecture",
            "file_name": "os.pdf", "file_path": "user-123/existing/os.pdf",
        }
        mock_download.side_effect = DocumentIngestionError("Could not retrieve stored PDF.", status_code=502)

        with self.assertRaises(DocumentIngestionError):
            ingest_document(self.user, "doc-1", existing_job_id="job-old")

        mock_fetch_doc.assert_called_once_with(self.user, "doc-1")
        mock_download.assert_called_once_with(self.user, "user-123/existing/os.pdf")
        mock_create_job.assert_not_called()
        updates = [call.kwargs["updates"] for call in mock_stage_update.call_args_list]
        self.assertTrue(any(update.get("failed_stage") == "storage_retrieval" for update in updates))
        self.assertEqual(mock_update_job.call_args.kwargs["job_id"], "job-old")
        self.assertEqual(mock_update_job.call_args.kwargs["updates"]["status"], "failed")


if __name__ == "__main__":
    unittest.main()
