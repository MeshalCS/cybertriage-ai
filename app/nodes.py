"""Node functions. Each node returns an update (a dict), not the whole state."""
from app.llm import get_model
from app.state import State


def call_model(state: State) -> dict:
    reply = get_model().invoke(state["messages"])
    return {"messages": [reply]}
