"""Unit tests for Phase 7: semantic retrieval."""

from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from backend.ai.rag.retriever import (
    RetrievalError,
    _extract_supabase_error_fields,
    retrieve_chunks,
)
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

    def test_stage_callback_separates_query_embedding_from_vector_retrieval(self):
        stages = []

        retrieve_chunks(
            self.user,
            "ATP production",
            embedding_fn=self.embed,
            rpc_fn=self.rpc,
            stage_callback=stages.append,
        )

        self.assertEqual(stages, ["query_embedding", "vector_retrieval"])

    def test_extracts_only_allowlisted_supabase_error_fields(self):
        class APIError(Exception):
            code = "42501"
            status_code = 403

        error = APIError("raw SQL, token, prompt, and document content")
        with patch("backend.ai.rag.retriever.current_request_id", return_value="rag-request-1"):
            fields = _extract_supabase_error_fields(error)

        self.assertEqual(
            fields,
            {
                "error_code": "42501",
                "http_status": 403,
                "exception_class": "APIError",
                "request_id": "rag-request-1",
            },
        )
        self.assertNotIn("raw SQL", repr(fields))

    def test_extracts_http_status_from_response_and_omits_invalid_code(self):
        class APIError(Exception):
            code = "42501; private details"
            response = MagicMock(status_code=502)

        with patch("backend.ai.rag.retriever.current_request_id", return_value="rag-request-2"):
            fields = _extract_supabase_error_fields(APIError("not logged"))

        self.assertIsNone(fields["error_code"])
        self.assertEqual(fields["http_status"], 502)
        self.assertEqual(fields["exception_class"], "APIError")

    def test_installed_postgrest_api_error_reports_status_as_unavailable(self):
        from postgrest.exceptions import APIError

        error = APIError({"code": "42501", "message": "private", "details": None, "hint": None})
        with patch("backend.ai.rag.retriever.current_request_id", return_value="rag-request-sdk"):
            fields = _extract_supabase_error_fields(error)

        self.assertEqual(fields["error_code"], "42501")
        self.assertIsNone(fields["http_status"])
        self.assertEqual(fields["exception_class"], "APIError")
        self.assertEqual(fields["request_id"], "rag-request-sdk")

    def test_rpc_failure_logs_structured_fields_without_exception_text(self):
        class APIError(Exception):
            code = "42501"
            status_code = 403

        error = APIError("private SQL and access token")
        with (
            patch("backend.ai.rag.retriever.current_request_id", return_value="rag-request-3"),
            self.assertLogs("edugenius.rag.retrieval", level="ERROR") as captured,
            self.assertRaises(RetrievalError),
        ):
            retrieve_chunks(
                self.user,
                "ATP production",
                embedding_fn=self.embed,
                rpc_fn=MagicMock(side_effect=error),
            )

        log_text = "\n".join(captured.output)
        self.assertIn("request_id=rag-request-3", log_text)
        self.assertIn("error_code=42501", log_text)
        self.assertIn("http_status=403", log_text)
        self.assertIn("exception_class=APIError", log_text)
        self.assertNotIn("private SQL", log_text)
        self.assertNotIn("access token", log_text)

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
