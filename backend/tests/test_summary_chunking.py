"""Mocked tests for bounded, page-aware Summary Agent chunking."""

import json
import threading
import time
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
        logged_stages = []
        response_order = []
        active_calls = 0
        peak_calls = 0
        call_lock = threading.Lock()

        def ordered_response(*args, **kwargs):
            nonlocal active_calls, peak_calls
            with call_lock:
                active_calls += 1
                peak_calls = max(peak_calls, active_calls)
            response_order.append(len(response_order) + 1)
            time.sleep(0.001)
            with call_lock:
                active_calls -= 1
            return responses[len(response_order) - 1]

        with patch.object(summary_generate, "split_summary_text", return_value=chunks), \
             patch.object(summary_generate, "_call_chunk_provider", side_effect=ordered_response), \
             patch.object(summary_generate, "get_last_provider_metrics", return_value={}), \
             patch.object(summary_generate, "log_stage", side_effect=lambda stage, *a, **kw: logged_stages.append((stage, kw))):
            result = summary_generate.generate_summary_node({"lecture_text": "source", "difficulty": "Beginner"})
        self.assertIsNone(result["summary_error"])
        self.assertEqual(set(json.loads(result["raw_response"])), {"sections", "summary", "glossary", "study_order"})
        self.assertEqual(response_order, list(range(1, len(chunks) + 1)))
        self.assertEqual(len(response_order), len(chunks))
        self.assertEqual(peak_calls, 1)
        self.assertIn("summary_merging", [stage for stage, _ in logged_stages])
        parse_records = [(stage, fields) for stage, fields in logged_stages if stage == "summary_response_parsing"]
        self.assertEqual(len(parse_records), len(chunks))
        self.assertEqual([fields["chunk_index"] for _, fields in parse_records], list(range(1, len(chunks) + 1)))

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

    def test_large_lecture_and_merged_summary_survive_complete_json_validation(self):
        from backend.ai.agents.summary_agent.nodes.validate import validate_summary_node

        lecture = "--- Page 1 ---\n\n" + ("Cellular energy converts light into stored chemical energy. " * 700)
        chunks = split_summary_text(lecture, max_tokens=1600, max_chunks=24)
        self.assertGreater(len(chunks), 1)
        calls = []

        def make_chunk_response(*_args, **_kwargs):
            index = len(calls) + 1
            calls.append(index)
            return json.dumps(payload(f"Chunk {index}: " + ("source-grounded fact " * 180))), None, "OpenRouter"

        with patch.dict("os.environ", {"GROQ_TPM_BUDGET": "8000", "SUMMARY_CHUNK_TOKEN_BUDGET": "1600", "SUMMARY_MAX_CHUNKS": "24"}), \
             patch.object(summary_generate, "_call_chunk_provider", side_effect=make_chunk_response), \
             patch.object(summary_generate, "get_last_provider_metrics", return_value={}), \
             patch.object(summary_generate, "log_stage"):
            generated = summary_generate.generate_summary_node({
                "lecture_text": lecture,
                "difficulty": "Intermediate",
                "document_id": "mock-large-document",
            })

        raw_response = generated["raw_response"]
        self.assertIsNone(generated["summary_error"])
        self.assertEqual(len(calls), len(chunks))
        self.assertGreater(len(raw_response), 16000)
        validated = validate_summary_node({
            "raw_response": raw_response,
            "summary_provider": generated["summary_provider"],
            "summary_error": None,
            "difficulty": "Intermediate",
            "lecture_text": lecture,
        })
        self.assertIsNone(validated["summary_error"])
        self.assertEqual(len(validated["summary_data"]["sections"][0]["subheadings"][0]["points"]), len(chunks))

        from backend.models.study_pack import GenerateStudyPackResponse, StudyPack

        full_pack = {
            **validated["summary_data"],
            "mcqs": [
                {"question": f"Question {index}?", "options": {"A": "A", "B": "B", "C": "C", "D": "D"},
                 "answer": "A", "explanation": "The source supports this answer."}
                for index in range(20)
            ],
            "short_questions": [
                {"question": f"Short question {index}?", "answer": "Source-based response."}
                for index in range(5)
            ],
        }
        api_response = GenerateStudyPackResponse(
            study_pack=StudyPack.model_validate(full_pack),
            provider="OpenRouter",
            agent_providers={"summary_agent": "OpenRouter", "mcq_agent": "OpenRouter", "short_qa_agent": "OpenRouter"},
        )
        serialized_pack = json.dumps(api_response.model_dump(mode="json"))
        self.assertGreater(len(serialized_pack), 16000)
        self.assertEqual(len(api_response.study_pack.mcqs), 20)
        self.assertEqual(len(api_response.study_pack.short_questions), 5)


if __name__ == "__main__":
    unittest.main()
