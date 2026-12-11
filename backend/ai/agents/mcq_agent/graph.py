"""Compiled LangGraph subgraph for the MCQ Generation Agent."""

from langgraph.graph import END, START, StateGraph

from backend.ai.agents.mcq_agent.nodes import generate_mcqs_node, validate_mcqs_node
from backend.ai.agents.mcq_agent.nodes.generate import MAX_MCQ_GENERATION_ATTEMPTS
from backend.ai.agents.mcq_agent.state import MCQState


def _route_after_validation(state: MCQState) -> str:
    if state.get("mcq_error") or len(state.get("mcqs_data") or []) >= 20:
        return END
    if state.get("generation_attempts", 0) < MAX_MCQ_GENERATION_ATTEMPTS:
        return "generate"
    return END


def build_mcq_subgraph():
    builder = StateGraph(MCQState)
    builder.add_node("generate", generate_mcqs_node)
    builder.add_node("validate", validate_mcqs_node)
    builder.add_edge(START, "generate")
    builder.add_edge("generate", "validate")
    builder.add_conditional_edges(
        "validate",
        _route_after_validation,
        {"generate": "generate", END: END},
    )
    return builder.compile()


mcq_graph = build_mcq_subgraph()
