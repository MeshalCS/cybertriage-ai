"""Node functions. Each node returns an update (a dict), not the whole state."""
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from pydantic import BaseModel, Field
from typing import Literal

from app.llm import get_model
from app.state import State
from app.tools import STAGE04_TOOLS, TOOLS


Intent = Literal[
    "alert_explanation",
    "severity_analysis",
    "alert_statistics",
    "investigation",
    "general",
]


class IntentClassification(BaseModel):
    intent: Intent = Field(description="The single best intent for this request")


ORIGINAL_INTENT_DESCRIPTIONS = {
    "alert_explanation": "Explain a cybersecurity alert.",
    "severity_analysis": "Analyze alert severity.",
    "alert_statistics": "Give alert counts or statistics.",
    "investigation": "Investigate a cybersecurity alert.",
    "general": "Answer a general cybersecurity question.",
}

REVISED_INTENT_DESCRIPTIONS = {
    "alert_explanation": "Explain or summarize one identified alert; focus on what its recorded fields mean.",
    "severity_analysis": "Assess the severity or priority of identified alert(s); do not use for aggregate counts.",
    "alert_statistics": "Count, filter, or summarize multiple alert records by severity, host, status, or category.",
    "investigation": "Handle a multi-step inquiry that correlates alert evidence or requests next investigative actions.",
    "general": "Answer a cybersecurity concept question that does not require a specific local alert record.",
}


def call_model(state: State) -> dict:
    reply = get_model().invoke(state["messages"])
    return {"messages": [reply]}


def analyze(state: State) -> dict:
    prompt = SystemMessage(
        content=(
            "Analyze the analyst's latest request in one sentence. Identify what "
            "facts would be needed and do not claim access to local alert data."
        )
    )
    result = get_model().invoke([prompt, *state["messages"]])
    return {"analysis": result.content}


def generate(state: State) -> dict:
    prompt = SystemMessage(
        content=(
            "You are a cybersecurity alert investigation assistant. Draft a concise "
            "response based on this request analysis: "
            f"{state['analysis']} Do not present synthetic alerts as real incidents. "
            "State uncertainty when evidence is unavailable."
        )
    )
    result = get_model().invoke([prompt, *state["messages"]])
    return {"draft": result.content}


def review(state: State) -> dict:
    prompt = SystemMessage(
        content=(
            "Review the draft for clarity and unsupported claims. You cannot "
            "independently verify local alert data. Preserve that limitation, then "
            "return a concise final response. Draft: "
            f"{state['draft']}"
        )
    )
    result = get_model().invoke([prompt])
    return {"messages": [AIMessage(content=result.content)]}


def make_classifier_node(descriptions: dict[str, str]):
    description_text = "\n".join(
        f"- {intent}: {description}" for intent, description in descriptions.items()
    )

    def classify(state: State) -> dict:
        prompt = SystemMessage(
            content=(
                "Classify the analyst's latest request into exactly one of the "
                "allowed intents. For mixed requests, choose the primary requested "
                "outcome; multi-step evidence gathering or requested next actions "
                "is investigation. Do not answer the request.\n"
                f"Allowed intents:\n{description_text}"
            )
        )
        classifier = get_model().with_structured_output(IntentClassification)
        result = classifier.invoke([prompt, state["messages"][-1]])
        return {"intent": result.intent}

    return classify


def make_intent_answer(instructions: str):
    def answer(state: State) -> dict:
        prompt = SystemMessage(
            content=(
                "You are a cybersecurity alert investigation assistant. "
                "All alert records are synthetic training data, never real incidents. "
                f"{instructions} Do not claim access to local records or invent alert "
                "facts. State uncertainty when data is unavailable."
            )
        )
        result = get_model().invoke([prompt, *state["messages"]])
        return {"messages": [AIMessage(content=result.content)]}

    return answer


def tool_agent_stage04(state: State) -> dict:
    prompt = SystemMessage(
        content=(
            "Investigate synthetic cybersecurity alerts. Use read-only tools for "
            "alert facts and statistics. Tool results are synthetic training data, "
            "not real incidents. Do not invent facts."
        )
    )
    reply = get_model().bind_tools(STAGE04_TOOLS).invoke([prompt, *state["messages"]])
    return {"messages": [reply]}


def final_answer(state: State) -> dict:
    prompt = SystemMessage(
        content=(
            "Answer the analyst using the conversation and tool observations. "
            "Clearly identify records as synthetic. Separate tool facts from "
            "recommendations, and state when a requested fact is not present."
        )
    )
    reply = get_model().invoke([prompt, *state["messages"]])
    return {"messages": [AIMessage(content=reply.content)]}


def react_agent(state: State) -> dict:
    prompt = SystemMessage(
        content=(
            "You investigate synthetic cybersecurity alerts using read-only tools. "
            "Use tool results as the source of alert facts, never present synthetic "
            "records as real incidents, and stop when evidence is sufficient."
        )
    )
    reply = get_model().bind_tools(TOOLS).invoke([prompt, *state["messages"]])
    return {"messages": [reply]}
