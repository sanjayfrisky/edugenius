"""Tests for privacy-safe timing and configurable provider fallback behavior."""

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.utils.performance import timed_stream
from modules.ai_generator.generator import (
    _PROVIDER_LOCKS,
    _ordered_providers,
    _retry_delay,
    generate_ai_response,
    generate_ai_response_stream,
    get_last_provider_metrics,
)


class PerformanceTests(unittest.TestCase):
    def test_stream_timing_records_first_token_and_completion(self):
        events = [
            {"type": "provider", "provider": "Groq"},
            {"type": "delta", "content": "answer"},
            {"type": "done"},
        ]
        with patch("backend.utils.performance.log_stage") as log:
            result = list(timed_stream(iter(events)))

        self.assertEqual(result, events)
        stages = [call.args[0] for call in log.call_args_list]
        self.assertEqual(stages, [
            "first_token_latency",
            "llm_generation",
            "total_response_generation",
        ])
        self.assertEqual(log.call_args_list[0].kwargs["provider"], "Groq")
        self.assertTrue(all(call.args[1] >= 0 for call in log.call_args_list))

    def test_closing_stream_closes_underlying_provider_iterator(self):
        class CloseAwareIterator:
            closed = False

            def __iter__(self):
                yield {"type": "delta", "content": "part"}
                yield {"type": "delta", "content": "more"}

            def close(self):
                self.closed = True

        provider_stream = CloseAwareIterator()
        response_stream = timed_stream(provider_stream)
        with patch("backend.utils.performance.log_stage"):
            next(response_stream)
            response_stream.close()
        self.assertTrue(provider_stream.closed)

    def test_middleware_returns_request_id_and_logs_total_duration(self):
        client = TestClient(app)
        with patch("backend.utils.performance.log_stage") as log:
            response = client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers.get("x-request-id"))
        request_log = next(
            call for call in log.call_args_list
            if call.args[0] == "total_api_request"
        )
        self.assertGreaterEqual(request_log.args[1], 0)

    def test_provider_order_can_prefer_groq_and_keep_fallbacks(self):
        order = _ordered_providers("Groq,Gemini")
        self.assertEqual([provider["name"] for provider in order], ["Groq", "Gemini", "OpenRouter"])

    def test_retry_delay_is_bounded_by_configuration(self):
        class RateLimited(Exception):
            status_code = 429

        error = RateLimited("try again in 45s")
        with patch.dict("os.environ", {"AI_MAX_RETRY_DELAY_SECONDS": "1.5"}):
            self.assertEqual(_retry_delay(error), 1.5)

    def test_provider_failure_uses_the_next_configured_provider(self):
        calls = []

        def fail(*_args):
            calls.append("Primary")
            raise RuntimeError("invalid request")

        def succeed(*_args):
            calls.append("Fallback")
            return "A concise answer."

        providers = (
            {"name": "Primary", "key_env": "PRIMARY_KEY", "model_env": "PRIMARY_MODEL", "default_model": "p1", "generate": fail, "stream": lambda *_a: iter(())},
            {"name": "Fallback", "key_env": "FALLBACK_KEY", "model_env": "FALLBACK_MODEL", "default_model": "f1", "generate": succeed, "stream": lambda *_a: iter(())},
        )
        with patch("modules.ai_generator.generator._PROVIDERS", providers), patch.dict(
            "os.environ",
            {"PRIMARY_KEY": "test", "FALLBACK_KEY": "test", "AI_PROVIDER_ORDER": "Primary,Fallback"},
        ):
            answer, error, provider = generate_ai_response("question")

        self.assertEqual((answer, error, provider), ("A concise answer.", None, "Fallback"))
        self.assertEqual(calls, ["Primary", "Fallback"])

    def test_provider_locks_allow_three_concurrent_calls(self):
        import threading
        from modules.ai_generator import generator as ai_generator

        barrier = threading.Barrier(3)

        def concurrent_generate(*_args):
            barrier.wait(timeout=2)
            return "ok"

        providers = (
            {
                "name": "Gemini",
                "key_env": "GEMINI_API_KEY",
                "model_env": "GEMINI_MODEL",
                "default_model": "g1",
                "generate": concurrent_generate,
                "stream": lambda *_a: iter(()),
            },
        )
        results = []
        with patch("modules.ai_generator.generator._PROVIDERS", providers), patch.dict(
            "os.environ",
            {
                "GEMINI_API_KEY": "test",
                "AI_PROVIDER_ORDER": "Gemini",
                "AI_PROVIDER_MAX_CONCURRENCY": "3",
            },
        ):
            custom_locks = {
                "Gemini": threading.BoundedSemaphore(ai_generator._provider_concurrency_limit("Gemini"))
            }
            with patch.dict(ai_generator._PROVIDER_LOCKS, custom_locks):
                threads = [
                    threading.Thread(target=lambda: results.append(generate_ai_response("q")))
                    for _ in range(3)
                ]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(timeout=3)

        self.assertEqual(len(results), 3)
        self.assertTrue(all(err is None for _ans, err, _prov in results))
        self.assertIn("Gemini", _PROVIDER_LOCKS)

    def test_provider_attempt_logs_queue_wait_fallback_and_token_metrics(self):
        from modules.ai_generator import generator as ai_generator

        def fail(*_args):
            raise RuntimeError("primary failed")

        def succeed(*_args):
            ai_generator._PROVIDER_USAGE.last = {"input_tokens": 120, "output_tokens": 45}
            return "Generated response."

        providers = (
            {
                "name": "Primary",
                "key_env": "PRIMARY_KEY",
                "model_env": "PRIMARY_MODEL",
                "default_model": "p1",
                "generate": fail,
                "stream": lambda *_a: iter(()),
            },
            {
                "name": "Fallback",
                "key_env": "FALLBACK_KEY",
                "model_env": "FALLBACK_MODEL",
                "default_model": "f1",
                "generate": succeed,
                "stream": lambda *_a: iter(()),
            },
        )
        with patch("modules.ai_generator.generator._PROVIDERS", providers), patch(
            "modules.ai_generator.generator.log_stage"
        ) as mock_log_stage, patch.dict(
            "os.environ",
            {"PRIMARY_KEY": "test", "FALLBACK_KEY": "test", "AI_PROVIDER_ORDER": "Primary,Fallback"},
        ):
            answer, error, provider = generate_ai_response("question", agent_name="summary")
            metrics = get_last_provider_metrics()

        self.assertEqual((answer, error, provider), ("Generated response.", None, "Fallback"))
        self.assertEqual(metrics["input_tokens"], 120)
        self.assertEqual(metrics["output_tokens"], 45)
        self.assertEqual(metrics["fallback_count"], 1)
        self.assertGreaterEqual(metrics["queue_wait_ms"], 0.0)
        self.assertGreaterEqual(metrics["fallback_duration_ms"], 0.0)

        success_call = next(
            call for call in mock_log_stage.call_args_list
            if call.args[0] == "provider_attempt" and call.kwargs.get("success") is True
        )
        self.assertEqual(success_call.kwargs["input_tokens"], 120)
        self.assertEqual(success_call.kwargs["output_tokens"], 45)
        self.assertEqual(success_call.kwargs["fallback_count"], 1)
        self.assertIsNotNone(success_call.kwargs["queue_wait_ms"])


if __name__ == "__main__":
    unittest.main()
