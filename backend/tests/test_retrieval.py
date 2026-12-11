"""Unit tests for Phase 7: semantic retrieval."""

from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from backend.ai.rag.retriever import RetrievalError, retrieve_chunks
from backend.core.security import AuthenticatedUser


def _row(chunk_id="chunk-1", page=4, similarity=0.91, user_id="user-1"):
    return {
        "chunk_id": chunk_id,
        "document_id": "doc-1",
        "user_id": user_id,
        "chunk_index": 2,
        "content": "The mitochondrion produces ATP through cellular respiration.",
        "page_number": page,
        "metadata": {"file_name": "biology.pdf", "chapter": "Cellular energy"},
        "content_hash": "abc123",
        "similarity": similarity,
    }


class TestSemanticRetrieval(unittest.TestCase):
    def setUp(self):
        self.user = AuthenticatedUser(user_id="user-1", email="student@example.com", access_token="jwt")
        self.embedding = [0.2] * 768
        self.embed = MagicMock(return_value=self.embedding)
        self.rpc = MagicMock(return_value=[_row()])

    def test_retrieves_ranked_match_and_preserves_page_source_metadata(self):
        chunks = retrieve_chunks(
            self.user,
            "Where is cellular energy produced?",
            embedding_fn=self.embed,
            rpc_fn=self.rpc,
        )
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].page_number, 4)
        self.assertEqual(chunks[0].metadata["file_name"], "biology.pdf")
        self.assertEqual(chunks[0].similarity, 0.91)
        self.embed.assert_called_once_with(
            "Where is cellular energy produced?", task_type="RETRIEVAL_QUERY"
        )

    def test_passes_top_k_threshold_and_optional_document_filter_to_rpc(self):
        retrieve_chunks(
            self.user,
            "ATP production",
            top_k=3,
            similarity_threshold=0.72,
            document_id="doc-1",
            embedding_fn=self.embed,
            rpc_fn=self.rpc,
        )
        params = self.rpc.call_args.args[1]
        self.assertEqual(params["match_count"], 3)
        self.assertEqual(params["similarity_threshold"], 0.72)
        self.assertEqual(params["filter_document_id"], "doc-1")
        self.assertEqual(len(params["query_embedding"]), 768)

    def test_rejects_invalid_query_parameters_and_wrong_vector_dimensions(self):
        with self.assertRaises(ValueError):
            retrieve_chunks(self.user, " ", embedding_fn=self.embed, rpc_fn=self.rpc)
        with self.assertRaises(ValueError):
            retrieve_chunks(self.user, "question", top_k=0, embedding_fn=self.embed, rpc_fn=self.rpc)
        with self.assertRaises(ValueError):
            retrieve_chunks(self.user, "question", similarity_threshold=1.5, embedding_fn=self.embed, rpc_fn=self.rpc)
        with self.assertRaises(RetrievalError):
            retrieve_chunks(self.user, "question", embedding_fn=lambda *_args, **_kwargs: [0.0], rpc_fn=self.rpc)

    def test_rpc_uses_user_scoped_client_and_named_function(self):
        from backend.ai.rag.retriever import _call_match_rpc

        client = MagicMock()
        client.rpc.return_value.execute.return_value.data = [_row()]
        with patch("backend.ai.rag.retriever.get_user_supabase_client", return_value=client) as get_client:
            params = {"query_embedding": self.embedding, "match_count": 5}
            result = _call_match_rpc(self.user, params)
        get_client.assert_called_once_with(self.user)
        client.rpc.assert_called_once_with("match_document_chunks", params)
        self.assertEqual(result[0]["user_id"], "user-1")

    def test_sql_rpc_explicitly_enforces_authenticated_owner_scope(self):
        migration_path = Path(__file__).parents[2] / "supabase" / "migrations" / "003_rag_match_chunks_rpc.sql"
        sql = migration_path.read_text(encoding="utf-8").lower()
        self.assertIn("security invoker", sql)
        self.assertIn("dc.user_id = (select auth.uid())", sql)
        self.assertIn("to authenticated", sql)
        self.assertIn("filter_document_id", sql)


if __name__ == "__main__":
    unittest.main()
