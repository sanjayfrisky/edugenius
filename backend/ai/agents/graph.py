"""Supervisor LangGraph coordinating summary_agent, mcq_agent, and short_qa_agent subgraphs."""

from collections import OrderedDict
import copy
import hashlib
import os
import threading
import time
from typing import Any

from langgraph.graph import END, START, StateGraph

from backend.ai.agents.mcq_agent import mcq_graph
from backend.ai.agents.nodes import assemble_study_pack_node, validate_input_node
from backend.ai.agents.short_qa_agent import short_qa_graph
from backend.ai.agents.state import SupervisorState
from backend.ai.agents.summary_agent import summary_graph
from backend.core.tracing import trace_operation
from backend.utils.performance import _model_for_provider, log_stage, measure_stage


def _route_after_validation(state: SupervisorState, parallel_agents: bool) -> str:
    if state.get("error"):
        return END
    return "parallel_agents" if parallel_agents else "summary_agent"


def _dispatch_parallel_agents(_state: SupervisorState) -> dict[str, Any]:
    """Fan out independent study-pack agents after input validation."""
    return {}


def _invoke_subgraph(graph, state: SupervisorState, stage: str, output_keys: tuple[str, ...]):
    """Run an agent subgraph on the shared input and return only its owned fields."""
    inputs = {
        "lecture_text": state.get("lecture_text", ""),
        "difficulty": state.get("difficulty", "Beginner"),
        "stream_callback": state.get("stream_callback"),
    }
    agent_name = stage.removesuffix("_agent_execution")
    agent_started = time.perf_counter()
    with measure_stage(
        stage,
        agent_name=agent_name,
        metrics={"character_count": len(inputs["lecture_text"])},
    ) as measurement:
        result = graph.invoke(inputs)
        error_keys = [key for key in output_keys if key.endswith("_error")]
        execution_failed = any(result.get(key) for key in error_keys)
        if execution_failed:
            measurement.fail("agent_failure")
    provider_keys = [key for key in output_keys if key.endswith("_provider")]
    provider = next((result.get(key) for key in provider_keys if result.get(key)), None)
    log_stage(
        "agent_execution_result",
        (time.perf_counter() - agent_started) * 1000,
        success=not execution_failed,
        provider=provider,
        model=_model_for_provider(provider),
        agent_name=agent_name,
        failure_category="agent_failure" if execution_failed else None,
    )
    return {key: result.get(key) for key in output_keys}


_MAX_STUDY_PACK_CACHE = 64
_CACHE_LOCK = threading.Lock()
_STUDY_PACK_CACHE: OrderedDict[str, tuple[dict[str, Any], dict[str, str]]] = OrderedDict()
_PARTIAL_STUDY_PACK_CACHE: OrderedDict[str, dict[str, Any]] = OrderedDict()
_IN_FLIGHT_JOBS: dict[str, threading.Event] = {}


def clear_study_pack_caches() -> None:
    """Clear completed and partial study-pack caches (for tests)."""
    with _CACHE_LOCK:
        _STUDY_PACK_CACHE.clear()
        _PARTIAL_STUDY_PACK_CACHE.clear()
        _IN_FLIGHT_JOBS.clear()


def compute_study_pack_cache_key(
    lecture_text: str,
    difficulty: str,
    user_id: str = "",
) -> str:
    """Compute a user-scoped key from document content and generation configuration."""
    content_hash = hashlib.sha256((lecture_text or "").strip().encode("utf-8")).hexdigest()
    config_parts = "|".join(
        [
            user_id or "anonymous",
            difficulty or "Beginner",
            os.getenv("AI_PROVIDER_ORDER", "Gemini,Groq,OpenRouter"),
            os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
            os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
            os.getenv("OPENROUTER_MODEL", "nvidia/nemotron-3-super-120b-a12b:free"),
        ]
    )
    config_hash = hashlib.sha256(config_parts.encode("utf-8")).hexdigest()
    return f"{content_hash}:{config_hash}"


def _get_partial_agent_result(cache_key: str | None, data_key: str, provider_key: str) -> dict[str, Any] | None:
    if not cache_key:
        return None
    with _CACHE_LOCK:
        entry = _PARTIAL_STUDY_PACK_CACHE.get(cache_key)
        if not entry or entry.get(data_key) is None:
            return None
        return {
            data_key: copy.deepcopy(entry[data_key]),
            provider_key: entry.get(provider_key),
        }


def _run_summary_agent(state: SupervisorState):
    cached = _get_partial_agent_result(state.get("cache_key"), "summary_data", "summary_provider")
    if cached is not None:
        return {**cached, "summary_error": None}
    return _invoke_subgraph(
        summary_graph,
        state,
        "summary_agent_execution",
        ("summary_data", "summary_provider", "summary_error"),
    )


def _run_mcq_agent(state: SupervisorState):
    cached = _get_partial_agent_result(state.get("cache_key"), "mcqs_data", "mcq_provider")
    if cached is not None and len(cached["mcqs_data"]) == 20:
        return {**cached, "mcq_error": None}
    return _invoke_subgraph(
        mcq_graph,
        state,
        "mcq_agent_execution",
        ("mcqs_data", "mcq_provider", "mcq_error"),
    )


def _run_short_qa_agent(state: SupervisorState):
    cached = _get_partial_agent_result(state.get("cache_key"), "short_qa_data", "short_qa_provider")
    if cached is not None and len(cached["short_qa_data"]) == 5:
        return {**cached, "short_qa_error": None}
    return _invoke_subgraph(
        short_qa_graph,
        state,
        "short_qa_agent_execution",
        ("short_qa_data", "short_qa_provider", "short_qa_error"),
    )


def _assemble_measured(state: SupervisorState) -> dict[str, Any]:
    """Measure final validation and study-pack aggregation as its own stage."""
    with measure_stage("study_pack_aggregation", agent_name="supervisor") as measurement:
        result = assemble_study_pack_node(state)
        if result.get("error"):
            measurement.fail("aggregation_failure")
        return result


def build_supervisor_graph():
    builder = StateGraph(SupervisorState)
    parallel_setting = os.getenv("STUDY_PACK_PARALLEL_AGENTS", "true").strip().lower()
    parallel_agents = parallel_setting not in {"0", "false", "no", "off"}

    builder.add_node("validate_input", validate_input_node)
    builder.add_node("parallel_agents", _dispatch_parallel_agents)
    builder.add_node("summary_agent", _run_summary_agent)
    builder.add_node("mcq_agent", _run_mcq_agent)
    builder.add_node("short_qa_agent", _run_short_qa_agent)
    builder.add_node("assemble", _assemble_measured)

    builder.add_edge(START, "validate_input")
    builder.add_conditional_edges(
        "validate_input",
        lambda state: _route_after_validation(state, parallel_agents),
        {
            "parallel_agents": "parallel_agents",
            "summary_agent": "summary_agent",
            END: END,
        },
    )
    if parallel_agents:
        builder.add_edge("parallel_agents", "summary_agent")
        builder.add_edge("parallel_agents", "mcq_agent")
        builder.add_edge("parallel_agents", "short_qa_agent")
        builder.add_edge(["summary_agent", "mcq_agent", "short_qa_agent"], "assemble")
    else:
        builder.add_edge("summary_agent", "mcq_agent")
        builder.add_edge("mcq_agent", "short_qa_agent")
        builder.add_edge("short_qa_agent", "assemble")
    builder.add_edge("assemble", END)

    return builder.compile()


supervisor_graph = build_supervisor_graph()


def coordinate_study_pack(
    lecture_text: str,
    difficulty: str = "Beginner",
    stream_callback=None,
    user_id: str = "",
) -> tuple[dict[str, Any] | None, str | None, dict[str, str] | None]:
    """Invoke the Supervisor LangGraph with user-safe caching, deduplication, and partial recovery."""
    has_text = bool(lecture_text and lecture_text.strip())
    cache_key = compute_study_pack_cache_key(lecture_text, difficulty, user_id=user_id) if has_text else None
    leader_event: threading.Event | None = None

    if cache_key and stream_callback is None:
        wait_event: threading.Event | None = None
        with _CACHE_LOCK:
            cached = _STUDY_PACK_CACHE.get(cache_key)
            if cached is not None:
                _STUDY_PACK_CACHE.move_to_end(cache_key)
                return copy.deepcopy(cached[0]), None, dict(cached[1])
            wait_event = _IN_FLIGHT_JOBS.get(cache_key)
            if wait_event is None:
                leader_event = threading.Event()
                _IN_FLIGHT_JOBS[cache_key] = leader_event
        if wait_event is not None:
            wait_event.wait(timeout=120.0)
            with _CACHE_LOCK:
                cached = _STUDY_PACK_CACHE.get(cache_key)
                if cached is not None:
                    _STUDY_PACK_CACHE.move_to_end(cache_key)
                    return copy.deepcopy(cached[0]), None, dict(cached[1])
                leader_event = threading.Event()
                _IN_FLIGHT_JOBS[cache_key] = leader_event

    try:
        with trace_operation(
            "study_pack_supervisor",
            run_type="chain",
            inputs={
                "difficulty": difficulty,
                "lecture_chars": len(lecture_text or ""),
                "streaming": stream_callback is not None,
            },
        ) as span:
            with measure_stage("study_pack_generation"):
                with measure_stage("agent_execution", metrics={"character_count": len(lecture_text or "")}):
                    result = supervisor_graph.invoke(
                        {
                            "lecture_text": lecture_text,
                            "difficulty": difficulty,
                            "cache_key": cache_key,
                            "stream_callback": stream_callback,
                        }
                    )
            study_pack = result.get("study_pack")
            error = result.get("error")
            agent_providers = result.get("agent_providers")
            if cache_key:
                with _CACHE_LOCK:
                    if study_pack and not error:
                        _STUDY_PACK_CACHE[cache_key] = (copy.deepcopy(study_pack), dict(agent_providers or {}))
                        _STUDY_PACK_CACHE.move_to_end(cache_key)
                        while len(_STUDY_PACK_CACHE) > _MAX_STUDY_PACK_CACHE:
                            _STUDY_PACK_CACHE.popitem(last=False)
                        _PARTIAL_STUDY_PACK_CACHE.pop(cache_key, None)
                    else:
                        partial: dict[str, Any] = _PARTIAL_STUDY_PACK_CACHE.get(cache_key, {}).copy()
                        if result.get("summary_data") and not result.get("summary_error"):
                            partial["summary_data"] = copy.deepcopy(result["summary_data"])
                            partial["summary_provider"] = result.get("summary_provider")
                        if result.get("mcqs_data") and len(result["mcqs_data"]) == 20 and not result.get("mcq_error"):
                            partial["mcqs_data"] = copy.deepcopy(result["mcqs_data"])
                            partial["mcq_provider"] = result.get("mcq_provider")
                        if result.get("short_qa_data") and len(result["short_qa_data"]) == 5 and not result.get("short_qa_error"):
                            partial["short_qa_data"] = copy.deepcopy(result["short_qa_data"])
                            partial["short_qa_provider"] = result.get("short_qa_provider")
                        if partial:
                            _PARTIAL_STUDY_PACK_CACHE[cache_key] = partial
                            _PARTIAL_STUDY_PACK_CACHE.move_to_end(cache_key)
                            while len(_PARTIAL_STUDY_PACK_CACHE) > _MAX_STUDY_PACK_CACHE:
                                _PARTIAL_STUDY_PACK_CACHE.popitem(last=False)
            span.set_outputs(
                {
                    "has_study_pack": bool(study_pack),
                    "error": error,
                    "agent_providers": agent_providers,
                }
            )
            return study_pack, error, agent_providers
    finally:
        if cache_key and leader_event is not None:
            with _CACHE_LOCK:
                if _IN_FLIGHT_JOBS.get(cache_key) is leader_event:
                    _IN_FLIGHT_JOBS.pop(cache_key, None)
            leader_event.set()
