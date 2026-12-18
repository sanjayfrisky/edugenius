"""Strict summary JSON parsing and one-shot recovery tests."""

import json
import unittest
from unittest.mock import patch

from backend.ai.agents.summary_agent.nodes.validate import (
    _validate_summary_payload,
    validate_summary_node,
)
from backend.utils.json_parser import parse_json_response


VALID_SUMMARY = {
    "sections": [{"heading": "Cells", "overview": "Cells are units.", "subheadings": []}],
    "summary": ["Cells are units."],
    "glossary": [{"term": "cell", "definition": "A basic unit."}],
    "study_order": ["Cells"],
}


def summary_state(response):
    return {
        "raw_response": response,
        "summary_provider": "MockProvider",
        "lecture_text": "Cells are the basic units of life.",
        "difficulty": "Beginner",
    }


class SummaryJsonRepairTests(unittest.TestCase):
    def test_valid_json_does_not_call_repair(self):
        with patch(
            "backend.ai.agents.summary_agent.nodes.validate.generate_response"
        ) as repair:
            result = validate_summary_node(summary_state(json.dumps(VALID_SUMMARY)))
        self.assertEqual(result["summary_data"], VALID_SUMMARY)
        repair.assert_not_called()

    def test_escaped_quotes_parse_as_valid_json(self):
        payload = {**VALID_SUMMARY, "summary": ['The term "cell" is quoted.']}
        escaped = json.dumps(payload)
        self.assertEqual(_validate_summary_payload(parse_json_response(escaped))["summary"], payload["summary"])

    def test_unterminated_string_gets_one_repair_attempt(self):
        broken = '{"sections":[{"heading":"Cell \'unit\', "overview":"incomplete'
        with patch(
            "backend.ai.agents.summary_agent.nodes.validate.generate_response",
            return_value=(json.dumps(VALID_SUMMARY), None, "Groq"),
        ) as repair:
            result = validate_summary_node(summary_state(broken))
        self.assertEqual(result["summary_data"], VALID_SUMMARY)
        repair.assert_called_once()

    def test_truncated_json_gets_one_repair_attempt(self):
        broken = json.dumps(VALID_SUMMARY)[:-24]
        with patch(
            "backend.ai.agents.summary_agent.nodes.validate.generate_response",
            return_value=(json.dumps(VALID_SUMMARY), None, "Mistral"),
        ) as repair:
            result = validate_summary_node(summary_state(broken))
        self.assertEqual(result["summary_data"], VALID_SUMMARY)
        repair.assert_called_once()

    def test_missing_required_field_is_rejected(self):
        incomplete = {key: value for key, value in VALID_SUMMARY.items() if key != "glossary"}
        with self.assertRaisesRegex(ValueError, "glossary"):
            _validate_summary_payload(incomplete)

    def test_repair_failure_returns_no_summary_and_clear_error(self):
        with patch(
            "backend.ai.agents.summary_agent.nodes.validate.generate_response",
            return_value=("{truncated", None, "Groq"),
        ) as repair:
            result = validate_summary_node(summary_state("{broken"))
        self.assertIsNone(result["summary_data"])
        self.assertIn("after one repair attempt", result["summary_error"])
        repair.assert_called_once()

    def test_repair_provider_failure_returns_no_summary(self):
        with patch(
            "backend.ai.agents.summary_agent.nodes.validate.generate_response",
            return_value=(None, "All providers unavailable", None),
        ) as repair:
            result = validate_summary_node(summary_state("{broken"))
        self.assertIsNone(result["summary_data"])
        self.assertIn("All providers unavailable", result["summary_error"])
        repair.assert_called_once()


if __name__ == "__main__":
    unittest.main()
