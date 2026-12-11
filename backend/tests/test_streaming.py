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
        app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser("user-1")
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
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
        def fake_stream(_user, _question, **_kwargs):
            yield {"type": "sources", "sources": [{"source_id": "S1", "page_number": 2}]}
            yield {"type": "delta", "content": "Grounded answer."}
            yield {"type": "done"}

        with patch("backend.routes.rag.stream_answer_with_rag", side_effect=fake_stream):
            response = self.client.post(
                "/api/rag/ask",
                json={"question": "What is in my notes?", "stream": True},
            )

        self.assertEqual(response.status_code, 200)
        events = _events(response)
        self.assertEqual(events[0]["type"], "sources")
        self.assertEqual(events[1]["content"], "Grounded answer.")
        self.assertEqual(events[-1]["type"], "done")

    def test_study_pack_endpoint_streams_agent_text_and_final_result(self):
        study_pack = {
            "summary": ["A summary"],
            "sections": [],
            "mcqs": [],
            "short_questions": [],
            "glossary": [],
            "study_order": [],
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
