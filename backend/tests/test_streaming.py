"""Mocked end-to-end checks for the existing streaming API workflows."""

import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.core.security import AuthenticatedUser, get_current_user
from backend.main import app


def _events(response):
    events = []
    for line in response.iter_lines():
        if line and line.startswith("data:"):
            events.append(json.loads(line.removeprefix("data:").strip()))
    return events


class StreamingWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser("user-1", access_token="verified-test-token")
        cls.client = TestClient(app)
        cls.rate_limit_patches = [
            patch("backend.routes.rag.enforce_user_rate_limit"),
            patch("backend.routes.study_pack.enforce_user_rate_limit"),
        ]
        for rate_patch in cls.rate_limit_patches:
            rate_patch.start()

    @classmethod
    def tearDownClass(cls):
        for rate_patch in cls.rate_limit_patches:
            rate_patch.stop()
        app.dependency_overrides.pop(get_current_user, None)

    def test_chat_endpoint_streams_deltas_and_completes(self):
        def fake_stream(_prompt, max_tokens):
            self.assertEqual(max_tokens, 1500)
            yield {"type": "provider", "provider": "TestProvider"}
            yield {"type": "delta", "content": "Hello "}
            yield {"type": "delta", "content": "world."}
            yield {"type": "done"}

        with patch("backend.routes.chat.stream_response", side_effect=fake_stream):
            response = self.client.post(
                "/api/chat",
                json={"question": "Explain streaming", "stream": True},
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/event-stream", response.headers["content-type"])
        events = _events(response)
        self.assertEqual([event["content"] for event in events if event["type"] == "delta"], ["Hello ", "world."])
        self.assertEqual(events[-1]["type"], "done")

    def test_rag_endpoint_streams_sources_and_answer(self):
        expected_stages = [
            "query_embedding", "vector_retrieval", "context_preparation",
            "generation_start", "generation_streaming", "completed",
        ]

        def fake_stream(_user, _question, *, stage_callback, **_kwargs):
            for stage in expected_stages:
                stage_callback(stage)
            yield {"type": "sources", "sources": [{"source_id": "S1", "page_number": 2}]}
            yield {"type": "delta", "content": "Grounded answer."}
            yield {"type": "done"}

        with self.assertLogs("edugenius.rag", level="INFO") as captured:
            with patch("backend.routes.rag.stream_answer_with_rag", side_effect=fake_stream):
                response = self.client.post(
                    "/api/rag/ask",
                    json={"question": "What is in my notes?", "stream": True},
                )

        self.assertEqual(response.status_code, 200)
        request_id = response.headers.get("x-request-id")
        self.assertTrue(request_id)
        events = _events(response)
        self.assertEqual(events[0]["type"], "sources")
        self.assertEqual(events[1]["content"], "Grounded answer.")
        self.assertEqual(events[-1]["type"], "done")
        log_text = "\n".join(captured.output)
        self.assertIn(f"request_id={request_id} stage=request_received", log_text)
        for stage in expected_stages:
            self.assertIn(f"request_id={request_id} stage={stage}", log_text)

    def test_rag_stream_failure_logs_stage_and_safe_exception_metadata(self):
        stages = (
            "query_embedding", "vector_retrieval", "context_preparation",
            "generation_start", "generation_streaming",
        )
        for failure_stage in stages:
            with self.subTest(stage=failure_stage):
                def fail_at_stage(_user, _question, *, stage_callback, **_kwargs):
                    stage_callback(failure_stage)
                    raise RuntimeError("private prompt and secret token")
                    yield  # Keep this a generator, matching the real stream.

                with self.assertLogs("edugenius.rag", level="ERROR") as captured:
                    with patch("backend.routes.rag.stream_answer_with_rag", side_effect=fail_at_stage):
                        response = self.client.post(
                            "/api/rag/ask",
                            json={"question": "What is in my notes?", "stream": True},
                        )

                events = _events(response)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(events[-1]["type"], "error")
                self.assertEqual(
                    events[-1]["error"], "The RAG response stream was interrupted."
                )
                log_text = "\n".join(captured.output)
                self.assertIn(f"stage={failure_stage}", log_text)
                self.assertIn("exception_type=RuntimeError", log_text)
                self.assertIn("error_category=", log_text)
                self.assertNotIn("private prompt", log_text)
                self.assertNotIn("secret token", log_text)

    def test_rag_provider_error_event_is_logged_without_changing_sse_payload(self):
        def fail_stream(_user, _question, *, stage_callback, **_kwargs):
            stage_callback("generation_streaming")
            yield {"type": "error", "error": "The response stream was interrupted."}

        with self.assertLogs("edugenius.rag", level="WARNING") as captured:
            with patch("backend.routes.rag.stream_answer_with_rag", side_effect=fail_stream):
                response = self.client.post(
                    "/api/rag/ask",
                    json={"question": "What is in my notes?", "stream": True},
                )

        self.assertEqual(_events(response)[0]["error"], "The response stream was interrupted.")
        self.assertIn("stage=generation_streaming", captured.output[-1])
        self.assertIn("error_category=provider_stream_error", captured.output[-1])

    def test_study_pack_endpoint_streams_agent_text_and_final_result(self):
        study_pack = {
            "summary": ["A summary"],
            "sections": [],
            "mcqs": [
                {"question": f"Question {index}?", "options": {"A": "One", "B": "Two", "C": "Three", "D": "Four"},
                 "answer": "A", "explanation": "The lecture supports this answer."}
                for index in range(20)
            ],
            "short_questions": [
                {"question": f"Short question {index}?", "answer": "A lecture-based model answer."}
                for index in range(5)
            ],
            "glossary": [],
            "study_order": ["Core topic"],
        }

        def fake_coordinate(_lecture, _difficulty, stream_callback=None):
            stream_callback({"type": "agent_start", "agent": "Summary notes"})
            stream_callback({"type": "delta", "agent": "Summary notes", "content": "{\"summary\":"})
            return study_pack, None, {"summary": "TestProvider"}

        with patch("backend.routes.study_pack.coordinate_study_pack", side_effect=fake_coordinate):
            response = self.client.post(
                "/api/generate-study-pack",
                json={"lecture_text": "Test lecture", "stream": True},
            )

        self.assertEqual(response.status_code, 200)
        events = _events(response)
        self.assertEqual(events[0]["type"], "agent_start")
        self.assertEqual(events[1]["content"], "{\"summary\":")
        self.assertEqual(events[2]["type"], "final")
        self.assertEqual(events[2]["response"]["study_pack"]["summary"], ["A summary"])
        self.assertEqual(events[-1]["type"], "done")

    def test_existing_chat_json_response_remains_available(self):
        with patch(
            "backend.routes.chat.generate_response",
            return_value=("A regular answer.", None, "TestProvider"),
        ):
            response = self.client.post("/api/chat", json={"question": "Explain this"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer"], "A regular answer.")


if __name__ == "__main__":
    unittest.main()
