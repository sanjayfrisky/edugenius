"""Compiled LangGraph subgraph for the Two-Mark Q&A Agent."""

from langgraph.graph import END, START, StateGraph

from backend.ai.agents.short_qa_agent.nodes import (
    generate_short_qa_node,
    validate_short_qa_node,
)
from backend.ai.agents.short_qa_agent.state import ShortQAState


def build_short_qa_subgraph():
    builder = StateGraph(ShortQAState)
    builder.add_node("generate", generate_short_qa_node)
    builder.add_node("validate", validate_short_qa_node)
    builder.add_edge(START, "generate")
    builder.add_edge("generate", "validate")
    builder.add_edge("validate", END)
    return builder.compile()


short_qa_graph = build_short_qa_subgraph()
