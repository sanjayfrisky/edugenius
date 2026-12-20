"""Tests for safe, stage-specific ingestion diagnostics."""

import unittest
from unittest.mock import MagicMock, patch

from backend.ai.rag.diagnostics import STAGE_CATEGORIES, USER_ERROR, ingestion_stage
from backend.core.security import AuthenticatedUser
from backend.workers.ingestion_dispatcher import IngestionDispatcher


class TestIngestionDiagnostics(unittest.TestCase):
    def setUp(self):
        self.user = AuthenticatedUser(user_id="user-1", email="student@example.com", access_token="hidden")
        self.update = MagicMock()

    def test_each_pipeline_stage_records_failure_without_exception_text(self):
        for stage, category in STAGE_CATEGORIES.items():
            with self.subTest(stage=stage):
                self.update.reset_mock()
                with self.assertRaises(RuntimeError):
                    with ingestion_stage(
                        self.user,
                        "job-1",
                        "doc-1",
                        stage,
                        update_fn=self.update,
                    ):
                        raise RuntimeError("secret-token and private PDF contents")

                failure = next(
                    call.kwargs["updates"]
                    for call in self.update.call_args_list
                    if call.kwargs.get("updates", {}).get("failed_stage")
                )
                self.assertEqual(failure["failed_stage"], stage)
                self.assertEqual(failure["error_category"], category)
                self.assertEqual(failure["error_message"], USER_ERROR)
                self.assertEqual(failure["diagnostic_message"], f"{stage} failed (RuntimeError).")
                self.assertNotIn("secret-token", str(failure))
                self.assertNotIn("private PDF", str(failure))

    def test_successful_stage_records_completion_without_failure(self):
        with ingestion_stage(self.user, "job-1", "doc-1", "chunk_creation", update_fn=self.update):
            pass

        updates = [call.kwargs["updates"] for call in self.update.call_args_list]
        self.assertEqual(updates[0]["current_stage"], "chunk_creation")
        self.assertEqual(updates[-1]["current_stage"], "chunk_creation_completed")
        self.assertFalse(any("failed_stage" in update for update in updates))

    @patch("backend.db.crud.fetch_ingestion_job")
    @patch("backend.ai.rag.diagnostics.update_ingestion_job")
    @patch("backend.workers.ingestion_dispatcher.run_ingestion_worker")
    def test_dispatcher_fallback_preserves_existing_stage_diagnostics(
        self, worker, update_job, fetch_job
    ):
        fetch_job.return_value = {"failed_stage": "embedding_generation"}
        worker.side_effect = RuntimeError("must not replace recorded diagnostics")
        dispatcher = IngestionDispatcher(max_workers=1, max_queued=0)
        try:
            dispatcher._run(
                self.user,
                "doc-1",
                "job-1",
            )
        finally:
            dispatcher.shutdown()

        updates = update_job.call_args.kwargs["updates"]
        self.assertEqual(updates["status"], "failed")
        self.assertEqual(updates["error_message"], USER_ERROR)
        self.assertNotIn("failed_stage", updates)
        self.assertNotIn("diagnostic_message", updates)


if __name__ == "__main__":
    unittest.main()
