"""Short-answer schema validation and bounded recovery tests."""

import json
import unittest
from unittest.mock import patch

from backend.ai.agents.short_qa_agent.graph import short_qa_graph
from backend.ai.agents.short_qa_agent.nodes.validate import _validate_short_qa_payload


def _payload(count=5):
    return {"short_questions": [
        {"question": f"Question {index}?", "answer": f"Model answer {index}."}
        for index in range(count)
    ]}


class ShortQAAgentTests(unittest.TestCase):
    def test_valid_unicode_answers_pass(self):
        payload = _payload()
        payload["short_questions"][0]["answer"] = "La célula produce energía 🧬."
        self.assertEqual(len(_validate_short_qa_payload(payload)), 5)

    def test_missing_answer_and_non_string_answer_are_rejected(self):
        missing = _payload()
        del missing["short_questions"][0]["answer"]
        with self.assertRaisesRegex(ValueError, "missing question or model answer"):
            _validate_short_qa_payload(missing)
        invalid = _payload()
        invalid["short_questions"][0]["answer"] = None
        with self.assertRaisesRegex(ValueError, "missing question or model answer"):
            _validate_short_qa_payload(invalid)

    def test_malformed_first_response_gets_one_bounded_regeneration(self):
        responses = [
            ("{broken", None, "Groq"),
            (json.dumps(_payload(), ensure_ascii=False), None, "Groq"),
        ]
        with patch(
            "backend.ai.agents.short_qa_agent.nodes.generate.generate_response",
            side_effect=responses,
        ) as generate:
            result = short_qa_graph.invoke({"lecture_text": "Cells make energy.", "difficulty": "Beginner"})
        self.assertIsNone(result.get("short_qa_error"))
        self.assertEqual(len(result["short_qa_data"]), 5)
        self.assertEqual(generate.call_count, 2)

    def test_malformed_responses_stop_after_two_generation_attempts(self):
        with patch(
            "backend.ai.agents.short_qa_agent.nodes.generate.generate_response",
            return_value=("{broken", None, "Groq"),
        ) as generate:
            result = short_qa_graph.invoke({"lecture_text": "Cells make energy.", "difficulty": "Beginner"})
        self.assertIsNone(result["short_qa_data"])
        self.assertIn("after 2 generation attempts", result["short_qa_error"])
        self.assertEqual(generate.call_count, 2)

    def test_provider_failure_does_not_trigger_validation_regeneration(self):
        with patch(
            "backend.ai.agents.short_qa_agent.nodes.generate.generate_response",
            return_value=(None, "All providers unavailable", None),
        ) as generate:
            result = short_qa_graph.invoke({"lecture_text": "Cells make energy.", "difficulty": "Beginner"})
        self.assertIn("All providers unavailable", result["short_qa_error"])
        self.assertEqual(generate.call_count, 1)


if __name__ == "__main__":
    unittest.main()
