"""Regression tests for MCQ Agent count, structure, and duplicate handling."""

import json
import unittest
from unittest.mock import patch

from backend.ai.agents.mcq_agent.graph import mcq_graph
from backend.ai.agents.nodes.supervisor_nodes import assemble_study_pack_node


def _mcq(index: int, question: str | None = None) -> dict:
    return {
        "question": question or f"Which concept is described by item {index}?",
        "options": {"A": "First", "B": "Second", "C": "Third", "D": "Fourth"},
        "answer": "A",
        "explanation": f"The source material supports item {index}.",
    }


def _response(mcqs: list[dict]) -> str:
    return json.dumps({"mcqs": mcqs})


class TestMCQAgent(unittest.TestCase):
    def _invoke_with_responses(self, *responses: list[dict]) -> tuple[dict, object]:
        provider = patch(
            "backend.ai.agents.mcq_agent.nodes.generate.generate_response",
            side_effect=[(_response(items), None, "TestProvider") for items in responses],
        )
        mock_generate = provider.start()
        self.addCleanup(provider.stop)
        result = mcq_graph.invoke({
            "lecture_text": "Cell biology source material with enough facts for questions.",
            "difficulty": "Beginner",
        })
        return result, mock_generate

    def test_18_questions_retries_only_for_the_missing_two(self):
        result, generate = self._invoke_with_responses(
            [_mcq(i) for i in range(18)],
            [_mcq(18), _mcq(19)],
        )
        self.assertEqual(len(result["mcqs_data"]), 20)
        self.assertIsNone(result.get("mcq_error"))
        self.assertEqual(generate.call_count, 2)
        retry_prompt = generate.call_args_list[1].args[0]
        self.assertIn("EXACTLY 2 NEW unique MCQs", retry_prompt)
        self.assertIn("EXISTING QUESTIONS TO AVOID", retry_prompt)

    def test_exactly_20_valid_questions_succeeds_without_retry(self):
        result, generate = self._invoke_with_responses([_mcq(i) for i in range(20)])
        self.assertEqual(len(result["mcqs_data"]), 20)
        self.assertIsNone(result.get("mcq_error"))
        self.assertEqual(generate.call_count, 1)

    def test_22_valid_questions_are_trimmed_to_exactly_20(self):
        result, generate = self._invoke_with_responses([_mcq(i) for i in range(22)])
        self.assertEqual(len(result["mcqs_data"]), 20)
        self.assertEqual(result["mcqs_data"][-1]["question"], _mcq(19)["question"])
        self.assertIsNone(result.get("mcq_error"))
        self.assertEqual(generate.call_count, 1)

    def test_duplicate_questions_are_removed_and_missing_item_is_regenerated(self):
        first_batch = [_mcq(i) for i in range(19)]
        first_batch.append(_mcq(19, " WHICH concept is described by item 0!!! "))
        result, generate = self._invoke_with_responses(first_batch, [_mcq(20)])
        self.assertEqual(len(result["mcqs_data"]), 20)
        questions = [item["question"].casefold().strip(" !?.") for item in result["mcqs_data"]]
        self.assertEqual(len(questions), len(set(questions)))
        self.assertEqual(generate.call_count, 2)

    def test_invalid_structure_is_skipped_and_replaced(self):
        initial = [_mcq(i) for i in range(19)]
        invalid = _mcq(19)
        invalid["options"] = {"A": "Only one"}
        initial.append(invalid)
        result, generate = self._invoke_with_responses(initial, [_mcq(20)])
        self.assertEqual(len(result["mcqs_data"]), 20)
        self.assertEqual(result["mcqs_data"][-1]["question"], _mcq(20)["question"])
        self.assertEqual(generate.call_count, 2)
        self.assertEqual(set(result["mcqs_data"][0]["options"]), {"A", "B", "C", "D"})
        self.assertIn(result["mcqs_data"][0]["answer"], {"A", "B", "C", "D"})
        self.assertTrue(result["mcqs_data"][0]["explanation"])

    def test_invalid_answer_and_missing_explanation_are_regenerated(self):
        initial = [_mcq(i) for i in range(18)]
        invalid_answer = _mcq(18)
        invalid_answer["answer"] = "E"
        missing_explanation = _mcq(19)
        missing_explanation.pop("explanation")
        result, generate = self._invoke_with_responses(initial + [invalid_answer, missing_explanation], [_mcq(20), _mcq(21)])
        self.assertEqual(len(result["mcqs_data"]), 20)
        self.assertTrue(all(item["explanation"] for item in result["mcqs_data"]))
        self.assertEqual(generate.call_count, 2)

    def test_study_pack_assembly_receives_exactly_20_valid_mcqs(self):
        result, _ = self._invoke_with_responses([_mcq(i) for i in range(22)])
        assembled = assemble_study_pack_node({
            "summary_data": {
                "summary": [], "sections": [], "glossary": [], "study_order": [],
            },
            "mcqs_data": result["mcqs_data"],
            "short_qa_data": [{"question": f"Q{i}", "answer": "A"} for i in range(5)],
            "mcq_provider": "TestProvider",
            "summary_provider": "TestProvider",
            "short_qa_provider": "TestProvider",
        })
        self.assertIsNone(assembled["error"])
        self.assertEqual(len(assembled["study_pack"]["mcqs"]), 20)

    def test_exhausted_retries_return_agent_error_without_raising(self):
        result, generate = self._invoke_with_responses(
            [_mcq(i) for i in range(18)],
            [],
            [],
        )
        self.assertEqual(generate.call_count, 3)
        self.assertIsNone(result["mcqs_data"])
        self.assertIn("after 3 generation attempts", result["mcq_error"])


if __name__ == "__main__":
    unittest.main()
