"""Unit tests for Phase 4: Gemini embedding generation."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from backend.ai.rag.embeddings import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    EmbeddingGenerationError,
    clear_embedding_cache,
    embed_text,
    embed_texts,
    get_embedding_metrics,
)


class TestEmbeddingGeneration(unittest.TestCase):
    def setUp(self):
        clear_embedding_cache()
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

    def test_embedding_batching_and_cache_reuse_for_duplicate_and_changed_chunks(self):
        vec_a = [0.1] * EMBEDDING_DIMENSIONS
        vec_b = [0.2] * EMBEDDING_DIMENSIONS
        vec_c = [0.3] * EMBEDDING_DIMENSIONS
        self.client.models.embed_content.side_effect = [
            SimpleNamespace(embeddings=[SimpleNamespace(values=vec_a), SimpleNamespace(values=vec_b)]),
            SimpleNamespace(embeddings=[SimpleNamespace(values=vec_c)]),
        ]

        first = embed_texts(
            ["Chunk alpha", "Chunk beta", "Chunk alpha"],
            client=self.client,
            document_id="doc-1",
        )
        self.assertEqual(first, [vec_a, vec_b, vec_a])
        self.assertEqual(self.client.models.embed_content.call_count, 1)
        self.assertEqual(
            self.client.models.embed_content.call_args.kwargs["contents"],
            ["Chunk alpha", "Chunk beta"],
        )

        # Unchanged chunks hit cache; only changed chunk calls API.
        second = embed_texts(
            ["Chunk alpha", "Chunk gamma"],
            client=self.client,
            document_id="doc-1",
        )
        self.assertEqual(second, [vec_a, vec_c])
        self.assertEqual(self.client.models.embed_content.call_count, 2)
        self.assertEqual(self.client.models.embed_content.call_args.kwargs["contents"], "Chunk gamma")
        metrics = get_embedding_metrics()
        self.assertEqual(metrics["requests"], 2)
        self.assertEqual(metrics["cache_hits"], 2)

    def test_embedding_rate_limit_is_tracked_separately(self):
        rate_err = RuntimeError("429 resource_exhausted try again in 5s")
        rate_err.status_code = 429
        self.client.models.embed_content.side_effect = [
            rate_err,
            SimpleNamespace(embeddings=[SimpleNamespace(values=self.values)]),
        ]
        with patch("backend.ai.rag.embeddings.time.sleep"):
            result = embed_text("Rate limited chunk", client=self.client, retry_delay_seconds=0.1)
        self.assertEqual(len(result), EMBEDDING_DIMENSIONS)
        metrics = get_embedding_metrics()
        self.assertEqual(metrics["rate_limit_hits"], 1)
        self.assertIsNotNone(metrics["last_reset_at"])


if __name__ == "__main__":
    unittest.main()
