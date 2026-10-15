"""build_graph(): all the wiring lives here. You write this file."""
from langchain_core.messages import AIMessage
from langgraph.errors import GraphRecursionError
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition

from app.llm import get_model
from app.nodes import (
    ORIGINAL_INTENT_DESCRIPTIONS,
    REVISED_INTENT_DESCRIPTIONS,
    analyze,
    call_model,
    generate,
    make_classifier_node,
    make_intent_answer,
    review,
    final_answer,
    react_agent,
    tool_agent_stage04,
)
from app.state import State
from app.tools import STAGE04_TOOLS, TOOLS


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


def build_stage03_classifier_graph(descriptions=None):
    """Build the Stage 3 classifier-only graph used for routing evaluation."""
    intent_descriptions = descriptions or REVISED_INTENT_DESCRIPTIONS
    builder = StateGraph(State)
    builder.add_node("classify", make_classifier_node(intent_descriptions))
    builder.add_edge(START, "classify")
    builder.add_edge("classify", END)
    return builder.compile()


def _stage04_route(state: State) -> str:
    return "tools" if tools_condition(state) == "tools" else "final_answer"


def build_stage04_graph(descriptions=None):
    intent_descriptions = descriptions or REVISED_INTENT_DESCRIPTIONS
    builder = StateGraph(State)
    builder.add_node("classify", make_classifier_node(intent_descriptions))
    builder.add_node("tool_agent", tool_agent_stage04)
    builder.add_node("tools", ToolNode(STAGE04_TOOLS))
    builder.add_node("final_answer", final_answer)
    builder.add_node(
        "answer_general",
        make_intent_answer(
            "Answer the general cybersecurity concept without claiming access to local records."
        ),
    )
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        lambda state: state["intent"],
        {
            "alert_explanation": "tool_agent",
            "severity_analysis": "tool_agent",
            "alert_statistics": "tool_agent",
            "investigation": "tool_agent",
            "general": "answer_general",
        },
    )
    builder.add_conditional_edges(
        "tool_agent", _stage04_route, {"tools": "tools", "final_answer": "final_answer"}
    )
    builder.add_edge("tools", "final_answer")
    builder.add_edge("final_answer", END)
    builder.add_edge("answer_general", END)
    return builder.compile()


def build_stage05_graph(descriptions=None):
    intent_descriptions = descriptions or REVISED_INTENT_DESCRIPTIONS
    builder = StateGraph(State)
    builder.add_node("classify", make_classifier_node(intent_descriptions))
    builder.add_node("agent", react_agent)
    builder.add_node("tools", ToolNode(TOOLS))
    builder.add_node(
        "answer_general",
        make_intent_answer(
            "Answer the general cybersecurity concept without claiming access to local records."
        ),
    )
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        lambda state: state["intent"],
        {
            "alert_explanation": "agent",
            "severity_analysis": "agent",
            "alert_statistics": "agent",
            "investigation": "agent",
            "general": "answer_general",
        },
    )
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    builder.add_edge("answer_general", END)
    return builder.compile()


def invoke_stage05(inputs: dict, recursion_limit: int = 12) -> dict:
    """Run the handwritten ReAct graph and return a clear bounded-loop failure."""
    try:
        return build_stage05_graph().invoke(inputs, {"recursion_limit": recursion_limit})
    except GraphRecursionError:
        return {
            "messages": [
                AIMessage(
                    content=(
                        "I could not complete this investigation within the configured "
                        "step budget. No conclusion should be inferred from this incomplete run."
                    )
                )
            ],
            "error": "recursion_limit",
        }


def build_prebuilt_agent(model=None):
    """Build LangChain's prebuilt agent for architecture comparison only."""
    from langchain.agents import create_agent

    configured_model = model if model is not None else get_model()
    return create_agent(
        configured_model,
        tools=TOOLS,
        system_prompt=(
            "Investigate synthetic cybersecurity alerts using read-only tools. "
            "Never present synthetic records as real incidents."
        ),
    )
