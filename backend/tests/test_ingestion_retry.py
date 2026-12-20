"""Focused tests for retrying an existing owned ingestion job."""

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.core.security import AuthenticatedUser, get_current_user
from backend.main import app


class TestIngestionRetryEndpoint(unittest.TestCase):
    def setUp(self):
        self.user = AuthenticatedUser(user_id="user-1", access_token="test-token")
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)
        self.job = {
            "id": "job-1", "document_id": "doc-1", "user_id": "user-1", "status": "failed",
            "total_chunks": 4, "processed_chunks": 0, "failed_chunks": 4,
            "error_message": "Document ingestion failed.",
            "current_stage": "storage_retrieval", "failed_stage": "storage_retrieval",
            "error_category": "storage_error", "diagnostic_message": "storage_retrieval failed (DocumentIngestionError).",
        }
        self.document = {"id": "doc-1", "user_id": "user-1", "file_path": "user-1/old/test.pdf"}

    def tearDown(self):
        app.dependency_overrides.clear()

    @patch("backend.routes.ingestion.fetch_latest_ingestion_job_for_document")
    @patch("backend.routes.ingestion.fetch_study_document")
    def test_latest_document_job_returns_owned_job_diagnostics(self, fetch_document, fetch_latest):
        fetch_document.return_value = self.document
        fetch_latest.return_value = self.job

        response = self.client.get("/api/ingestion/documents/doc-1/latest-job")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["id"], "job-1")
        self.assertEqual(body["status"], "failed")
        self.assertEqual(body["failed_stage"], "storage_retrieval")
        self.assertEqual(body["error_category"], "storage_error")
        self.assertEqual(body["diagnostic_message"], self.job["diagnostic_message"])
        self.assertEqual(body["processed_chunks"], 0)
        self.assertEqual(body["failed_chunks"], 4)
        fetch_document.assert_called_once_with(self.user, "doc-1")
        fetch_latest.assert_called_once_with(self.user, "doc-1")

    @patch("backend.routes.ingestion.fetch_latest_ingestion_job_for_document")
    @patch("backend.routes.ingestion.fetch_study_document", return_value=None)
    def test_foreign_document_is_hidden_without_querying_its_job(self, _fetch_document, fetch_latest):
        response = self.client.get("/api/ingestion/documents/doc-foreign/latest-job")

        self.assertEqual(response.status_code, 404)
        fetch_latest.assert_not_called()

    @patch("backend.routes.ingestion.fetch_latest_ingestion_job_for_document", return_value=None)
    @patch("backend.routes.ingestion.fetch_study_document")
    def test_owned_document_without_job_returns_404(self, fetch_document, _fetch_latest):
        fetch_document.return_value = self.document

        response = self.client.get("/api/ingestion/documents/doc-1/latest-job")

        self.assertEqual(response.status_code, 404)

    def test_latest_job_requires_authentication(self):
        app.dependency_overrides.clear()

        response = self.client.get("/api/ingestion/documents/doc-1/latest-job")

        self.assertEqual(response.status_code, 401)

    @patch("backend.routes.ingestion.ingestion_dispatcher.submit")
    @patch("backend.routes.ingestion.claim_failed_ingestion_job")
    @patch("backend.routes.ingestion.fetch_study_document")
    @patch("backend.routes.ingestion.fetch_ingestion_job")
    def test_failed_job_claims_and_queues_existing_document_once(
        self, fetch_job, fetch_document, claim, submit
    ):
        fetch_job.return_value = self.job
        fetch_document.return_value = self.document
        claim.return_value = {**self.job, "status": "processing", "current_stage": "retry_queued"}
        submit.return_value = object()

        response = self.client.post("/api/ingestion/retry/job-1")

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["id"], "job-1")
        self.assertEqual(response.json()["status"], "processing")
        fetch_document.assert_called_once_with(self.user, "doc-1")
        submit.assert_called_once_with(self.user, "doc-1", "job-1")
        claim.assert_called_once()

    @patch("backend.routes.ingestion.fetch_ingestion_job", return_value=None)
    def test_missing_or_unowned_job_returns_404(self, _fetch_job):
        response = self.client.post("/api/ingestion/retry/job-foreign")
        self.assertEqual(response.status_code, 404)

    def test_missing_jwt_is_rejected(self):
        app.dependency_overrides.clear()
        response = self.client.post("/api/ingestion/retry/job-1")
        self.assertEqual(response.status_code, 401)

    @patch("backend.routes.ingestion.fetch_ingestion_job")
    def test_non_failed_job_is_rejected(self, fetch_job):
        fetch_job.return_value = {**self.job, "status": "completed"}
        response = self.client.post("/api/ingestion/retry/job-1")
        self.assertEqual(response.status_code, 409)

    @patch("backend.routes.ingestion.fetch_ingestion_job", return_value=None)
    def test_missing_job_returns_not_found_without_dispatch(self, _fetch_job):
        response = self.client.post("/api/ingestion/retry/missing")
        self.assertEqual(response.status_code, 404)

    @patch("backend.routes.ingestion.update_ingestion_job")
    @patch("backend.routes.ingestion.ingestion_dispatcher.submit", side_effect=RuntimeError("private internal detail"))
    @patch("backend.routes.ingestion.claim_failed_ingestion_job")
    @patch("backend.routes.ingestion.fetch_study_document")
    @patch("backend.routes.ingestion.fetch_ingestion_job")
    def test_dispatch_failure_restores_failed_job_and_hides_details(
        self, fetch_job, fetch_document, claim, submit, update_job
    ):
        fetch_job.return_value = self.job
        fetch_document.return_value = self.document
        claim.return_value = {**self.job, "status": "processing"}

        response = self.client.post("/api/ingestion/retry/job-1")

        self.assertEqual(response.status_code, 502)
        self.assertNotIn("private internal detail", response.text)
        self.assertEqual(update_job.call_args.args[2]["status"], "failed")
        self.assertEqual(update_job.call_args.args[2]["failed_stage"], "storage_retrieval")

    @patch("backend.routes.ingestion.ingestion_dispatcher.submit", return_value=None)
    @patch("backend.routes.ingestion.update_ingestion_job")
    @patch("backend.routes.ingestion.claim_failed_ingestion_job")
    @patch("backend.routes.ingestion.fetch_study_document")
    @patch("backend.routes.ingestion.fetch_ingestion_job")
    def test_already_active_retry_is_rejected_and_prior_failure_restored(
        self, fetch_job, fetch_document, claim, update_job, _submit
    ):
        fetch_job.return_value = self.job
        fetch_document.return_value = self.document
        claim.return_value = {**self.job, "status": "processing"}

        response = self.client.post("/api/ingestion/retry/job-1")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(update_job.call_args.args[2]["status"], "failed")
        self.assertEqual(update_job.call_args.args[2]["diagnostic_message"], self.job["diagnostic_message"])

    @patch("backend.routes.ingestion.claim_failed_ingestion_job", return_value=None)
    @patch("backend.routes.ingestion.fetch_study_document")
    @patch("backend.routes.ingestion.fetch_ingestion_job")
    def test_atomic_claim_rejects_concurrent_retry_before_dispatch(
        self, fetch_job, fetch_document, _claim
    ):
        fetch_job.return_value = self.job
        fetch_document.return_value = self.document

        response = self.client.post("/api/ingestion/retry/job-1")

        self.assertEqual(response.status_code, 409)


if __name__ == "__main__":
    unittest.main()
