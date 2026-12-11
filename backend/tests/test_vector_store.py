"""Unit tests for Phase 6: Supabase vector storage."""

import unittest
from unittest.mock import patch

from backend.ai.rag.vector_store import (
    VectorStoreError,
    delete_document_chunks,
    get_document_chunks,
    replace_document_chunks,
    store_chunk_batch,
)
from backend.core.security import AuthenticatedUser
from backend.db.crud import upsert_document_chunks


def _record(index=0, *, user_id="user-1", document_id="doc-1", content_hash=None):
    return {
        "document_id": document_id,
        "user_id": user_id,
        "chunk_index": index,
        "content": f"chunk {index}",
        "page_number": 1,
        "metadata": {"source": "lecture.pdf"},
        "content_hash": content_hash or f"hash-{index}",
        "embedding_model": "gemini-embedding-001",
        "embedding": [0.25] * 768,
    }


class TestVectorStore(unittest.TestCase):
    def setUp(self):
        self.user = AuthenticatedUser(user_id="user-1", email="student@example.com", access_token="test")

    @patch("backend.ai.rag.vector_store.upsert_document_chunks")
    def test_stores_sample_embedding_with_dimension_validation(self, upsert):
        upsert.return_value = [{"id": "chunk-row-1", "content_hash": "hash-0"}]
        result = store_chunk_batch(self.user, [_record()])
        self.assertEqual(result[0]["id"], "chunk-row-1")
        payload = upsert.call_args.args[1][0]
        self.assertEqual(len(payload["embedding"]), 768)
        self.assertEqual(payload["embedding_model"], "gemini-embedding-001")

    @patch("backend.ai.rag.vector_store.upsert_document_chunks")
    def test_rejects_wrong_dimensions_and_cross_user_records(self, upsert):
        bad_dimension = _record()
        bad_dimension["embedding"] = [0.0] * 767
        with self.assertRaises(VectorStoreError):
            store_chunk_batch(self.user, [bad_dimension])
        with self.assertRaises(VectorStoreError):
            store_chunk_batch(self.user, [_record(user_id="someone-else")])
        upsert.assert_not_called()

    @patch("backend.ai.rag.vector_store.upsert_document_chunks")
    def test_duplicate_hash_in_same_batch_is_rejected_before_database_write(self, upsert):
        with self.assertRaises(VectorStoreError):
            store_chunk_batch(self.user, [_record(0), _record(1, content_hash="hash-0")])
        upsert.assert_not_called()

    @patch("backend.ai.rag.vector_store._fetch_document_chunks")
    def test_retrieves_stored_records_in_model_form(self, fetch):
        fetch.return_value = [{
            **_record(), "id": "chunk-row-1", "created_at": "2026-01-01T00:00:00Z",
        }]
        rows = get_document_chunks(self.user, "doc-1")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].content, "chunk 0")
        self.assertEqual(len(rows[0].embedding), 768)
        fetch.assert_called_once_with(self.user, "doc-1")

    @patch("backend.ai.rag.vector_store.store_chunk_batch")
    @patch("backend.ai.rag.vector_store.delete_document_chunks")
    def test_reindex_deletes_old_chunks_then_inserts_new_batches(self, delete, store):
        store.side_effect = lambda _user, records: [{"content_hash": row["content_hash"]} for row in records]
        count = replace_document_chunks(self.user, "doc-1", [_record(i) for i in range(5)], batch_size=2)
        delete.assert_called_once_with(self.user, "doc-1")
        self.assertEqual([len(call.args[1]) for call in store.call_args_list], [2, 2, 1])
        self.assertEqual(count, 5)

    @patch("backend.ai.rag.vector_store._delete_document_chunks", return_value=3)
    def test_document_delete_is_owner_scoped_and_returns_removed_count(self, delete):
        self.assertEqual(delete_document_chunks(self.user, "doc-1"), 3)
        delete.assert_called_once_with(self.user, "doc-1")

    @patch("backend.db.crud.get_user_supabase_client")
    def test_database_upsert_uses_document_hash_conflict_key(self, get_client):
        client = get_client.return_value
        query = client.table.return_value
        query.upsert.return_value = query
        query.select.return_value = query
        query.execute.return_value.data = [{"id": "row-1"}]
        result = upsert_document_chunks(self.user, [_record()])
        self.assertEqual(result, [{"id": "row-1"}])
        query.upsert.assert_called_once_with([_record()], on_conflict="document_id,content_hash")


if __name__ == "__main__":
    unittest.main()
