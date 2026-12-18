"""Offline integration coverage for concurrent study-pack agent generation."""

import json
import os
import threading
import unittest
from unittest.mock import patch

from backend.ai.agents import graph as supervisor
from backend.ai.agents.graph import (
    build_supervisor_graph,
    clear_study_pack_caches,
    coordinate_study_pack,
)
from backend.models.study_pack import StudyPack


class StudyPackParallelTests(unittest.TestCase):
    def setUp(self):
        clear_study_pack_caches()

    def tearDown(self):
        clear_study_pack_caches()
    def test_parallel_agents_preserve_difficulty_and_validated_outputs(self):
        summary = {
            "sections": [{"heading": "Cells", "overview": "Cell basics", "subheadings": []}],
            "summary": ["Cells are basic units."],
            "glossary": [],
            "study_order": ["Cells"],
        }
        mcqs = {
            "mcqs": [
                {
                    "question": f"Question {index}?",
                    "options": {"A": "One", "B": "Two", "C": "Three", "D": "Four"},
                    "answer": "A",
                    "explanation": "The source supports this answer.",
                }
                for index in range(20)
            ]
        }
        short = {
            "short_questions": [
                {"question": f"Short {index}?", "answer": "A source-based answer."}
                for index in range(5)
            ]
        }

        for difficulty in ("Beginner", "Intermediate", "Advanced"):
            with self.subTest(difficulty=difficulty):
                barrier = threading.Barrier(3)

                def response_after_parallel_start(payload):
                    def respond(*_args, **_kwargs):
                        barrier.wait(timeout=2)
                        return json.dumps(payload), None, "TestProvider"
                    return respond

                summary_mock = patch(
                    "backend.ai.agents.summary_agent.nodes.generate.generate_response",
                    side_effect=response_after_parallel_start(summary),
                )
                mcq_mock = patch(
                    "backend.ai.agents.mcq_agent.nodes.generate.generate_response",
                    side_effect=response_after_parallel_start(mcqs),
                )
                short_mock = patch(
                    "backend.ai.agents.short_qa_agent.nodes.generate.generate_response",
                    side_effect=response_after_parallel_start(short),
                )
                with patch.dict(os.environ, {"STUDY_PACK_PARALLEL_AGENTS": "true"}):
                    compiled_graph = build_supervisor_graph()
                with summary_mock as summary_generate, mcq_mock as mcq_generate, short_mock as short_generate, patch.object(
                    supervisor, "supervisor_graph", compiled_graph
                ):
                    pack, error, providers = coordinate_study_pack("Cell biology source material.", difficulty=difficulty)

                self.assertIsNone(error)
                StudyPack.model_validate(pack)
                self.assertEqual(len(pack["mcqs"]), 20)
                self.assertEqual(len(pack["short_questions"]), 5)
                self.assertEqual(set(providers.values()), {"TestProvider"})
                for generator in (summary_generate, mcq_generate, short_generate):
                    self.assertIn(f"Student difficulty level: {difficulty}", generator.call_args.args[0])

    def test_agent_failure_does_not_skip_other_parallel_agents(self):
        mcqs = {"mcqs": [
            {"question": f"Question {i}?", "options": {"A": "One", "B": "Two", "C": "Three", "D": "Four"},
             "answer": "A", "explanation": "Supported by the lecture."}
            for i in range(20)
        ]}
        short = {"short_questions": [{"question": f"Short {i}?", "answer": "Lecture-based answer."} for i in range(5)]}
        with patch.dict(os.environ, {"STUDY_PACK_PARALLEL_AGENTS": "true"}):
            compiled_graph = build_supervisor_graph()
        summary_mock = patch(
            "backend.ai.agents.summary_agent.nodes.generate.generate_response",
            return_value=(None, "mock provider failure", "Gemini"),
        )
        mcq_mock = patch(
            "backend.ai.agents.mcq_agent.nodes.generate.generate_response",
            return_value=(json.dumps(mcqs), None, "Groq"),
        )
        short_mock = patch(
            "backend.ai.agents.short_qa_agent.nodes.generate.generate_response",
            return_value=(json.dumps(short), None, "Mistral"),
        )
        with summary_mock, mcq_mock as generate_mcqs, short_mock as generate_short, patch.object(
            supervisor, "supervisor_graph", compiled_graph
        ):
            pack, error, _providers = coordinate_study_pack("Cell biology source material.")
        self.assertIsNone(pack)
        self.assertIn("mock provider failure", error)
        generate_mcqs.assert_called_once()
        generate_short.assert_called_once()

    def test_sequential_override_preserves_agent_order_and_output(self):
        summary = {"sections": [{"heading": "Cells", "overview": "Cell basics", "subheadings": []}],
                   "summary": ["Cells are basic units."], "glossary": [], "study_order": ["Cells"]}
        mcqs = {"mcqs": [
            {"question": f"Question {i}?", "options": {"A": "One", "B": "Two", "C": "Three", "D": "Four"},
             "answer": "A", "explanation": "Supported by the source."}
            for i in range(20)
        ]}
        short = {"short_questions": [{"question": f"Short {i}?", "answer": "Source-based answer."} for i in range(5)]}
        call_order = []

        def respond(name, payload):
            def call(*_args, **_kwargs):
                call_order.append(name)
                return json.dumps(payload), None, "TestProvider"
            return call

        with patch.dict(os.environ, {"STUDY_PACK_PARALLEL_AGENTS": "false"}):
            compiled_graph = build_supervisor_graph()
        with patch(
            "backend.ai.agents.summary_agent.nodes.generate.generate_response", side_effect=respond("summary", summary)
        ), patch(
            "backend.ai.agents.mcq_agent.nodes.generate.generate_response", side_effect=respond("mcq", mcqs)
        ), patch(
            "backend.ai.agents.short_qa_agent.nodes.generate.generate_response", side_effect=respond("short_qa", short)
        ), patch.object(supervisor, "supervisor_graph", compiled_graph):
            pack, error, _providers = coordinate_study_pack("Cell biology source material.")
        self.assertIsNone(error)
        self.assertEqual(call_order, ["summary", "mcq", "short_qa"])
        StudyPack.model_validate(pack)

    def test_partial_recovery_preserves_summary_and_retries_only_failed_mcq(self):
        summary = {
            "sections": [{"heading": "Cells", "overview": "Cell basics", "subheadings": []}],
            "summary": ["Cells are basic units."],
            "glossary": [{"term": "Cell", "definition": "Basic unit of life."}],
            "study_order": ["Cells"],
        }
        mcqs = {
            "mcqs": [
                {
                    "question": f"Question {i}?",
                    "options": {"A": "One", "B": "Two", "C": "Three", "D": "Four"},
                    "answer": "A",
                    "explanation": "Supported by the source.",
                }
                for i in range(20)
            ]
        }
        short = {
            "short_questions": [
                {"question": f"Short {i}?", "answer": "Source-based answer."}
                for i in range(5)
            ]
        }
        mcq_attempts = []

        def mcq_fn(*_args, **_kwargs):
            mcq_attempts.append(1)
            if len(mcq_attempts) == 1:
                return None, "rate limit on mcq", "Gemini"
            return json.dumps(mcqs), None, "Groq"

        with patch.dict(os.environ, {"STUDY_PACK_PARALLEL_AGENTS": "true"}):
            compiled_graph = build_supervisor_graph()
        with patch(
            "backend.ai.agents.summary_agent.nodes.generate.generate_response",
            return_value=(json.dumps(summary), None, "Gemini"),
        ) as sum_gen, patch(
            "backend.ai.agents.mcq_agent.nodes.generate.generate_response",
            side_effect=mcq_fn,
        ) as mcq_gen, patch(
            "backend.ai.agents.short_qa_agent.nodes.generate.generate_response",
            return_value=(json.dumps(short), None, "Gemini"),
        ) as short_gen, patch.object(supervisor, "supervisor_graph", compiled_graph):
            first_pack, first_err, _ = coordinate_study_pack("Recovery lecture material.", difficulty="Beginner")
            self.assertIsNone(first_pack)
            self.assertIn("rate limit on mcq", first_err)
            self.assertEqual(sum_gen.call_count, 1)
            self.assertEqual(short_gen.call_count, 1)
            self.assertEqual(mcq_gen.call_count, 1)

            # Retry same lecture/difficulty: summary & short_qa are preserved; only mcq runs
            second_pack, second_err, providers = coordinate_study_pack("Recovery lecture material.", difficulty="Beginner")
            self.assertIsNone(second_err)
            StudyPack.model_validate(second_pack)
            self.assertEqual(sum_gen.call_count, 1)
            self.assertEqual(short_gen.call_count, 1)
            self.assertEqual(mcq_gen.call_count, 2)
            self.assertEqual(providers["summary_agent"], "Gemini")
            self.assertEqual(providers["mcq_agent"], "Groq")

    def test_duplicate_concurrent_study_pack_jobs_are_deduplicated(self):
        summary = {"sections": [{"heading": "Cells", "overview": "Cell basics", "subheadings": []}],
                   "summary": ["Cells are basic units."], "glossary": [], "study_order": ["Cells"]}
        mcqs = {"mcqs": [
            {"question": f"Question {i}?", "options": {"A": "One", "B": "Two", "C": "Three", "D": "Four"},
             "answer": "A", "explanation": "Supported by the source."}
            for i in range(20)
        ]}
        short = {"short_questions": [{"question": f"Short {i}?", "answer": "Source-based answer."} for i in range(5)]}
        entered = threading.Event()
        release = threading.Event()

        def slow_summary(*_args, **_kwargs):
            entered.set()
            release.wait(timeout=2)
            return json.dumps(summary), None, "Gemini"

        with patch.dict(os.environ, {"STUDY_PACK_PARALLEL_AGENTS": "true"}):
            compiled_graph = build_supervisor_graph()
        with patch(
            "backend.ai.agents.summary_agent.nodes.generate.generate_response", side_effect=slow_summary
        ) as sum_gen, patch(
            "backend.ai.agents.mcq_agent.nodes.generate.generate_response", return_value=(json.dumps(mcqs), None, "Gemini")
        ), patch(
            "backend.ai.agents.short_qa_agent.nodes.generate.generate_response", return_value=(json.dumps(short), None, "Gemini")
        ), patch.object(supervisor, "supervisor_graph", compiled_graph):
            results = []
            t1 = threading.Thread(target=lambda: results.append(coordinate_study_pack("Duplicate job text.")))
            t1.start()
            self.assertTrue(entered.wait(timeout=2))
            t2 = threading.Thread(target=lambda: results.append(coordinate_study_pack("Duplicate job text.")))
            t2.start()
            release.set()
            t1.join(timeout=3)
            t2.join(timeout=3)

        self.assertEqual(len(results), 2)
        self.assertTrue(all(err is None and pack is not None for pack, err, _ in results))
        self.assertEqual(sum_gen.call_count, 1)


if __name__ == "__main__":
    unittest.main()
