"""Unit tests for Phase 4: Gemini embedding generation."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from backend.ai.rag.embeddings import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    EmbeddingGenerationError,
    embed_text,
)


class TestEmbeddingGeneration(unittest.TestCase):
    def setUp(self):
        self.values = [0.125] * EMBEDDING_DIMENSIONS
        self.client = MagicMock()
        self.client.models.embed_content.return_value = SimpleNamespace(
            embeddings=[SimpleNamespace(values=self.values)]
        )

    def test_sample_text_returns_768_dimensions_using_gemini_embedding_model(self):
        result = embed_text("Photosynthesis converts light into chemical energy.", client=self.client)
        self.assertEqual(len(result), 768)
        self.assertEqual(result[0], 0.125)
        self.client.models.embed_content.assert_called_once()
        kwargs = self.client.models.embed_content.call_args.kwargs
        self.assertEqual(kwargs["model"], EMBEDDING_MODEL)
        self.assertEqual(kwargs["config"].output_dimensionality, 768)

    def test_user_query_can_use_query_task_type(self):
        embed_text("What is photosynthesis?", task_type="RETRIEVAL_QUERY", client=self.client)
        self.assertEqual(
            self.client.models.embed_content.call_args.kwargs["config"].task_type,
            "RETRIEVAL_QUERY",
        )

    def test_retries_api_failure_then_succeeds(self):
        self.client.models.embed_content.side_effect = [
            RuntimeError("temporary provider failure"),
            SimpleNamespace(embeddings=[SimpleNamespace(values=self.values)]),
        ]
        with patch("backend.ai.rag.embeddings.time.sleep") as sleep:
            result = embed_text("Retry this", client=self.client, retry_delay_seconds=0.25)
        self.assertEqual(len(result), 768)
        self.assertEqual(self.client.models.embed_content.call_count, 2)
        sleep.assert_called_once_with(0.25)

    def test_reports_api_failure_after_configured_retries_without_leaking_details(self):
        self.client.models.embed_content.side_effect = RuntimeError("sensitive provider detail")
        with patch("backend.ai.rag.embeddings.time.sleep"):
            with self.assertRaises(EmbeddingGenerationError) as ctx:
                embed_text("Failure", client=self.client, max_retries=2)
        self.assertIn("2 attempt", str(ctx.exception))
        self.assertNotIn("sensitive", str(ctx.exception))
        self.assertEqual(self.client.models.embed_content.call_count, 2)

    def test_rejects_bad_response_dimensions_and_empty_text(self):
        self.client.models.embed_content.return_value = SimpleNamespace(
            embeddings=[SimpleNamespace(values=[0.0] * 767)]
        )
        with self.assertRaises(EmbeddingGenerationError):
            embed_text("Wrong dimensions", client=self.client)
        with self.assertRaises(ValueError):
            embed_text("  ", client=self.client)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=False)
    def test_uses_gemini_api_key_from_central_settings(self):
        from backend.core.config import get_settings

        get_settings.cache_clear()
        try:
            with patch("backend.ai.rag.embeddings.genai.Client") as client_factory:
                client_factory.return_value = self.client
                embed_text("Configured key", retry_delay_seconds=0)
            client_factory.assert_called_once_with(api_key="test-key")
        finally:
            get_settings.cache_clear()

    def test_missing_gemini_key_is_reported_without_constructing_client(self):
        from backend.core.config import get_settings

        get_settings.cache_clear()
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            with patch("backend.ai.rag.embeddings.genai.Client") as client_factory:
                try:
                    with self.assertRaises(EmbeddingGenerationError) as ctx:
                        embed_text("No key")
                    self.assertIn("GEMINI_API_KEY", str(ctx.exception))
                    client_factory.assert_not_called()
                finally:
                    get_settings.cache_clear()


if __name__ == "__main__":
    unittest.main()
