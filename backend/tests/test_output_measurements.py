"""Parsing, validation, and bounded repair timing coverage."""

import json
import unittest
from unittest.mock import patch

from backend.ai.agents.summary_agent.nodes.validate import validate_summary_node


class OutputMeasurementTests(unittest.TestCase):
    def test_summary_parse_validation_and_one_repair_are_measured(self):
        valid = {
            "sections": [{"heading": "Cells", "overview": "Cell basics.", "subheadings": []}],
            "summary": ["Cells are basic units."],
            "glossary": [],
            "study_order": ["Cell structure"],
        }
        state = {
            "raw_response": "{broken", "summary_provider": "Groq",
            "lecture_text": "Cell biology.", "difficulty": "Beginner",
        }
        with patch(
            "backend.ai.agents.summary_agent.nodes.validate.generate_response",
            return_value=(json.dumps(valid), None, "Groq"),
        ), patch("backend.utils.performance.log_stage") as log_stage:
            result = validate_summary_node(state)
        self.assertIsNone(result["summary_error"])
        stages = [call.args[0] for call in log_stage.call_args_list]
        self.assertIn("summary_json_parsing", stages)
        self.assertIn("summary_json_validation", stages)
        self.assertIn("summary_json_repair", stages)
        self.assertEqual(stages.count("summary_json_repair"), 1)


if __name__ == "__main__":
    unittest.main()
