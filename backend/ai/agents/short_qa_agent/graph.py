"""Compiled LangGraph subgraph for the Two-Mark Q&A Agent."""

from langgraph.graph import END, START, StateGraph

from backend.ai.agents.short_qa_agent.nodes import (
    generate_short_qa_node,
    validate_short_qa_node,
)
from backend.ai.agents.short_qa_agent.nodes.generate import MAX_SHORT_QA_GENERATION_ATTEMPTS
from backend.ai.agents.short_qa_agent.state import ShortQAState


def _route_after_validation(state: ShortQAState) -> str:
    if state.get("short_qa_error") or len(state.get("short_qa_data") or []) == 5:
        return END
    if state.get("generation_attempts", 0) < MAX_SHORT_QA_GENERATION_ATTEMPTS:
        return "generate"
    return END


def build_short_qa_subgraph():
    builder = StateGraph(ShortQAState)
    builder.add_node("generate", generate_short_qa_node)
    builder.add_node("validate", validate_short_qa_node)
    builder.add_edge(START, "generate")
    builder.add_edge("generate", "validate")
    builder.add_conditional_edges("validate", _route_after_validation, {"generate": "generate", END: END})
    return builder.compile()


short_qa_graph = build_short_qa_subgraph()
