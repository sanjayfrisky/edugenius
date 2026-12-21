"""Request-safe performance span and reporting tests."""

import json
import asyncio
import threading
import unittest
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from backend.benchmarks.stage5_performance_report import build_report
from backend.utils import performance


class PerformanceMonitorTests(unittest.TestCase):
    def _capture_records(self, action):
        records = []
        with patch.object(performance.logger, "info", side_effect=lambda line: records.append(json.loads(line))):
            action()
        return records

    def test_stage_has_unique_id_utc_timestamps_and_monotonic_duration(self):
        records = self._capture_records(lambda: self._run_stage())
        item = records[0]
        self.assertEqual(item["execution_stage"], "unit_stage")
        self.assertGreaterEqual(item["duration_ms"], 0)
        self.assertTrue(item["stage_id"])
        self.assertTrue(item["started_at"].endswith("+00:00"))
        self.assertTrue(item["ended_at"].endswith("+00:00"))
        self.assertLessEqual(item["started_at"], item["ended_at"])
        self.assertEqual(item["status"], "success")

    @staticmethod
    def _run_stage():
        with performance.measure_stage("unit_stage"):
            pass

    def test_nested_stage_records_parent_span(self):
        records = self._capture_records(self._run_nested_stages)
        parent = next(item for item in records if item["execution_stage"] == "parent")
        child = next(item for item in records if item["execution_stage"] == "child")
        self.assertEqual(child["parent_stage_id"], parent["stage_id"])
        self.assertNotEqual(parent["stage_id"], child["stage_id"])
        self.assertNotIn("parent_stage_id", parent)

    @staticmethod
    def _run_nested_stages():
        with performance.measure_stage("parent"):
            with performance.measure_stage("child"):
                pass

    def test_failure_category_is_safe_and_original_exception_propagates(self):
        records = self._capture_records(self._run_failed_stage)
        self.assertEqual(records[0]["status"], "failure")
        self.assertEqual(records[0]["exception_category"], "ValueError")
        self.assertNotIn("private contents", json.dumps(records))

    @staticmethod
    def _run_failed_stage():
        try:
            with performance.measure_stage("failure"):
                raise ValueError("private contents")
        except ValueError:
            pass

    def test_returned_failure_status_is_recorded(self):
        def run():
            with performance.measure_stage("returned_error") as status:
                status.fail("ProviderUnavailable")
        record = self._capture_records(run)[0]
        self.assertEqual(record["status"], "failure")
        self.assertEqual(record["exception_category"], "ProviderUnavailable")

    def test_metrics_allowlist_drops_prompt_and_secret_fields(self):
        def run():
            with performance.measure_stage(
                "safe_metrics",
                metrics={"batch_size": 4, "prompt": "private content", "api_key": "secret"},
            ):
                pass
        record = self._capture_records(run)[0]
        self.assertEqual(record["batch_size"], 4)
        self.assertNotIn("prompt", record)
        self.assertNotIn("api_key", record)
        self.assertNotIn("private content", json.dumps(record))

    def test_monitor_logger_failure_does_not_break_application_operation(self):
        with patch.object(performance.logger, "info", side_effect=RuntimeError("logger unavailable")):
            with performance.measure_stage("logger_failure_isolated"):
                result = "completed"
        self.assertEqual(result, "completed")

    def test_failed_api_request_logs_status_and_request_id(self):
        outgoing = []

        async def app(_scope, _receive, send):
            await send({"type": "http.response.start", "status": 418, "headers": []})
            await send({"type": "http.response.body", "body": b"failure"})

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            outgoing.append(message)

        async def invoke():
            scope = {
                "type": "http", "method": "GET", "path": "/probe", "headers": [],
                "state": {}, "route": SimpleNamespace(path="/probe"),
            }
            await performance.PerformanceMiddleware(app)(scope, receive, send)

        records = self._capture_records(lambda: asyncio.run(invoke()))
        request_log = next(item for item in records if item["execution_stage"] == "total_api_request")
        response_start = outgoing[0]
        self.assertEqual(request_log["status"], "failure")
        self.assertEqual(request_log["http_status"], 418)
        self.assertTrue(request_log["request_id"])
        self.assertIn((b"x-request-id", request_log["request_id"].encode("ascii")), response_start["headers"])

    def test_actual_and_estimated_token_counts_remain_distinct(self):
        def run():
            performance.log_stage(
                "provider_attempt", 4.2, provider="Gemini", model="mock-model", agent_name="mcq",
                input_tokens=23, output_tokens=7, estimated_input_tokens=31,
            )
        item = self._capture_records(run)[0]
        self.assertEqual(item["input_tokens"], 23)
        self.assertEqual(item["output_tokens"], 7)
        self.assertEqual(item["estimated_input_tokens"], 31)
        self.assertEqual(item["agent"], "mcq")

    def test_agent_span_records_agent_start_and_completion_boundaries(self):
        from backend.ai.agents.graph import _invoke_subgraph

        class FakeGraph:
            def invoke(self, _inputs):
                return {"summary_data": {"ok": True}}

        result = self._capture_records(lambda: _invoke_subgraph(
            FakeGraph(),
            {"lecture_text": "Synthetic lecture", "difficulty": "Beginner"},
            "summary_agent_execution",
            ("summary_data",),
        ))
        self.assertEqual(result[0]["agent"], "summary")
        self.assertEqual(result[0]["execution_stage"], "summary_agent_execution")
        self.assertTrue(result[0]["started_at"])
        self.assertTrue(result[0]["ended_at"])
        self.assertEqual(result[0]["character_count"], len("Synthetic lecture"))

    def test_agent_failure_and_aggregation_are_measured_separately(self):
        from backend.ai.agents.graph import _assemble_measured, _invoke_subgraph

        class FailedGraph:
            def invoke(self, _inputs):
                return {"summary_data": None, "summary_provider": "Groq", "summary_error": "mock failure"}

        def run():
            _invoke_subgraph(
                FailedGraph(),
                {"lecture_text": "Synthetic lecture", "difficulty": "Beginner"},
                "summary_agent_execution",
                ("summary_data", "summary_provider", "summary_error"),
            )
            _assemble_measured({"summary_error": "mock failure"})

        records = self._capture_records(run)
        failed_agent = next(item for item in records if item["execution_stage"] == "summary_agent_execution")
        self.assertEqual(failed_agent["status"], "failure")
        result_record = next(item for item in records if item["execution_stage"] == "agent_execution_result")
        self.assertEqual(result_record["provider"], "Groq")
        self.assertEqual(result_record["model"], "openai/gpt-oss-120b")
        self.assertEqual(result_record["status"], "failure")
        aggregation = next(item for item in records if item["execution_stage"] == "study_pack_aggregation")
        self.assertEqual(aggregation["status"], "failure")

    def test_concurrent_request_contexts_remain_isolated(self):
        barrier = threading.Barrier(4)

        def run(index):
            with performance.request_context((f"request-{index}", None)):
                with performance.measure_stage("concurrent_stage"):
                    barrier.wait(timeout=2)

        records = self._capture_records(lambda: self._run_concurrently(run))
        self.assertEqual({item["request_id"] for item in records}, {f"request-{i}" for i in range(4)})
        self.assertEqual(len({item["stage_id"] for item in records}), 4)
        starts = [item["started_at"] for item in records]
        ends = [item["ended_at"] for item in records]
        self.assertLess(max(starts), min(ends))

    @staticmethod
    def _run_concurrently(run):
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(run, range(4)))

    def test_stage4_values_are_labeled_simulated_and_missing_values_stay_null(self):
        report = build_report([], 0)
        self.assertEqual(report["measurement_status"], "no captured performance records supplied")
        self.assertIsNone(report["stages"].get("pdf_extraction"))
        self.assertEqual(report["stage4_simulated_comparison"]["status"], "simulated; not actual performance")

    def test_report_calculates_parallel_agent_overlap_from_measured_timestamps(self):
        records = [
            {
                "request_id": "parallel-request",
                "execution_stage": "summary_agent_execution",
                "started_at": "2026-12-20T10:00:00+00:00",
                "ended_at": "2026-12-20T10:00:02+00:00",
            },
            {
                "request_id": "parallel-request",
                "execution_stage": "mcq_agent_execution",
                "started_at": "2026-12-20T10:00:01+00:00",
                "ended_at": "2026-12-20T10:00:03+00:00",
            },
        ]
        summary = build_report(records)["parallel_agent_execution"]["parallel-request"]
        self.assertEqual(summary["agent_count"], 2)
        self.assertEqual(summary["parallel_overlap_ms"], 1000.0)
        self.assertEqual(summary["request_agent_wall_ms"], 3000.0)
        self.assertTrue(summary["overlap_observed"])

    def test_report_p95_is_only_calculated_for_twenty_or_more_observations(self):
        small = [{"execution_stage": "x", "duration_ms": i} for i in range(19)]
        large = [{"execution_stage": "x", "duration_ms": i} for i in range(20)]
        self.assertIsNone(build_report(small)["stages"]["x"]["p95_ms"])
        self.assertIsNotNone(build_report(large)["stages"]["x"]["p95_ms"])


if __name__ == "__main__":
    unittest.main()
