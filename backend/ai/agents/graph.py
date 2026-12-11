"""Supervisor LangGraph coordinating summary_agent, mcq_agent, and short_qa_agent subgraphs."""

from typing import Any

from langgraph.graph import END, START, StateGraph

from backend.ai.agents.mcq_agent import mcq_graph
from backend.ai.agents.nodes import assemble_study_pack_node, validate_input_node
from backend.ai.agents.short_qa_agent import short_qa_graph
from backend.ai.agents.state import SupervisorState
from backend.ai.agents.summary_agent import summary_graph


def _route_after_validation(state: SupervisorState) -> str:
    if state.get("error"):
        return END
    return "summary_agent"


def build_supervisor_graph():
    builder = StateGraph(SupervisorState)

    builder.add_node("validate_input", validate_input_node)
    builder.add_node("summary_agent", summary_graph)
    builder.add_node("mcq_agent", mcq_graph)
    builder.add_node("short_qa_agent", short_qa_graph)
    builder.add_node("assemble", assemble_study_pack_node)

    builder.add_edge(START, "validate_input")
    builder.add_conditional_edges(
        "validate_input",
        _route_after_validation,
        {"summary_agent": "summary_agent", END: END},
    )
    # Sequential execution avoids hitting a single provider's TPM quota at once.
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
) -> tuple[dict[str, Any] | None, str | None, dict[str, str] | None]:
    """Invoke the Supervisor LangGraph to produce a complete study pack."""
    result = supervisor_graph.invoke(
        {
            "lecture_text": lecture_text,
            "difficulty": difficulty,
            "stream_callback": stream_callback,
        }
    )
    return (
        result.get("study_pack"),
        result.get("error"),
        result.get("agent_providers"),
    )
