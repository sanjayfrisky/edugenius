"""Tests for sanitized Supabase diagnostics on ingestion job updates."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from postgrest.exceptions import APIError

from backend.db.crud import _run_query, _safe_supabase_error_fields


class _FailingQuery:
    def __init__(self, error):
        self.error = error

    def execute(self):
        raise self.error


class TestCrudDiagnostics(unittest.TestCase):
    def test_postgrest_api_error_exposes_code_but_no_http_status(self):
        error = APIError(
            {"code": "42501", "message": "redacted", "details": None, "hint": None}
        )

        self.assertEqual(
            _safe_supabase_error_fields(error), ("42501", "unavailable", "APIError")
        )

    def test_safe_http_status_and_code_are_extracted(self):
        error = RuntimeError("must never be logged")
        error.code = "pgrst116"
        error.response = SimpleNamespace(status_code=409)

        self.assertEqual(
            _safe_supabase_error_fields(error), ("PGRST116", "409", "RuntimeError")
        )

    def test_invalid_error_code_and_status_are_suppressed(self):
        error = RuntimeError("private message")
        error.code = "secret value containing spaces"
        error.status_code = 999

        self.assertEqual(
            _safe_supabase_error_fields(error),
            ("unavailable", "unavailable", "RuntimeError"),
        )

    @patch("backend.db.crud.current_request_id", return_value="request-safe-id")
    def test_ingestion_update_logs_safe_fields_before_generic_502(self, _request_id):
        error = RuntimeError("private SQL, token, and PDF content")
        error.code = "42501"
        error.status_code = 403

        with self.assertLogs("edugenius.agents", level="ERROR") as captured:
            with self.assertRaises(HTTPException) as raised:
                _run_query(
                    _FailingQuery(error), diagnostic_operation="ingestion_job_update"
                )

        self.assertEqual(raised.exception.status_code, 502)
        self.assertEqual(raised.exception.detail, "Supabase database operation failed.")
        log = " ".join(captured.output)
        self.assertIn("request_id=request-safe-id", log)
        self.assertIn("operation=ingestion_job_update", log)
        self.assertIn("error_code=42501", log)
        self.assertIn("http_status=403", log)
        self.assertIn("exception_type=RuntimeError", log)
        self.assertNotIn("private SQL", log)
        self.assertNotIn("token", log)
        self.assertNotIn("PDF content", log)


if __name__ == "__main__":
    unittest.main()
