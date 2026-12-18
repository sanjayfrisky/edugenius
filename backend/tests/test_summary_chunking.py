"""Mocked tests for bounded, page-aware Summary Agent chunking."""

import json
import unittest
from unittest.mock import patch

from backend.ai.agents.summary_agent.chunking import merge_summary_chunks, split_summary_text
from backend.ai.agents.summary_agent.nodes import generate as summary_generate


def payload(point="Cells are the basic units."):
    return {
        "sections": [{"heading": "Cells", "overview": "Cell overview.", "subheadings": [
            {"title": "Cell basics", "points": [point]},
        ]}],
        "summary": [point],
        "glossary": [{"term": "cell", "definition": "A basic unit."}],
        "study_order": ["Cells"],
    }


class SummaryChunkingTests(unittest.TestCase):
    def test_chunks_preserve_source_and_page_references(self):
        text = "--- Page 1 ---\n\n" + ("Alpha concept explains something. " * 24)
        text += "\n\n--- Page 2 ---\n\n" + ("Beta concept explains something. " * 24)
        chunks = split_summary_text(text, max_tokens=80)
        self.assertGreater(len(chunks), 1)
        self.assertIn(1, {page for chunk in chunks for page in chunk.pages})
        self.assertIn(2, {page for chunk in chunks for page in chunk.pages})
        reconstructed = " ".join(chunk.text for chunk in chunks)
        self.assertIn("Alpha concept", reconstructed)
        self.assertIn("Beta concept", reconstructed)

    def test_chunk_limit_fails_explicitly_without_silent_drop(self):
        with self.assertRaisesRegex(ValueError, "requires"):
            split_summary_text("one two three. " * 80, max_tokens=10, max_chunks=1)

    def test_merge_deduplicates_repeated_points_and_terms(self):
        duplicate = payload("Repeated key point.")
        duplicate["sections"][0]["subheadings"][0]["points"].append("Repeated key point.")
        result = merge_summary_chunks([duplicate, duplicate])
        points = result["sections"][0]["subheadings"][0]["points"]
        self.assertEqual(points, ["Repeated key point."])
        self.assertEqual(len(result["glossary"]), 1)

    def test_generation_uses_each_chunk_and_returns_existing_schema(self):
        chunks = split_summary_text("--- Page 1 ---\n\n" + ("First topic sentence. " * 25), max_tokens=60)
        responses = [(json.dumps(payload(f"Point {index}.")), None, "Groq") for index in range(1, len(chunks) + 1)]
        with patch.object(summary_generate, "split_summary_text", return_value=chunks), \
             patch.object(summary_generate, "_call_chunk_provider", side_effect=responses), \
             patch.object(summary_generate, "get_last_provider_metrics", return_value={}), \
             patch.object(summary_generate, "log_stage"):
            result = summary_generate.generate_summary_node({"lecture_text": "source", "difficulty": "Beginner"})
        self.assertIsNone(result["summary_error"])
        self.assertEqual(set(json.loads(result["raw_response"])), {"sections", "summary", "glossary", "study_order"})
        self.assertEqual(len(responses), len(chunks))

    def test_transient_error_retries_only_affected_chunk_once(self):
        chunks = split_summary_text("Page A content. Page B content.", max_tokens=20)
        calls = []
        def call(prompt, *args, **kwargs):
            calls.append(prompt)
            if len(calls) == 1:
                return None, "[timeout] temporary provider timeout", "Gemini"
            return json.dumps(payload()), None, "Groq"
        with patch.object(summary_generate, "_call_chunk_provider", side_effect=call), \
             patch.object(summary_generate, "get_last_provider_metrics", return_value={}), \
             patch.object(summary_generate, "log_stage"):
            chunk = split_summary_text("Page A content.", max_tokens=20)[0]
            result = summary_generate._generate_one_chunk(chunk, 1, "Beginner")
        self.assertIsNone(result[1])
        self.assertEqual(result[3], 1)
        self.assertEqual(len(calls), 2)

    def test_failed_chunk_is_reported_without_partial_summary_success(self):
        chunks = split_summary_text("Source sentence. " * 100, max_tokens=20, max_chunks=100)
        with patch.object(summary_generate, "split_summary_text", return_value=chunks), \
             patch.object(summary_generate, "_generate_one_chunk", return_value=(None, "[timeout] failed", "Gemini", 1, {})), \
             patch.object(summary_generate, "log_stage"):
            result = summary_generate.generate_summary_node({"lecture_text": "source"})
        self.assertIsNone(result["raw_response"])
        self.assertIsNotNone(result["summary_error"])
        self.assertIn("chunk 1/", result["summary_error"])


if __name__ == "__main__":
    unittest.main()
