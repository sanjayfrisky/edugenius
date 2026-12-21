"""Unit tests for privacy-safe trace cleaning and LangSmith tracing helpers."""

from __future__ import annotations

from dataclasses import dataclass
import os
import unittest
from unittest.mock import patch

from backend.core import tracing


@dataclass
class _FakeUser:
    id: str
    email: str
    access_token: str


class TestTracing(unittest.TestCase):
    def test_clean_trace_text_redacts_secrets_and_pii(self) -> None:
        raw = (
            "Authorization: Bearer abcdef1234567890\n"
            "token=my-secret-value\n"
            "jwt=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3OCJ9.signature12345\n"
            "key=AIzaSyDummyKeyValue123456789012345\n"
            "student=alice.student@university.edu"
        )
        cleaned = tracing.clean_trace_text(raw)

        self.assertNotIn("abcdef1234567890", cleaned)
        self.assertNotIn("my-secret-value", cleaned)
        self.assertNotIn("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9", cleaned)
        self.assertNotIn("AIzaSyDummyKeyValue123456789012345", cleaned)
        self.assertNotIn("alice.student@university.edu", cleaned)
        self.assertIn("Bearer [REDACTED]", cleaned)
        self.assertIn("[REDACTED_JWT]", cleaned)
        self.assertIn("[REDACTED_KEY]", cleaned)
        self.assertIn("[REDACTED_EMAIL]", cleaned)

    def test_clean_trace_text_truncates_and_validates_max_chars(self) -> None:
        self.assertEqual(tracing.clean_trace_text(None), "")
        self.assertEqual(tracing.clean_trace_text("   "), "")

        result = tracing.clean_trace_text("a" * 30, max_chars=10)
        self.assertEqual(result, "aaaaaaaaaa...[truncated 20 chars]")

        with self.assertRaises(ValueError):
            tracing.clean_trace_text("hello", max_chars=0)

    def test_clean_trace_payload_sanitizes_nested_structures(self) -> None:
        user = _FakeUser(id="user-123", email="bob@example.com", access_token="secret-jwt")
        payload = {
            "api_key": "super-secret",
            "nested": {"authorization": "Bearer xyz", "question": "What is mitosis?"},
            "user": user,
            "stream_callback": lambda event: event,
            "items": ["first", "bob@example.com"],
        }

        cleaned = tracing.clean_trace_payload(payload)
        self.assertEqual(cleaned["api_key"], "[REDACTED]")
        self.assertEqual(cleaned["nested"]["authorization"], "[REDACTED]")
        self.assertEqual(cleaned["nested"]["question"], "What is mitosis?")
        self.assertEqual(cleaned["user"], {"authenticated": True})
        self.assertEqual(cleaned["stream_callback"], "<callback>")
        self.assertEqual(cleaned["items"], ["first", "[REDACTED_EMAIL]"])

    def test_is_tracing_enabled_checks_flag_and_api_key(self) -> None:
        with patch.dict(
            os.environ,
            {"LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": "lsv2_test_key_1234567890"},
            clear=False,
        ):
            self.assertTrue(tracing.is_tracing_enabled())

        with patch.dict(
            os.environ,
            {"LANGSMITH_TRACING": "false", "LANGCHAIN_TRACING_V2": "false"},
            clear=False,
        ):
            self.assertFalse(tracing.is_tracing_enabled())

        env_no_key = {k: v for k, v in os.environ.items() if k not in {"LANGSMITH_API_KEY", "LANGCHAIN_API_KEY"}}
        env_no_key["LANGSMITH_TRACING"] = "true"
        with patch.dict(os.environ, env_no_key, clear=True):
            self.assertFalse(tracing.is_tracing_enabled())

    def test_trace_operation_records_outputs_and_errors(self) -> None:
        recorded: list[dict] = []

        class _FakeRun:
            def end(self, **kwargs):
                recorded.append({"ended": kwargs})

        class _FakeTraceCM:
            def __init__(self, **kwargs):
                recorded.append({"started": kwargs})
                self.run = _FakeRun()

            def __enter__(self):
                return self.run

            def __exit__(self, exc_type, exc, tb):
                return False

        with patch.dict(
            os.environ,
            {
                "LANGSMITH_TRACING": "true",
                "LANGSMITH_API_KEY": "lsv2_test_key_1234567890",
                "LANGSMITH_PROJECT": "edugenius-test",
            },
            clear=False,
        ), patch.object(tracing, "_langsmith_trace", lambda **kw: _FakeTraceCM(**kw)):
            with tracing.trace_operation(
                "test_op",
                run_type="chain",
                inputs={"question": "Explain DNA", "token": "secret"},
            ) as span:
                span.set_outputs({"answer_chars": 42})

            self.assertEqual(recorded[0]["started"]["name"], "test_op")
            self.assertEqual(recorded[0]["started"]["project_name"], "edugenius-test")
            self.assertEqual(recorded[0]["started"]["inputs"]["token"], "[REDACTED]")
            self.assertEqual(recorded[1]["ended"]["outputs"]["answer_chars"], 42)
            self.assertIn("duration_ms", recorded[1]["ended"]["outputs"])

            recorded.clear()
            with self.assertRaisesRegex(RuntimeError, "boom"):
                with tracing.trace_operation("failing_op"):
                    raise RuntimeError("boom token=secret-abc")

            self.assertNotIn("secret-abc", recorded[1]["ended"]["error"])
            self.assertIn("RuntimeError", recorded[1]["ended"]["error"])

    def test_trace_operation_falls_back_safely_on_sdk_failure(self) -> None:
        def _broken_trace(**_kwargs):
            raise ConnectionError("LangSmith unreachable")

        with patch.dict(
            os.environ,
            {"LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": "lsv2_test_key_1234567890"},
            clear=False,
        ), patch.object(tracing, "_langsmith_trace", _broken_trace):
            with tracing.trace_operation("resilient_op") as span:
                span.set_outputs({"ok": True})
                value = 123

            self.assertEqual(value, 123)

    def test_traced_decorator_redacts_sensitive_kwargs(self) -> None:
        captured_inputs: list[dict] = []

        class _FakeCM:
            def __init__(self, **kwargs):
                captured_inputs.append(kwargs.get("inputs", {}))

            def __enter__(self):
                return None

            def __exit__(self, exc_type, exc, tb):
                return False

        with patch.dict(
            os.environ,
            {"LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": "lsv2_test_key_1234567890"},
            clear=False,
        ), patch.object(tracing, "_langsmith_trace", lambda **kw: _FakeCM(**kw)):
            @tracing.traced("sample_fn")
            def sample_fn(*, lecture_text: str, difficulty: str) -> str:
                return f"{difficulty}:{len(lecture_text)}"

            self.assertEqual(sample_fn(lecture_text="private pdf", difficulty="Beginner"), "Beginner:11")
            self.assertEqual(captured_inputs[0]["lecture_text"], "[REDACTED_ARG]")
            self.assertEqual(captured_inputs[0]["difficulty"], "Beginner")


if __name__ == "__main__":
    unittest.main()
