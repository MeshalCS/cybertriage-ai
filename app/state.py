"""ONE state class. Add a field when a stage needs it. Never start a new class."""
import operator
from dataclasses import dataclass
from typing import Annotated
from typing_extensions import TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class State(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    analysis: str
    draft: str
    intent: str
    model_usage: Annotated[list[dict], operator.add]
    profile: dict  # Stage 7: the analyst's long-term profile, loaded from the store
    retrieved_docs: list[dict]  # Stage 8: passages returned by the retrieval step
    plan: list[str]  # Stage 9: steps still to do (overwritten by planner and replanner)
    past_steps: Annotated[list[tuple[str, str]], operator.add]  # Stage 9: (step, result), appended


@dataclass
class Context:
    """Who is using the graph. Set by the application at login, never by the model (Stage 7)."""

    user_id: str
