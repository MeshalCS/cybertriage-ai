"""Node functions. Each node returns an update (a dict), not the whole state."""
from langchain_core.messages import AIMessage, SystemMessage

from app.llm import get_model
from app.state import State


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
