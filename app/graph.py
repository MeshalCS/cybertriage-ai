"""build_graph(): all the wiring lives here. You write this file."""
from langgraph.graph import StateGraph, START, END

from app.nodes import (
    ORIGINAL_INTENT_DESCRIPTIONS,
    REVISED_INTENT_DESCRIPTIONS,
    analyze,
    call_model,
    generate,
    make_classifier_node,
    make_intent_answer,
    review,
)
from app.state import State


def build_graph():
    builder = StateGraph(State)
    builder.add_node("model", call_model)
    builder.add_edge(START, "model")
    builder.add_edge("model", END)
    return builder.compile()


def build_stage02_graph():
    builder = StateGraph(State)
    builder.add_node("analyze", analyze)
    builder.add_node("generate", generate)
    builder.add_node("review", review)
    builder.add_edge(START, "analyze")
    builder.add_edge("analyze", "generate")
    builder.add_edge("generate", "review")
    builder.add_edge("review", END)
    return builder.compile()


def build_stage03_graph(descriptions=None):
    intent_descriptions = descriptions or REVISED_INTENT_DESCRIPTIONS
    builder = StateGraph(State)
    builder.add_node("classify", make_classifier_node(intent_descriptions))
    answer_nodes = {
        "alert_explanation": make_intent_answer(
            "Explain the meaning of the requested alert using only supplied evidence."
        ),
        "severity_analysis": make_intent_answer(
            "Explain severity or priority cautiously and distinguish recorded severity from your assessment."
        ),
        "alert_statistics": make_intent_answer(
            "For this stage there is no data tool; explain that exact statistics need the synthetic dataset."
        ),
        "investigation": make_intent_answer(
            "Organize a cautious investigation plan and clearly separate facts from recommendations."
        ),
        "general": make_intent_answer(
            "Answer general cybersecurity concepts without asserting facts about local alerts."
        ),
    }
    for intent, node in answer_nodes.items():
        builder.add_node(f"answer_{intent}", node)
        builder.add_edge(f"answer_{intent}", END)
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        lambda state: state["intent"],
        {intent: f"answer_{intent}" for intent in answer_nodes},
    )
    return builder.compile()
