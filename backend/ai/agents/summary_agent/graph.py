"""Compiled LangGraph subgraph for the Summary Notes Agent."""

from langgraph.graph import END, START, StateGraph

from backend.ai.agents.summary_agent.nodes import (
    generate_summary_node,
    validate_summary_node,
)
from backend.ai.agents.summary_agent.state import SummaryState


def build_summary_subgraph():
    builder = StateGraph(SummaryState)
    builder.add_node("generate", generate_summary_node)
    builder.add_node("validate", validate_summary_node)
    builder.add_edge(START, "generate")
    builder.add_edge("generate", "validate")
    builder.add_edge("validate", END)
    return builder.compile()


summary_graph = build_summary_subgraph()
