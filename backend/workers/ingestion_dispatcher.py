"""Bounded in-process dispatch for document ingestion jobs."""

from concurrent.futures import Future, ThreadPoolExecutor
import threading
from time import perf_counter
from typing import Any

from backend.ai.rag.diagnostics import record_unattributed_worker_failure
from backend.utils.performance import capture_request_context, measure_stage, request_context
from backend.utils.logger import logger
from backend.workers.ingestion_worker import run_ingestion_worker

MAX_INGESTION_WORKERS = 2
MAX_QUEUED_INGESTIONS = 4


class IngestionQueueFull(RuntimeError):
    """Raised when the bounded ingestion queue has no available slot."""


class IngestionDispatcher:
    """Keep ingestion task creation bounded and reject duplicate active jobs."""

    def __init__(self, max_workers: int = MAX_INGESTION_WORKERS, max_queued: int = MAX_QUEUED_INGESTIONS):
        if max_workers < 1 or max_queued < 0:
            raise ValueError("Invalid ingestion executor limits.")
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="rag-ingestion")
        self._slots = threading.BoundedSemaphore(max_workers + max_queued)
        self._lock = threading.Lock()
        self._active_jobs: set[str] = set()

    def submit(self, authenticated_user: Any, document_id: str, job_id: str) -> Future | None:
        """Submit a job without blocking the request when capacity is exhausted."""
        with self._lock:
            if job_id in self._active_jobs:
                return None
            if not self._slots.acquire(blocking=False):
                raise IngestionQueueFull("Ingestion capacity is currently full.")
            self._active_jobs.add(job_id)
        request_correlation = capture_request_context()
        try:
            future = self._executor.submit(
                self._run_with_request_context, request_correlation, authenticated_user, document_id, job_id
            )
        except Exception:
            self._release(job_id)
            raise
        future.add_done_callback(lambda _future: self._release(job_id))
        return future

    def _run_with_request_context(self, correlation, authenticated_user, document_id, job_id) -> None:
        with request_context(correlation):
            with measure_stage("rag_ingestion_job"):
                self._run(authenticated_user, document_id, job_id)

    def _run(self, authenticated_user: Any, document_id: str, job_id: str) -> None:
        started = perf_counter()
        try:
            result = run_ingestion_worker(authenticated_user, document_id, job_id=job_id)
            if result.get("status") != "completed":
                logger.warning("Ingestion worker returned an incomplete result (status=%s).", result.get("status"))
        except Exception as exc:
            logger.error(
                "ingestion_worker job_id=%s document_id=%s stage=worker duration_ms=%.2f status=failure error_type=%s",
                job_id,
                document_id,
                (perf_counter() - started) * 1000,
                type(exc).__name__,
            )
            try:
                record_unattributed_worker_failure(
                    authenticated_user,
                    job_id,
                    document_id,
                    exc,
                )
            except Exception as update_exc:
                logger.error("Failed to mark ingestion job failed (%s).", type(update_exc).__name__)

    def _release(self, job_id: str) -> None:
        with self._lock:
            self._active_jobs.discard(job_id)
            self._slots.release()

    def shutdown(self) -> None:
        """Wait for accepted jobs to finish during application shutdown."""
        self._executor.shutdown(wait=True, cancel_futures=False)


ingestion_dispatcher = IngestionDispatcher()
