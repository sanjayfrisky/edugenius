"""Unit tests for POST /api/upload-pdf storage persistence and error diagnostics."""

from io import BytesIO
import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from storage3.exceptions import StorageApiError

from backend.core.security import AuthenticatedUser, get_current_user
from backend.main import app
from modules.pdf_extractor import extract_pdf_text


def _build_pdf_bytes(text: str = "Lecture 1: Introduction to Operating Systems.") -> bytes:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 720, text)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


class TestPdfUploadEndpoint(unittest.TestCase):
    def setUp(self):
        self.user = AuthenticatedUser(
            user_id="user-123",
            email="student@example.com",
            access_token="eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1c2VyLTEyMyJ9.secret_sig",
        )
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)
        self.pdf_bytes = _build_pdf_bytes()

    def tearDown(self):
        app.dependency_overrides.clear()

    @patch("backend.routes.pdf.ingestion_dispatcher.submit")
    @patch("backend.routes.pdf.create_ingestion_job")
    @patch("backend.routes.pdf.create_study_document")
    @patch("backend.routes.pdf.get_user_storage_client")
    def test_upload_pdf_succeeds_and_passes_valid_storage_options(
        self,
        mock_get_storage: MagicMock,
        mock_create_doc: MagicMock,
        mock_create_job: MagicMock,
        mock_submit: MagicMock,
    ):
        bucket_proxy = MagicMock()
        storage_client = MagicMock()
        storage_client.from_.return_value = bucket_proxy
        mock_get_storage.return_value = storage_client

        mock_create_doc.return_value = {"id": "doc-1", "title": "lecture"}
        mock_create_job.return_value = {"id": "job-1", "status": "pending"}

        response = self.client.post(
            "/api/upload-pdf",
            files={"file": ("lecture.pdf", self.pdf_bytes, "application/pdf")},
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["filename"], "lecture.pdf")
        self.assertEqual(body["document_id"], "doc-1")
        self.assertEqual(body["ingestion_job_id"], "job-1")
        self.assertEqual(body["ingestion_status"], "pending")

        mock_get_storage.assert_called_once_with(self.user)
        storage_client.from_.assert_called_once_with("study-materials")
        bucket_proxy.upload.assert_called_once()

        upload_args, upload_kwargs = bucket_proxy.upload.call_args
        uploaded_path, uploaded_bytes = upload_args
        self.assertTrue(uploaded_path.startswith("user-123/"))
        self.assertTrue(uploaded_path.endswith("/lecture.pdf"))
        self.assertEqual(uploaded_bytes, self.pdf_bytes)
        self.assertEqual(
            upload_kwargs["file_options"],
            {"content-type": "application/pdf", "upsert": "false"},
        )
        mock_submit.assert_called_once_with(self.user, "doc-1", "job-1")

    @patch("backend.routes.pdf.extract_pdf_text")
    def test_upload_parser_error_is_generic_and_does_not_expose_internal_details(self, mock_extract):
        mock_extract.return_value = (None, "The PDF could not be read. Please check the file and try again.")
        response = self.client.post(
            "/api/upload-pdf",
            files={"file": ("lecture.pdf", self.pdf_bytes, "application/pdf")},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["detail"],
            "The PDF could not be read. Please check the file and try again.",
        )
        self.assertNotIn("C:\\\\", response.text)
        self.assertNotIn("Traceback", response.text)

    def test_pdf_parser_returns_safe_error_for_malformed_pdf(self):
        text, error = extract_pdf_text(b"%PDF-1.4 malformed parser input")
        self.assertIsNone(text)
        self.assertEqual(error, "The PDF could not be read. Please check the file and try again.")

    @patch("backend.routes.pdf.create_study_document")
    @patch("backend.routes.pdf.get_user_storage_client")
    def test_upload_pdf_logs_storage_api_error_diagnostics_without_secrets(
        self,
        mock_get_storage: MagicMock,
        mock_create_doc: MagicMock,
    ):
        bucket_proxy = MagicMock()
        bucket_proxy.upload.side_effect = StorageApiError(
            "new row violates row-level security policy; Bearer secret-token-123 apikey=sb_secret_xyz",
            "Unauthorized",
            403,
        )
        storage_client = MagicMock()
        storage_client.from_.return_value = bucket_proxy
        mock_get_storage.return_value = storage_client

        with self.assertLogs("edugenius.agents", level="ERROR") as logs:
            response = self.client.post(
                "/api/upload-pdf",
                files={"file": ("lecture.pdf", self.pdf_bytes, "application/pdf")},
            )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(
            response.json()["detail"],
            "Could not save the uploaded PDF for processing.",
        )
        mock_create_doc.assert_not_called()
        bucket_proxy.remove.assert_not_called()

        joined_logs = "\n".join(logs.output)
        self.assertIn("stage=storage_upload", joined_logs)
        self.assertIn("StorageApiError", joined_logs)
        self.assertIn("status=403", joined_logs)
        self.assertIn("code=Unauthorized", joined_logs)
        self.assertIn("new row violates row-level security policy", joined_logs)
        self.assertNotIn("secret-token-123", joined_logs)
        self.assertNotIn("sb_secret_xyz", joined_logs)
        self.assertNotIn(self.user.access_token, joined_logs)

    @patch("backend.routes.pdf.create_study_document")
    @patch("backend.routes.pdf.get_user_storage_client")
    def test_upload_pdf_rolls_back_storage_object_when_db_insert_fails(
        self,
        mock_get_storage: MagicMock,
        mock_create_doc: MagicMock,
    ):
        bucket_proxy = MagicMock()
        storage_client = MagicMock()
        storage_client.from_.return_value = bucket_proxy
        mock_get_storage.return_value = storage_client
        mock_create_doc.side_effect = HTTPException(
            status_code=502,
            detail="Supabase database operation failed.",
        )

        with self.assertLogs("edugenius.agents", level="ERROR") as logs:
            response = self.client.post(
                "/api/upload-pdf",
                files={"file": ("lecture.pdf", self.pdf_bytes, "application/pdf")},
            )

        self.assertEqual(response.status_code, 502)
        uploaded_path = bucket_proxy.upload.call_args.args[0]
        bucket_proxy.remove.assert_called_once_with([uploaded_path])

        joined_logs = "\n".join(logs.output)
        self.assertIn("stage=create_study_document", joined_logs)
        self.assertIn("status=502", joined_logs)
