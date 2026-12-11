"""Unit tests for Phase 8: grounded RAG answers."""

import unittest
from unittest.mock import MagicMock

from backend.ai.rag.rag_chain import RAGChainError, answer_with_rag
from backend.ai.rag.schemas import RetrievedChunk
from backend.core.security import AuthenticatedUser


def _chunk(index=1, content="Mitochondria produce ATP during cellular respiration.", document_id="doc-1"):
    return RetrievedChunk(
        chunk_id=f"chunk-{index}", document_id=document_id, user_id="user-1",
        chunk_index=index, content=content, page_number=7,
        metadata={"file_name": "biology.pdf"}, content_hash=f"hash-{index}", similarity=0.88,
    )


class TestRAGAnswerGeneration(unittest.TestCase):
    def setUp(self):
        self.user = AuthenticatedUser(user_id="user-1", email="student@example.com", access_token="test")
        self.retrieve = MagicMock(return_value=[_chunk()])
        self.llm = MagicMock(return_value=("Mitochondria produce ATP [S1].", None, "Gemini"))

    def test_answer_uses_retrieved_pdf_context_and_returns_citations(self):
        result = answer_with_rag(
            self.user,
            "Where is ATP produced?",
            document_id="doc-1",
            retrieval_fn=self.retrieve,
            llm_fn=self.llm,
        )
        prompt = self.llm.call_args.args[0]
        self.assertIn("Mitochondria produce ATP", prompt)
        self.assertIn("[S1] biology.pdf — page 7", prompt)
        self.assertIn("using only the supplied study excerpts", prompt)
        self.assertIn("Never add facts", prompt)
        self.assertEqual(result["provider"], "Gemini")
        self.assertEqual(result["sources"][0]["document_name"], "biology.pdf")
        self.assertEqual(result["sources"][0]["page_number"], 7)
        self.assertEqual(result["retrieved_chunks"][0].chunk_id, "chunk-1")

    def test_missing_context_returns_clear_answer_without_calling_llm(self):
        self.retrieve.return_value = []
        result = answer_with_rag(
            self.user, "Question not in material", retrieval_fn=self.retrieve, llm_fn=self.llm,
        )
        self.assertIn("couldn't find relevant information", result["answer"])
        self.assertEqual(result["sources"], [])
        self.assertEqual(result["retrieved_chunks"], [])
        self.llm.assert_not_called()

    def test_context_budget_limits_prompt_and_source_list(self):
        self.retrieve.return_value = [
            _chunk(1, "A" * 80),
            _chunk(2, "B" * 80),
        ]
        answer_with_rag(
            self.user, "Question", max_context_chars=60,
            retrieval_fn=self.retrieve, llm_fn=self.llm,
        )
        prompt = self.llm.call_args.args[0]
        context = prompt.split("STUDENT QUESTION:")[0].split("STUDY EXCERPTS:\n", 1)[1].strip()
        self.assertLessEqual(len(context), 60)

    def test_document_title_fallback_is_resolved_for_citation(self):
        chunk = _chunk()
        chunk.metadata = {}
        lookup = MagicMock(return_value={"title": "Biology Unit 4", "file_name": "unit4.pdf"})
        result = answer_with_rag(
            self.user, "ATP?", retrieval_fn=lambda *_args, **_kwargs: [chunk],
            llm_fn=self.llm, document_lookup_fn=lookup,
        )
        lookup.assert_called_once_with(self.user, "doc-1")
        self.assertEqual(result["sources"][0]["document_name"], "Biology Unit 4")

    def test_generation_failure_is_reported_as_rag_error(self):
        self.llm.return_value = (None, "provider unavailable", None)
        with self.assertRaises(RAGChainError):
            answer_with_rag(self.user, "Question", retrieval_fn=self.retrieve, llm_fn=self.llm)

    def test_invalid_request_and_retrieval_failure_are_handled(self):
        with self.assertRaises(ValueError):
            answer_with_rag(self.user, " ", retrieval_fn=self.retrieve, llm_fn=self.llm)
        with self.assertRaises(RAGChainError):
            answer_with_rag(
                self.user, "Question", retrieval_fn=MagicMock(side_effect=RuntimeError("failure")),
                llm_fn=self.llm,
            )


if __name__ == "__main__":
    unittest.main()
