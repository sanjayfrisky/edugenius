"""Mocked tests for provider classification, retries, fallback and concurrency."""

import asyncio
import sys
import threading
import time
import types
import unittest
from unittest.mock import patch

from modules.ai_generator import generator as ai
from modules.ai_generator import providers as provider_impl
from modules.ai_generator.rate_limiter import UserRateLimitError, enforce_user_rate_limit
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

    def test_groq_stream_success_emits_provider_delta_and_done(self):
        groq = self.provider("Groq", lambda *_: None)

        def stream(*_args):
            provider_impl._capture_finish_reason("stop")
            yield "Grounded answer."

        groq["stream"] = stream
        with patch.object(ai, "_PROVIDERS", (groq,)), \
             patch.object(ai, "_attempt_count", return_value=1), \
             patch.dict("os.environ", {"AI_PROVIDER_ORDER": "Groq", "GROQ_KEY": "mock-key"}, clear=False):
            events = list(ai.generate_ai_response_stream("question", max_tokens=1500))

        self.assertEqual(events, [
            {"type": "provider", "provider": "Groq"},
            {"type": "delta", "content": "Grounded answer."},
            {"type": "done"},
        ])

    def test_stream_provider_failure_before_output_returns_safe_error(self):
        groq = self.provider("Groq", lambda *_: None)

        def unavailable(*_args):
            error = RuntimeError("upstream unavailable")
            error.status_code = 503
            raise error
            yield "unreachable"

        groq["stream"] = unavailable
        with patch.object(ai, "_PROVIDERS", (groq,)), \
             patch.object(ai, "_attempt_count", return_value=1), \
             patch.dict("os.environ", {"AI_PROVIDER_ORDER": "Groq", "GROQ_KEY": "mock-key"}, clear=False):
            events = list(ai.generate_ai_response_stream("question", max_tokens=1500))

        self.assertEqual(events[-1], {
            "type": "error",
            "error": "All configured AI providers failed before response streaming began.",
        })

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

    def test_groq_production_429_with_billing_url_is_tpm_rate_limit(self):
        message = (
            "Error code: 429 - {'error': {'message': 'Rate limit reached for model "
            "openai/gpt-oss-120b on tokens per minute (TPM): Limit 8000, Used 7497, "
            "Requested 1941. Please try again in 10.785s. Visit "
            "https://console.groq.com/settings/billing to learn more.', "
            "'type': 'tokens', 'code': 'rate_limit_exceeded'}}"
        )
        error = RuntimeError(message)
        error.status_code = 429

        self.assertEqual(ai._error_category(error), "tpm_rate_limit")
        self.assertAlmostEqual(ai._rate_limit_cooldown_seconds(error), 10.785)

        with patch.object(ai.time, "monotonic", return_value=100.0):
            ai._record_provider_result("Groq", False, ai._error_category(error), error)
            cooldown_until = ai._CIRCUITS["Groq"][1]
            self.assertFalse(ai._circuit_available("Groq"))
        self.assertAlmostEqual(cooldown_until, 110.785)
        with patch.object(ai.time, "monotonic", return_value=110.786):
            self.assertTrue(ai._circuit_available("Groq"))
        self.assertEqual(ai.get_provider_availability()["Groq"]["reason"], "rate_limit_exhausted")

    def test_http_402_billing_restriction_remains_permanently_quarantined(self):
        error = RuntimeError("Billing configuration required; restore API billing to continue.")
        error.status_code = 402

        self.assertEqual(ai._error_category(error), "billing")
        ai._record_provider_result("Groq", False, ai._error_category(error), error)
        self.assertFalse(ai._circuit_available("Groq"))
        self.assertEqual(
            ai.get_provider_availability()["Groq"]["reason"],
            "billing_configuration_required",
        )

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
        provider_impl._groq_client.cache_clear()
        with patch.dict(sys.modules, {"groq": groq_module}):
            first = provider_impl._groq_client("mock-key")
            second = provider_impl._groq_client("mock-key")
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
        with patch.object(provider_impl, "_groq_client", return_value=client):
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
        with patch.object(provider_impl, "_groq_client", return_value=client):
            result = ai._generate_with_groq("prompt", 321, "mock-key", "mock-model")
        self.assertEqual(result, "complete")
        self.assertEqual(received[1]["max_tokens"], 321)

    def test_default_provider_priority_is_gemini_groq_openrouter_with_approved_model(self):
        order = ai._ordered_providers()
        self.assertEqual([p["name"] for p in order], ["Gemini", "Groq", "OpenRouter"])
        self.assertEqual(order[2]["default_model"], "nvidia/nemotron-3-super-120b-a12b:free")

    def test_openrouter_default_model_is_consistent_in_settings_and_provider_manager(self):
        from backend.core.config import get_settings

        get_settings.cache_clear()
        try:
            with patch.dict("os.environ", {}, clear=True):
                settings = get_settings()
                provider = next(item for item in ai._PROVIDERS if item["name"] == "OpenRouter")
                self.assertEqual(settings.openrouter_model, "nvidia/nemotron-3-super-120b-a12b:free")
                self.assertEqual(provider["default_model"], settings.openrouter_model)
        finally:
            get_settings.cache_clear()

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

    def test_all_provider_failure_returns_safe_error_and_preserves_latency_metadata(self):
        def failed(name):
            def invoke(*_args):
                raise RuntimeError(f"{name} unavailable")
            return invoke

        providers = [
            self.provider("Gemini", failed("Gemini")),
            self.provider("Groq", failed("Groq")),
            self.provider("OpenRouter", failed("OpenRouter")),
        ]
        result = self.run_with(providers)
        self.assertIsNone(result[0])
        self.assertIn("All configured AI providers failed", result[1])
        self.assertIn("Gemini [provider_error]", result[1])
        self.assertIn("Groq [provider_error]", result[1])
        self.assertIn("OpenRouter [provider_error]", result[1])
        self.assertIsNone(result[2])
        self.assertTrue(all(ai._PROVIDER_LATENCIES[name] >= 0 for name in ("Gemini", "Groq", "OpenRouter")))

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
        with patch.object(provider_impl, "_openrouter_client", return_value=fake_client), patch.dict(
            "os.environ", {
                "OPENROUTER_API_KEY": "mock",
                "OPENROUTER_MODEL": "nvidia/nemotron-3-super-120b-a12b:free",
                "AI_PROVIDER_ORDER": "OpenRouter",
                "OPENROUTER_FALLBACK_MODELS": "",
            }
        ):
            res = ai.generate_ai_response("hello")
        self.assertEqual(res, ("or answer", None, "OpenRouter"))
        self.assertEqual(seen_models, ["nvidia/nemotron-3-super-120b-a12b:free"])
        self.assertEqual(ai.get_last_provider_metrics()["input_tokens"], 10)
        self.assertEqual(ai.get_last_provider_metrics()["output_tokens"], 5)

        account_err = RuntimeError("insufficient credits")
        account_err.status_code = 402
        upstream_err = RuntimeError("upstream provider returned error: overloaded")
        upstream_err.status_code = 502
        self.assertEqual(ai._error_category(account_err), "billing")
        self.assertEqual(ai._error_category(upstream_err), "upstream_capacity")

    def test_openrouter_429_classification_allowlists_headers_and_sanitizes_details(self):
        cases = {
            "insufficient_quota": "account_quota",
            "tokens per minute exceeded": "tpm_limit",
            "requests_per_minute exceeded": "rpm_limit",
            "too many concurrent requests": "concurrency_limit",
            "temporary capacity": "rate_limit_unknown",
        }
        for message, expected in cases.items():
            with self.subTest(expected=expected):
                error = ai.OpenRouterHTTPError(
                    429,
                    {"error": {"code": "rate_limit", "message": message + " bearer sk-secret-value"}},
                    {"Retry-After": "12", "Authorization": "Bearer private", "X-RateLimit-Reset-Tokens": "9s"},
                )
                self.assertEqual(error.rate_limit_classification, expected)
                self.assertEqual(error.rate_limit_headers, {"retry-after": "12", "x-ratelimit-reset-tokens": "9s"})
                self.assertNotIn("sk-secret-value", str(error.details))
                self.assertNotIn("private", str(error.rate_limit_headers))

    def test_openrouter_error_handles_missing_headers_and_invalid_reset_values(self):
        error = ai.OpenRouterHTTPError(429, {"error": {"message": "unknown limit"}})
        self.assertEqual(error.rate_limit_headers, {})
        self.assertEqual(ai._rate_limit_cooldown_seconds(error), ai._default_rate_limit_cooldown_seconds())
        error.rate_limit_headers = {"retry-after": "not-a-date", "x-ratelimit-reset-tokens": "NaN"}
        self.assertEqual(ai._rate_limit_cooldown_seconds(error), ai._default_rate_limit_cooldown_seconds())

    def test_openrouter_adapter_preserves_http_diagnostics_without_response_body_in_exception(self):
        class Response:
            status_code = 429
            headers = {"Retry-After": "7", "Set-Cookie": "private=secret"}
            def json(self):
                return {"error": {"code": "rate_limit", "message": "requests per minute limit"}}
        client = types.SimpleNamespace(post=lambda *_args, **_kwargs: Response())
        with patch.object(provider_impl, "_openrouter_client", return_value=client):
            with self.assertRaises(ai.OpenRouterHTTPError) as caught:
                ai._generate_with_openrouter("sensitive prompt", 20, "mock-key", "nvidia/nemotron-3-super-120b-a12b:free")
        self.assertEqual(caught.exception.status_code, 429)
        self.assertEqual(caught.exception.rate_limit_headers, {"retry-after": "7"})
        self.assertEqual(caught.exception.rate_limit_classification, "rpm_limit")
        self.assertNotIn("sensitive prompt", str(caught.exception))

    def test_openrouter_429_cools_provider_and_falls_back_without_immediate_retry(self):
        calls = []
        def limited(*_args):
            calls.append("OpenRouter")
            raise ai.OpenRouterHTTPError(429, {"error": {"message": "unknown limit"}}, {"Retry-After": "20"})
        providers = [self.provider("OpenRouter", limited), self.provider("Groq", lambda *_: "fallback")]
        result = self.run_with(providers, env={"AI_PROVIDER_MAX_ATTEMPTS": "3"})
        self.assertEqual(result, ("fallback", None, "Groq"))
        self.assertEqual(calls, ["OpenRouter"])
        state = ai.get_provider_availability()["OpenRouter"]
        self.assertEqual(state["rate_limit_category"], "rate_limit")
        self.assertFalse(ai._circuit_available("OpenRouter"))

    def test_openrouter_404_quarantines_model_without_retrying_another_model(self):
        calls = []

        class FakeResponse:
            status_code = 404
            text = "model not found"
            headers = {}

            def raise_for_status(self):
                error = RuntimeError("HTTP 404: model not found")
                error.status_code = self.status_code
                error.response = self
                raise error

        class FakeClient:
            def post(self, path, json=None):
                calls.append((path, json["model"]))
                return FakeResponse()

        provider = next(item for item in ai._PROVIDERS if item["name"] == "OpenRouter")
        with patch.object(provider_impl, "_openrouter_client", return_value=FakeClient()), patch.dict(
            "os.environ",
            {
                provider["key_env"]: "mock-key",
                provider["model_env"]: "nvidia/nemotron-3-super-120b-a12b:free",
                "AI_PROVIDER_ORDER": "OpenRouter",
                "OPENROUTER_FALLBACK_MODELS": "must-not-be-used/model",
            },
        ):
            result = ai.generate_ai_response("Return a short greeting.", max_tokens=32)
            state = ai.get_provider_availability()["OpenRouter"]
            second_result = ai.generate_ai_response("Return a short greeting.", max_tokens=32)

        self.assertIsNone(result[0])
        self.assertIn("configured_model_unavailable", result[1])
        self.assertEqual(calls, [("/chat/completions", "nvidia/nemotron-3-super-120b-a12b:free")])
        self.assertEqual(state["status"], "unavailable")
        self.assertTrue(state["requires_revalidation"])
        self.assertIn("unavailable", second_result[1])
        not_found = RuntimeError("HTTP 404: model not found")
        not_found.status_code = 404
        self.assertEqual(ai._error_category(not_found), "model_unavailable")

    def test_openrouter_quarantine_requires_successful_revalidation(self):
        with ai._CIRCUIT_LOCK:
            ai._CIRCUITS["OpenRouter"] = (1, float("inf"))
            ai._PROVIDER_AVAILABILITY["OpenRouter"] = {
                "status": "unavailable", "reason": "configured_model_unavailable",
                "requires_revalidation": True,
            }
        with self.assertRaises(ValueError):
            ai.revalidate_provider("OpenRouter", verification_succeeded=False)
        self.assertFalse(ai._circuit_available("OpenRouter"))
        ai.revalidate_provider("OpenRouter", verification_succeeded=True)
        self.assertTrue(ai._circuit_available("OpenRouter"))
        self.assertEqual(ai.get_provider_availability()["OpenRouter"]["reason"], "configuration_revalidated")

    def test_provider_specific_connect_and_read_timeouts_keep_legacy_read_default(self):
        with patch.dict("os.environ", {
            "AI_REQUEST_TIMEOUT_SECONDS": "30",
            "AI_CONNECT_TIMEOUT_SECONDS": "8",
            "GEMINI_CONNECT_TIMEOUT_SECONDS": "3",
            "GEMINI_READ_TIMEOUT_SECONDS": "45",
            "GROQ_READ_TIMEOUT_SECONDS": "18",
        }, clear=False):
            self.assertEqual(ai._provider_timeouts("Gemini")["connect"], 3)
            self.assertEqual(ai._provider_timeouts("Gemini")["read"], 45)
            self.assertEqual(ai._provider_timeouts("Groq")["connect"], 8)
            self.assertEqual(ai._provider_timeouts("Groq")["read"], 18)
            self.assertEqual(ai._provider_timeouts("OpenRouter")["read"], 30)

    def test_gemini_http_client_preserves_distinct_connection_and_read_timeouts(self):
        from google.genai import types as genai_types

        with patch.dict("os.environ", {
            "GEMINI_CONNECT_TIMEOUT_SECONDS": "2",
            "GEMINI_READ_TIMEOUT_SECONDS": "37",
        }, clear=False):
            options = ai._gemini_http_options(genai_types)
        try:
            request = options.httpx_client.build_request(
                "GET", "https://example.invalid", timeout=options.timeout / 1000
            )
            self.assertEqual(request.extensions["timeout"]["connect"], 2)
            self.assertEqual(request.extensions["timeout"]["read"], 37)
        finally:
            options.httpx_client.close()

    def test_provider_queue_timeout_is_separate_and_does_not_release_unowned_slot(self):
        lock = threading.BoundedSemaphore(1)
        self.assertTrue(lock.acquire(blocking=False))
        with patch.dict("os.environ", {"GEMINI_PROVIDER_QUEUE_TIMEOUT_SECONDS": "0.05"}, clear=False):
            started = time.perf_counter()
            with self.assertRaises(ai.ProviderQueueTimeoutError):
                ai._acquire_provider_lock(lock, "Gemini")
            elapsed = time.perf_counter() - started
        self.assertGreaterEqual(elapsed, 0.04)
        self.assertEqual(ai._error_category(ai.ProviderQueueTimeoutError("queue full")), "queue_timeout")
        lock.release()
        self.assertTrue(lock.acquire(blocking=False))
        lock.release()

    def test_queue_timeout_falls_back_without_marking_provider_unavailable(self):
        gemini_lock = threading.BoundedSemaphore(1)
        gemini_lock.acquire()
        called = []
        providers = (
            self.provider("Gemini", lambda *_: called.append("gemini") or "unexpected"),
            self.provider("Groq", lambda *_: called.append("groq") or "fallback"),
        )
        env = {
            "Gemini_KEY": "mock", "Groq_KEY": "mock",
            "AI_PROVIDER_ORDER": "Gemini,Groq",
            "GEMINI_PROVIDER_QUEUE_TIMEOUT_SECONDS": "0.05",
            "AI_PROVIDER_MAX_ATTEMPTS": "1",
        }
        try:
            with patch.object(ai, "_PROVIDERS", providers), patch.dict("os.environ", env, clear=False), \
                 patch.dict(ai._PROVIDER_LOCKS, {"Gemini": gemini_lock}):
                result = ai.generate_ai_response("synthetic", max_tokens=32)
                self.assertEqual(result, ("fallback", None, "Groq"))
            self.assertEqual(called, ["groq"])
            self.assertNotIn("Gemini", ai.get_provider_availability())
        finally:
            gemini_lock.release()

    def test_provider_semaphore_is_released_after_provider_exception(self):
        lock = threading.BoundedSemaphore(1)
        def failure(*_args):
            raise ValueError("mock provider rejection")
        providers = (self.provider("Gemini", failure),)
        with patch.object(ai, "_PROVIDERS", providers), patch.dict(
            "os.environ", {"Gemini_KEY": "mock", "AI_PROVIDER_MAX_ATTEMPTS": "1"}, clear=False
        ), patch.dict(ai._PROVIDER_LOCKS, {"Gemini": lock}):
            result = ai.generate_ai_response("synthetic", max_tokens=32)
        self.assertIsNone(result[0])
        self.assertTrue(lock.acquire(timeout=0.1))
        lock.release()

    def test_provider_attempt_retries_transient_504_with_configured_count(self):
        calls = []
        def transient_then_success(*_args):
            calls.append(1)
            if len(calls) == 1:
                error = RuntimeError("upstream deadline")
                error.status_code = 504
                raise error
            return "recovered"
        result = self.run_with(
            [self.provider("Gemini", transient_then_success)],
            env={"GEMINI_MAX_ATTEMPTS": "2"},
        )
        self.assertEqual(result, ("recovered", None, "Gemini"))
        self.assertEqual(len(calls), 2)

    def test_connect_and_read_timeout_errors_keep_distinct_categories(self):
        self.assertEqual(ai._error_category(ai.httpx.ConnectTimeout("connect")), "connection_timeout")
        self.assertEqual(ai._error_category(ai.httpx.ReadTimeout("read")), "read_timeout")

    def test_fallback_records_start_completion_and_final_provider(self):
        gemini = self.provider("Gemini", lambda *_: (_ for _ in ()).throw(ValueError("rejected")))
        groq = self.provider("Groq", lambda *_: "fallback")
        entries = []
        with patch.object(ai, "log_stage", side_effect=lambda stage, duration, **kwargs: entries.append((stage, kwargs))):
            result = self.run_with([gemini, groq], env={"AI_PROVIDER_MAX_ATTEMPTS": "1"})
        self.assertEqual(result, ("fallback", None, "Groq"))
        success = next(kwargs for stage, kwargs in entries if stage == "provider_attempt" and kwargs.get("success", True))
        self.assertTrue(success["fallback_started_at"])
        self.assertTrue(success["fallback_completed_at"])
        self.assertEqual(success["final_successful_provider"], "Groq")
        self.assertGreaterEqual(success["fallback_duration_ms"], 0)

    def test_groq_queue_timeout_defaults_to_20s_and_caps_at_deadline(self):
        with patch.dict("os.environ", {}, clear=False):
            self.assertEqual(ai._provider_queue_timeout_seconds("Groq"), 20.0)
            capped = ai._provider_queue_timeout_seconds("Groq", deadline_at=time.monotonic() + 0.5)
            self.assertLessEqual(capped, 0.55)
            self.assertGreater(capped, 0.0)

    def test_request_cancellation_stops_without_calling_provider(self):
        calls = []
        cancel = threading.Event()
        cancel.set()
        gemini = self.provider("Gemini", lambda *_: calls.append(1) or "ok")
        with patch.object(ai, "_PROVIDERS", (gemini,)), patch.dict(
            "os.environ", {"Gemini_KEY": "mock", "AI_PROVIDER_ORDER": "Gemini"}
        ):
            answer, error, provider = ai.generate_ai_response("hello", cancel_event=cancel)
        self.assertIsNone(answer)
        self.assertIsNone(provider)
        self.assertEqual(error, "Generation was stopped.")
        self.assertEqual(calls, [])

    def test_all_unavailable_includes_earliest_reset_hint(self):
        def rate_limited(*_):
            err = RuntimeError("rate limit exceeded")
            err.status_code = 429
            err.response = type("Response", (), {"headers": {"Retry-After": "12s"}})()
            raise err
        providers = [self.provider("Gemini", rate_limited), self.provider("Groq", rate_limited)]
        answer, error, provider = self.run_with(providers)
        self.assertIsNone(answer)
        self.assertIsNone(provider)
        self.assertIn("Earliest provider reset:", error)

    def test_per_user_rate_limit_blocks_excessive_requests(self):
        from backend.core.security import AuthenticatedUser
        user = AuthenticatedUser("user-a", access_token="verified-test-token")
        with patch.dict("os.environ", {"AI_USER_RATE_LIMIT_PER_MINUTE": "2"}), patch(
            "backend.db.client.get_user_supabase_client"
        ) as client_factory:
            rpc = client_factory.return_value.rpc.return_value.execute
            rpc.side_effect = [
                type("Response", (), {"data": [{"allowed": True, "retry_after_seconds": 0}]})(),
                type("Response", (), {"data": [{"allowed": False, "retry_after_seconds": 17}]})(),
            ]
            enforce_user_rate_limit(user)
            with self.assertRaises(UserRateLimitError) as ctx:
                enforce_user_rate_limit(user)
            self.assertEqual(ctx.exception.retry_after_seconds, 17)
            self.assertEqual(client_factory.call_count, 2)


if __name__ == "__main__":
    unittest.main()
