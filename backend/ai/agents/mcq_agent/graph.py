"""Compiled LangGraph subgraph for the MCQ Generation Agent."""

from langgraph.graph import END, START, StateGraph

from backend.ai.agents.mcq_agent.nodes import generate_mcqs_node, validate_mcqs_node
from backend.ai.agents.mcq_agent.state import MCQState


def build_mcq_subgraph():
    builder = StateGraph(MCQState)
    builder.add_node("generate", generate_mcqs_node)
    builder.add_node("validate", validate_mcqs_node)
    builder.add_edge(START, "generate")
    builder.add_edge("generate", "validate")
    builder.add_edge("validate", END)
    return builder.compile()


mcq_graph = build_mcq_subgraph()
