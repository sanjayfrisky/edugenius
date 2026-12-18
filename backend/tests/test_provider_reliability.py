"""Mocked tests for provider classification, retries, fallback and concurrency."""

import asyncio
import sys
import threading
import time
import types
import unittest
from unittest.mock import patch

from modules import ai_generator as ai
from starlette.concurrency import run_in_threadpool


class ProviderReliabilityTests(unittest.TestCase):
    def setUp(self):
        with ai._CIRCUIT_LOCK:
            ai._CIRCUITS.clear()
            ai._PROVIDER_AVAILABILITY.clear()
            ai._PROVIDER_LATENCIES.clear()
        ai.clear_provider_metrics()

    @staticmethod
    def provider(name, fn):
        return {"name": name, "key_env": f"{name}_KEY", "model_env": f"{name}_MODEL",
                "default_model": "test-model", "generate": fn, "stream": lambda *_: iter(())}

    def run_with(self, providers, env=None, prompt="x", max_tokens=2000):
        values = {f"{p['name']}_KEY": "mock-key" for p in providers}
        values.update(env or {})
        values["AI_PROVIDER_ORDER"] = ",".join(p["name"] for p in providers)
        with patch.object(ai, "_PROVIDERS", tuple(providers)), patch.dict("os.environ", values, clear=False):
            return ai.generate_ai_response(prompt, max_tokens=max_tokens)

    def test_success_and_fallback_after_gemini_timeout(self):
        gemini = self.provider("Gemini", lambda *_: (_ for _ in ()).throw(TimeoutError("deadline")))
        groq = self.provider("Groq", lambda *_: "answer")
        with patch.object(ai.time, "sleep"):
            result = self.run_with([gemini, groq])
        self.assertEqual(result, ("answer", None, "Groq"))

    def test_gemini_and_groq_success_responses(self):
        for name in ("Gemini", "Groq"):
            result = self.run_with([self.provider(name, lambda *_: "mocked answer")])
            self.assertEqual(result, ("mocked answer", None, name))

    def test_429_falls_back_without_retrying_primary(self):
        calls = []
        def limited(*_):
            calls.append("limited")
            error = RuntimeError("rate limit")
            error.status_code = 429
            raise error
        result = self.run_with([self.provider("Groq", limited), self.provider("Gemini", lambda *_: "ok")])
        self.assertEqual(result[0], "ok")
        self.assertEqual(calls, ["limited"])

    def test_groq_429_with_retry_after_uses_advertised_cooldown(self):
        error = RuntimeError("rate limit")
        error.status_code = 429
        error.response = type("Response", (), {"headers": {"Retry-After": "1.2s"}})()
        with patch.object(ai.time, "monotonic", return_value=100.0):
            ai._record_provider_result("Groq", False, "rate_limit", error)
        self.assertEqual(ai._CIRCUITS["Groq"][1], 101.2)
        with patch.object(ai.time, "monotonic", return_value=101.0):
            self.assertFalse(ai._circuit_available("Groq"))
        with patch.object(ai.time, "monotonic", return_value=101.21):
            self.assertTrue(ai._circuit_available("Groq"))

    def test_groq_429_without_reset_uses_cooldown_and_skips_next_call(self):
        calls = []
        def limited(*_):
            calls.append(1)
            error = RuntimeError("rate limit exceeded")
            error.status_code = 429
            raise error
        groq = self.provider("Groq", limited)
        with patch.dict("os.environ", {"AI_RATE_LIMIT_COOLDOWN_SECONDS": "30"}):
            self.run_with([groq])
            cooldown_until = ai._CIRCUITS["Groq"][1]
            self.run_with([groq])
        self.assertEqual(len(calls), 1)
        self.assertGreater(cooldown_until, time.monotonic())

    def test_gemini_daily_quota_is_quarantined_and_falls_back_without_retry(self):
        gemini_calls = []
        def daily_quota(*_):
            gemini_calls.append(1)
            error = RuntimeError("RESOURCE_EXHAUSTED: daily request quota exhausted for free tier")
            error.status_code = 429
            raise error

        providers = [self.provider("Gemini", daily_quota), self.provider("Groq", lambda *_: "fallback")]
        with patch.dict("os.environ", {"AI_DAILY_QUOTA_COOLDOWN_SECONDS": "7200"}):
            answer, error, provider = self.run_with(providers)
            state = ai.get_provider_availability()["Gemini"]
            self.assertEqual(self.run_with(providers)[2], "Groq")

        self.assertEqual((answer, error, provider), ("fallback", None, "Groq"))
        self.assertEqual(len(gemini_calls), 1)
        self.assertEqual(state["status"], "unavailable")
        self.assertEqual(state["reason"], "daily_quota_exhausted")
        self.assertTrue(state["reset_at"])
        self.assertTrue(state["reset_estimated"])

    def test_daily_quota_uses_advertised_reset_time(self):
        error = RuntimeError("RESOURCE_EXHAUSTED requests per day")
        error.status_code = 429
        error.response = type("Response", (), {"headers": {"Retry-After": "3600"}})()
        self.assertEqual(ai._error_category(error), "daily_quota")
        self.assertEqual(ai._daily_quota_cooldown_seconds(error), 3600)

    def test_groq_tpm_limit_respects_token_reset_and_falls_back(self):
        groq_calls = []
        def tpm_limited(*_):
            groq_calls.append(1)
            error = RuntimeError("TPM limit reached: tokens per minute exhausted")
            error.status_code = 429
            error.response = type("Response", (), {"headers": {"x-ratelimit-reset-tokens": "9s"}})()
            raise error

        providers = [self.provider("Groq", tpm_limited), self.provider("Mistral", lambda *_: "fallback")]
        answer, error, provider = self.run_with(providers)
        self.assertEqual((answer, error, provider), ("fallback", None, "Mistral"))
        self.assertEqual(groq_calls, [1])
        state = ai.get_provider_availability()["Groq"]
        self.assertEqual(state["reason"], "rate_limit_exhausted")
        self.assertFalse(state["reset_estimated"])

    def test_oversized_groq_prompt_is_rejected_before_provider_call(self):
        calls = []
        groq = self.provider("Groq", lambda *_: calls.append(1) or "should not run")
        result = self.run_with(
            [groq], {"GROQ_TPM_BUDGET": "512"}, prompt="z" * 3000, max_tokens=300
        )
        self.assertIsNone(result[0])
        self.assertIn("prompt_too_large", result[1])
        self.assertEqual(calls, [])
        self.assertTrue(ai._circuit_available("Groq"))

    def test_truncated_finish_reason_is_classified_for_fallback(self):
        truncated = self.provider(
            "Gemini",
            lambda *_: (_ for _ in ()).throw(ai.ProviderOutputTruncatedError("MAX_TOKENS")),
        )
        result = self.run_with([truncated, self.provider("Groq", lambda *_: "complete")])
        self.assertEqual(result, ("complete", None, "Groq"))

    def test_missing_mistral_integration_is_quarantined_and_falls_back(self):
        mistral_calls = []
        def missing_dependency(*_):
            mistral_calls.append(1)
            raise ModuleNotFoundError("No module named 'langchain_mistralai'")

        providers = [self.provider("Mistral", missing_dependency), self.provider("Groq", lambda *_: "ok")]
        result = self.run_with(providers)
        self.assertEqual(result, ("ok", None, "Groq"))
        self.assertEqual(mistral_calls, [1])
        self.assertFalse(ai._circuit_available("Mistral"))
        self.assertEqual(ai.get_provider_availability()["Mistral"]["reason"], "dependency_missing")

    def test_billing_and_auth_errors_are_not_retried(self):
        for status, category in ((402, "billing"), (401, "authentication")):
            with ai._CIRCUIT_LOCK:
                ai._CIRCUITS.clear()
                ai._PROVIDER_AVAILABILITY.clear()
            error = RuntimeError("provider rejected")
            error.status_code = status
            calls = []
            provider = self.provider("Mistral", lambda *_: (calls.append(1), (_ for _ in ()).throw(error))[1])
            result = self.run_with([provider], {"AI_PROVIDER_MAX_ATTEMPTS": "3"})
            self.assertIsNone(result[0])
            self.assertIn(category, result[1])
            self.assertEqual(len(calls), 1)

    def test_mistral_402_is_permanently_quarantined_until_revalidated(self):
        error = RuntimeError("billing_no_api_budget_configured Code 2314")
        error.status_code = 402
        calls = []
        mistral = self.provider("Mistral", lambda *_: (calls.append(1), (_ for _ in ()).throw(error))[1])
        groq = self.provider("Groq", lambda *_: "fallback")
        self.assertEqual(self.run_with([mistral, groq])[2], "Groq")
        self.assertEqual(len(calls), 1)
        state = ai.get_provider_availability()["Mistral"]
        self.assertEqual(state["reason"], "billing_configuration_required")
        self.assertTrue(state["requires_revalidation"])
        self.assertIn("billing is not configured", state["user_message"])
        self.assertFalse(ai._circuit_available("Mistral"))
        with self.assertRaises(ValueError):
            ai.revalidate_provider("Mistral", verification_succeeded=False)
        ai.revalidate_provider("Mistral", verification_succeeded=True)
        self.assertTrue(ai._circuit_available("Mistral"))

    def test_gemini_504_has_at_most_one_retry_then_falls_back(self):
        calls = []
        def deadline(*_):
            calls.append(1)
            error = RuntimeError("504 DEADLINE_EXCEEDED")
            error.status_code = 504
            raise error
        providers = [self.provider("Gemini", deadline), self.provider("Groq", lambda *_: "fallback")]
        with patch.object(ai.time, "sleep"):
            result = self.run_with(providers, {"AI_PROVIDER_MAX_ATTEMPTS": "3"})
        self.assertEqual(result, ("fallback", None, "Groq"))
        self.assertEqual(len(calls), 2)

    def test_fixed_provider_priority_is_never_reordered_by_latency(self):
        with ai._CIRCUIT_LOCK:
            ai._PROVIDER_LATENCIES.update({"Gemini": 100, "Groq": 50, "OpenRouter": 10})
        ordered = ai._ordered_providers("Gemini,Groq,OpenRouter")
        self.assertEqual([item["name"] for item in ordered], ["Gemini", "Groq", "OpenRouter"])
        default_order = ai._ordered_providers()
        self.assertEqual([item["name"] for item in default_order], ["Gemini", "Groq", "OpenRouter"])

    def test_two_failures_and_all_unavailable_are_reported(self):
        def fail(*_):
            raise RuntimeError("bad request")
        result = self.run_with([self.provider("Gemini", fail), self.provider("Groq", fail)])
        self.assertIsNone(result[0])
        self.assertIn("Gemini", result[1])
        self.assertIn("Groq", result[1])
        with patch.object(ai, "_PROVIDERS", (self.provider("Mistral", fail),)), patch.dict("os.environ", {}, clear=True):
            self.assertIn("No AI provider", ai.generate_ai_response("x")[1])

    def test_all_configured_providers_unavailable(self):
        def unavailable(*_):
            error = RuntimeError("service unavailable")
            error.status_code = 503
            raise error
        providers = [self.provider(name, unavailable) for name in ("Gemini", "Groq", "Mistral")]
        with patch.object(ai.time, "sleep"):
            answer, error, provider = self.run_with(providers)
        self.assertIsNone(answer)
        self.assertIsNone(provider)
        self.assertIn("Gemini", error)
        self.assertIn("Groq", error)
        self.assertIn("Mistral", error)

    def test_transient_retry_is_bounded(self):
        error = TimeoutError("deadline exceeded")
        calls = []
        def fail(*_):
            calls.append(1)
            raise error
        with patch.object(ai.time, "sleep"):
            self.run_with([self.provider("Gemini", fail)], {"AI_PROVIDER_MAX_ATTEMPTS": "9"})
        self.assertEqual(len(calls), 2)

    def test_provider_semaphore_bounds_parallel_requests(self):
        active = 0
        peak = 0
        lock = threading.Lock()
        def slow(*_):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.03)
            with lock:
                active -= 1
            return "ok"
        provider = self.provider("Gemini", slow)
        with patch.object(ai, "_PROVIDERS", (provider,)), patch.dict(
            "os.environ", {"Gemini_KEY": "mock-key", "AI_PROVIDER_ORDER": "Gemini"}
        ):
            threads = [threading.Thread(target=ai.generate_ai_response, args=("x",)) for _ in range(6)]
            for thread in threads: thread.start()
            for thread in threads: thread.join()
        self.assertLessEqual(peak, 2)

    def test_concurrent_fallback_requests_obey_groq_limit(self):
        active = 0
        peak = 0
        lock = threading.Lock()
        def primary_fails(*_):
            raise ValueError("invalid request")
        def fallback_succeeds(*_):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.02)
            with lock:
                active -= 1
            return "ok"
        providers = (self.provider("Gemini", primary_fails), self.provider("Groq", fallback_succeeds))
        env = {"Gemini_KEY": "mock", "Groq_KEY": "mock", "AI_PROVIDER_ORDER": "Gemini,Groq"}
        with patch.object(ai, "_PROVIDERS", providers), patch.dict("os.environ", env):
            threads = [threading.Thread(target=ai.generate_ai_response, args=("x",)) for _ in range(6)]
            for thread in threads: thread.start()
            for thread in threads: thread.join()
        self.assertEqual(peak, 1)

    def test_blocking_timeout_does_not_block_async_event_loop(self):
        entered = threading.Event()
        release = threading.Event()
        def times_out(*_):
            entered.set()
            release.wait(timeout=2)
            raise TimeoutError("mock timeout")
        providers = (self.provider("Gemini", times_out), self.provider("Groq", lambda *_: "fallback"))
        env = {"Gemini_KEY": "mock", "Groq_KEY": "mock", "AI_PROVIDER_ORDER": "Gemini,Groq"}

        async def exercise_fastapi_sync_dispatch():
            with patch.object(ai, "_PROVIDERS", providers), patch.dict("os.environ", env):
                request = asyncio.create_task(run_in_threadpool(ai.generate_ai_response, "x"))
                for _ in range(100):
                    if entered.is_set():
                        break
                    await asyncio.sleep(0.001)
                self.assertTrue(entered.is_set())
                await asyncio.wait_for(asyncio.sleep(0.01), timeout=0.1)
                release.set()
                self.assertEqual((await request)[0], "fallback")

        asyncio.run(exercise_fastapi_sync_dispatch())

    def test_provider_client_is_reused_and_closed(self):
        created = []
        class FakeGroq:
            def __init__(self, **_kwargs):
                self.closed = False
                created.append(self)
            def close(self):
                self.closed = True
        groq_module = types.ModuleType("groq")
        groq_module.Groq = FakeGroq
        ai._groq_client.cache_clear()
        with patch.dict(sys.modules, {"groq": groq_module}):
            first = ai._groq_client("mock-key")
            second = ai._groq_client("mock-key")
            self.assertIs(first, second)
            self.assertEqual(len(created), 1)
            ai.close_provider_clients()
        self.assertTrue(first.closed)

    def test_provider_usage_capture_keeps_only_token_counts(self):
        usage = types.SimpleNamespace(prompt_tokens=41, completion_tokens=17)
        response = types.SimpleNamespace(usage=usage)
        ai._PROVIDER_USAGE.last = {}
        ai._capture_provider_usage(response)
        self.assertEqual(ai._PROVIDER_USAGE.last, {"input_tokens": 41, "output_tokens": 17})

    def test_gemini_candidate_finish_reason_detects_truncation(self):
        candidate = types.SimpleNamespace(finish_reason="MAX_TOKENS")
        response = types.SimpleNamespace(candidates=[candidate])
        self.assertTrue(ai._is_truncated_finish_reason(ai._response_finish_reason(response)))

    def test_error_categories_and_reset_hint(self):
        error = RuntimeError("quota")
        error.status_code = 402
        self.assertEqual(ai._error_category(error), "billing")
        error.status_code = 429
        error.response = type("Response", (), {"headers": {"retry-after": "8"}})()
        with patch.dict("os.environ", {"AI_MAX_RETRY_DELAY_SECONDS": "1"}):
            self.assertEqual(ai._retry_delay(error), 1)

    def test_groq_output_is_capped_by_estimated_prompt_tpm(self):
        received = []
        groq = self.provider("Groq", lambda _prompt, tokens, *_: received.append(tokens) or "ok")
        result = self.run_with([groq], {"GROQ_TPM_BUDGET": "8000"},
                               prompt="x" * (4737 * 4), max_tokens=4117)
        self.assertEqual(result[0], "ok")
        self.assertEqual(received, [1684])

    def test_groq_adapter_uses_completion_limit_and_detects_truncation(self):
        received = {}
        class Completions:
            def create(self, **kwargs):
                received.update(kwargs)
                choice = types.SimpleNamespace(
                    finish_reason="length",
                    message=types.SimpleNamespace(content='{"partial":'),
                )
                return types.SimpleNamespace(choices=[choice], usage=None)
        client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=Completions()))
        with patch.object(ai, "_groq_client", return_value=client):
            with self.assertRaises(ai.ProviderOutputTruncatedError):
                ai._generate_with_groq("prompt", 1234, "mock-key", "mock-model")
        self.assertEqual(received["max_completion_tokens"], 1234)
        self.assertNotIn("max_tokens", received)

    def test_groq_adapter_falls_back_to_legacy_token_keyword_only_when_needed(self):
        received = []
        class Completions:
            def create(self, **kwargs):
                received.append(kwargs.copy())
                if "max_completion_tokens" in kwargs:
                    raise TypeError("unexpected keyword argument 'max_completion_tokens'")
                choice = types.SimpleNamespace(
                    finish_reason="stop",
                    message=types.SimpleNamespace(content="complete"),
                )
                return types.SimpleNamespace(choices=[choice], usage=None)
        client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=Completions()))
        with patch.object(ai, "_groq_client", return_value=client):
            result = ai._generate_with_groq("prompt", 321, "mock-key", "mock-model")
        self.assertEqual(result, "complete")
        self.assertEqual(received[1]["max_tokens"], 321)

    def test_default_provider_priority_is_gemini_groq_openrouter_with_nemotron_model(self):
        order = ai._ordered_providers()
        self.assertEqual([p["name"] for p in order], ["Gemini", "Groq", "OpenRouter"])
        self.assertEqual(order[2]["default_model"], "nvidia/nemotron-3-super-120b-a12b:free")

    def test_gemini_succeeds_without_fallback(self):
        groq_calls = []
        openrouter_calls = []
        providers = [
            self.provider("Gemini", lambda *_: "gemini ok"),
            self.provider("Groq", lambda *_: groq_calls.append(1) or "groq"),
            self.provider("OpenRouter", lambda *_: openrouter_calls.append(1) or "or"),
        ]
        result = self.run_with(providers)
        self.assertEqual(result, ("gemini ok", None, "Gemini"))
        self.assertEqual(groq_calls, [])
        self.assertEqual(openrouter_calls, [])

    def test_gemini_daily_quota_falls_back_to_groq_and_recovers_after_reset(self):
        gemini_calls = []
        def gemini_fn(*_):
            gemini_calls.append(1)
            if len(gemini_calls) == 1:
                err = RuntimeError("429 generate_requests_per_day exhausted; retryDelay: 10s")
                err.status_code = 429
                raise err
            return "gemini recovered"

        providers = [
            self.provider("Gemini", gemini_fn),
            self.provider("Groq", lambda *_: "groq ok"),
            self.provider("OpenRouter", lambda *_: "openrouter"),
        ]
        with patch.object(ai.time, "monotonic", return_value=1000.0):
            first = self.run_with(providers)
            self.assertEqual(first, ("groq ok", None, "Groq"))
            self.assertEqual(ai.get_provider_availability()["Gemini"]["reason"], "daily_quota_exhausted")
            second = self.run_with(providers)
            self.assertEqual(second, ("groq ok", None, "Groq"))
            self.assertEqual(len(gemini_calls), 1)
        with patch.object(ai.time, "monotonic", return_value=1015.0):
            third = self.run_with(providers)
            self.assertEqual(third, ("gemini recovered", None, "Gemini"))
            self.assertEqual(len(gemini_calls), 2)

    def test_gemini_unavailable_and_groq_tpm_exhausted_falls_back_to_openrouter(self):
        def gemini_down(*_):
            err = RuntimeError("429 per_day quota exhausted")
            err.status_code = 429
            raise err

        def groq_tpm(*_):
            err = RuntimeError("429 tokens per minute (TPM) limit reached")
            err.status_code = 429
            raise err

        providers = [
            self.provider("Gemini", gemini_down),
            self.provider("Groq", groq_tpm),
            self.provider("OpenRouter", lambda *_: "openrouter ok"),
        ]
        result = self.run_with(providers)
        self.assertEqual(result, ("openrouter ok", None, "OpenRouter"))
        self.assertEqual(ai.get_provider_availability()["Groq"]["rate_limit_category"], "tpm_rate_limit")

    def test_groq_shared_tpm_window_across_concurrent_agents_falls_back_to_openrouter(self):
        providers = [
            self.provider("Groq", lambda *_: "groq ok"),
            self.provider("OpenRouter", lambda *_: "openrouter ok"),
        ]
        first = self.run_with(providers, env={"GROQ_TPM_BUDGET": "350"}, prompt="x" * 600, max_tokens=50)
        second = self.run_with(providers, env={"GROQ_TPM_BUDGET": "350"}, prompt="x" * 600, max_tokens=50)
        self.assertEqual(first, ("groq ok", None, "Groq"))
        self.assertEqual(second, ("openrouter ok", None, "OpenRouter"))

    def test_openrouter_uses_only_configured_model_and_distinguishes_account_vs_upstream(self):
        seen_models = []
        class FakeResponse:
            def __init__(self, status_code, payload=None, text=""):
                self.status_code = status_code
                self._payload = payload or {}
                self.text = text
                self.headers = {}
            def raise_for_status(self):
                if self.status_code >= 400:
                    err = RuntimeError(f"HTTP {self.status_code}: {self.text}")
                    err.status_code = self.status_code
                    err.response = self
                    raise err
            def json(self):
                return self._payload

        def post(_path, json=None):
            seen_models.append(json["model"])
            return FakeResponse(200, {"choices": [{"message": {"content": "or answer"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}})

        fake_client = types.SimpleNamespace(post=post, close=lambda: None)
        with patch.object(ai, "_openrouter_client", return_value=fake_client), patch.dict(
            "os.environ", {"OPENROUTER_API_KEY": "mock", "AI_PROVIDER_ORDER": "OpenRouter", "OPENROUTER_FALLBACK_MODELS": ""}
        ):
            res = ai.generate_ai_response("hello")
        self.assertEqual(res, ("or answer", None, "OpenRouter"))
        self.assertEqual(seen_models, ["nvidia/nemotron-3-super-120b-a12b:free"])

        account_err = RuntimeError("insufficient credits")
        account_err.status_code = 402
        upstream_err = RuntimeError("upstream provider returned error: overloaded")
        upstream_err.status_code = 502
        self.assertEqual(ai._error_category(account_err), "billing")
        self.assertEqual(ai._error_category(upstream_err), "upstream_capacity")


if __name__ == "__main__":
    unittest.main()
