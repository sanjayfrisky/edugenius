"""Unit tests for Phase 3: intelligent text chunking."""

import unittest

from backend.ai.rag.chunking import chunk_document
from backend.ai.rag.schemas import ExtractedPage, IngestedDocument


def _document(*pages: str) -> IngestedDocument:
    extracted = [
        ExtractedPage(page_number=i, text=text, char_count=len(text), metadata={"section": str(i)})
        for i, text in enumerate(pages, start=1)
    ]
    return IngestedDocument(
        document_id="doc-1", user_id="user-1", title="Notes", file_name="notes.pdf",
        file_path="notes.pdf", total_pages=len(extracted),
        total_characters=sum(page.char_count for page in extracted), pages=extracted,
        metadata={"course": "biology"},
    )


class TestChunking(unittest.TestCase):
    def test_short_page_produces_one_chunk_with_source_metadata(self):
        chunks = chunk_document(_document("Short page text."))
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].content, "Short page text.")
        self.assertEqual(chunks[0].page_number, 1)
        self.assertEqual(chunks[0].metadata, {"course": "biology", "section": "1"})

    def test_long_page_is_split_and_chunk_indexes_are_contiguous(self):
        chunks = chunk_document(_document("alpha beta gamma delta " * 100), 80, 15)
        self.assertGreater(len(chunks), 1)
        self.assertEqual([chunk.chunk_index for chunk in chunks], list(range(len(chunks))))
        self.assertTrue(all(len(chunk.content) <= 80 for chunk in chunks))

    def test_adjacent_chunks_share_overlap(self):
        chunks = chunk_document(_document("one two three four five six seven eight nine ten"), 20, 5)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertTrue(any(set(chunks[i].content.split()) & set(chunks[i + 1].content.split())
                            for i in range(len(chunks) - 1)))

    def test_page_number_and_document_identity_are_preserved(self):
        chunks = chunk_document(_document("First page.", "Second page."))
        self.assertEqual([chunk.page_number for chunk in chunks], [1, 2])
        self.assertTrue(all((c.document_id, c.user_id) == ("doc-1", "user-1") for c in chunks))

    def test_duplicate_and_empty_pages_are_skipped_and_hashes_are_stable(self):
        chunks = chunk_document(_document("Repeated text", "", "Repeated text"))
        self.assertEqual(len(chunks), 1)
        self.assertEqual(len(chunks[0].content_hash), 64)
        self.assertEqual(chunk_document(_document("Repeated text"))[0].content_hash, chunks[0].content_hash)

    def test_invalid_size_or_overlap_is_rejected(self):
        with self.assertRaises(ValueError):
            chunk_document(_document("text"), 0, 0)
        with self.assertRaises(ValueError):
            chunk_document(_document("text"), 10, 10)


if __name__ == "__main__":
    unittest.main()
