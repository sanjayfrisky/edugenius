"""Unit tests for Phase 5: ingestion batch processing."""

import unittest
from unittest.mock import MagicMock
from fastapi import HTTPException
from unittest.mock import patch

from backend.ai.rag.batch_processor import process_chunk_batches
from backend.ai.rag.schemas import DocumentChunk
from backend.core.security import AuthenticatedUser
from backend.routes.ingestion import get_ingestion_job_status


def _chunks(count: int) -> list[DocumentChunk]:
    return [
        DocumentChunk(
            document_id="doc-1", user_id="user-1", chunk_index=i,
            content=f"chunk content {i}", page_number=i // 10 + 1,
            content_hash=f"hash-{i}",
        )
        for i in range(count)
    ]


class TestBatchProcessing(unittest.TestCase):
    def setUp(self):
        self.user = AuthenticatedUser(user_id="user-1", email="student@example.com", access_token="test")
        self.embed = MagicMock(return_value=[0.1] * 768)
        self.insert = MagicMock(return_value=[])
        self.update = MagicMock(return_value={})
        self.existing = MagicMock(return_value=set())

    def run_processor(self, chunks, **kwargs):
        return process_chunk_batches(
            self.user, "job-1", chunks,
            embed_fn=self.embed,
            insert_fn=self.insert,
            update_fn=self.update,
            existing_hashes_fn=self.existing,
            **kwargs,
        )

    def test_100_chunks_are_processed_as_five_batches_of_20(self):
        result = self.run_processor(_chunks(100))
        self.assertEqual(result, {"total_chunks": 100, "processed_chunks": 100, "failed_chunks": 0})
        self.assertEqual(self.insert.call_count, 5)
        self.assertEqual([len(call.args[1]) for call in self.insert.call_args_list], [20] * 5)
        statuses = [call.kwargs.get("updates", {}).get("status") for call in self.update.call_args_list]
        self.assertIn("completed", statuses)

    def test_progress_is_checkpointed_after_successful_batches(self):
        self.run_processor(_chunks(5), batch_size=2)
        progress = [
            call.kwargs["updates"]["processed_chunks"]
            for call in self.update.call_args_list
            if "processed_chunks" in call.kwargs["updates"]
        ]
        self.assertTrue(all(value in progress for value in [2, 4, 5]))

    def test_failed_batch_retries_then_is_recorded(self):
        self.insert.side_effect = [RuntimeError("temporary"), []]
        result = self.run_processor(_chunks(2), batch_size=2, max_retries=2)
        self.assertEqual(self.insert.call_count, 2)
        self.assertEqual(result["processed_chunks"], 2)
        self.assertEqual(result["failed_chunks"], 0)

    def test_failed_batch_is_counted_and_job_marked_failed(self):
        self.insert.side_effect = RuntimeError("storage unavailable")
        result = self.run_processor(_chunks(2), batch_size=2, max_retries=2)
        self.assertEqual(result["failed_chunks"], 2)
        updates = [call.kwargs.get("updates", {}) for call in self.update.call_args_list]
        failure = next(update for update in updates if update.get("status") == "failed")
        self.assertNotIn("storage unavailable", failure["error_message"])
        self.assertTrue(any(update.get("failed_stage") == "vector_insertion" for update in updates))

    def test_resume_skips_hashes_already_stored_without_duplicate_inserts(self):
        self.existing.return_value = {f"hash-{i}" for i in range(3)}
        result = self.run_processor(_chunks(5), batch_size=2)
        self.assertEqual(result["processed_chunks"], 5)
        self.assertEqual(self.insert.call_count, 1)
        stored = self.insert.call_args.args[1]
        self.assertEqual([record["content_hash"] for record in stored], ["hash-3", "hash-4"])

    def test_embedding_vectors_are_validated_before_storage(self):
        self.embed.return_value = [0.1] * 767
        result = self.run_processor(_chunks(1), max_retries=1)
        self.assertEqual(result["failed_chunks"], 1)
        self.insert.assert_not_called()

    def test_embedding_failure_records_stage_and_sanitized_diagnostic(self):
        self.embed.side_effect = RuntimeError("secret-token and provider response")
        result = self.run_processor(_chunks(1), max_retries=1)

        self.assertEqual(result["failed_chunks"], 1)
        updates = [call.kwargs.get("updates", {}) for call in self.update.call_args_list]
        failed = next(update for update in updates if update.get("failed_stage"))
        self.assertEqual(failed["failed_stage"], "embedding_generation")
        self.assertEqual(failed["error_category"], "embedding_error")
        self.assertEqual(failed["diagnostic_message"], "embedding_generation failed (RuntimeError).")
        self.assertNotIn("secret-token", str(failed))
        self.assertNotIn("provider response", str(failed))
        statuses = [update.get("status") for update in updates]
        self.assertIn("failed", statuses)
        self.assertNotIn("completed", statuses)

    def test_vector_lookup_failure_is_recorded_before_batch_processing(self):
        self.existing.side_effect = RuntimeError("private database detail")
        with self.assertRaises(RuntimeError):
            self.run_processor(_chunks(1))

        updates = [call.kwargs.get("updates", {}) for call in self.update.call_args_list]
        failure = next(update for update in updates if update.get("failed_stage"))
        self.assertEqual(failure["failed_stage"], "vector_lookup")
        self.assertEqual(failure["error_category"], "vector_lookup_error")
        self.assertNotIn("private database detail", str(failure))

    @patch("backend.routes.ingestion.fetch_ingestion_job")
    def test_status_endpoint_reads_legacy_null_and_populated_diagnostics(self, fetch_job):
        base = {
            "id": "job-1", "document_id": "doc-1", "user_id": "user-1",
            "status": "failed", "total_chunks": 0, "processed_chunks": 0,
            "failed_chunks": 0,
        }
        fetch_job.return_value = {
            **base,
            "current_stage": None,
            "failed_stage": None,
            "error_category": None,
            "diagnostic_message": None,
        }
        legacy_status = get_ingestion_job_status("job-1", self.user)
        self.assertIsNone(legacy_status.current_stage)
        self.assertIsNone(legacy_status.failed_stage)
        self.assertIsNone(legacy_status.error_category)
        self.assertIsNone(legacy_status.diagnostic_message)

        fetch_job.return_value = {
            **base,
            "current_stage": "pdf_extraction",
            "failed_stage": "pdf_extraction",
            "error_category": "pdf_parse_error",
            "diagnostic_message": "pdf_extraction failed (PdfReadError).",
        }
        populated_status = get_ingestion_job_status("job-1", self.user)
        self.assertEqual(populated_status.current_stage, "pdf_extraction")
        self.assertEqual(populated_status.failed_stage, "pdf_extraction")
        self.assertEqual(populated_status.error_category, "pdf_parse_error")
        self.assertEqual(populated_status.diagnostic_message, "pdf_extraction failed (PdfReadError).")
        self.assertEqual(fetch_job.call_count, 2)
        self.assertTrue(all(call.args == (self.user, "job-1") for call in fetch_job.call_args_list))

        fetch_job.return_value = None
        with self.assertRaises(HTTPException) as ctx:
            get_ingestion_job_status("other-user-job", self.user)
        self.assertEqual(ctx.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
