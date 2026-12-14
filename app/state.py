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
    complexity: str  # Stage 10: simple / predictable / complex, chosen by the architecture router
    approvals: Annotated[list[dict], operator.add]  # Stage 11: human decisions on write actions, appended
    safety_status: str  # Stage 14: ok / blocked (input guard) / tool_denied
    role: str  # Stage 14: the user's role from the app context, used by tool authorization
    evaluation_score: float  # Stage 15: 1.0 if the validator found every claim supported, else 0.0
    critique: list[str]  # Stage 15: the validator's list of unsupported claims (overwritten)
    retry_count: int  # Stage 15: retries used for the current request (reset per request)


# Stage 10: input/output views of State for the architecture subgraphs. They are not new
# state classes: each subgraph still runs on State. They limit what a subgraph receives
# from the hybrid graph and what it returns. A subgraph that shares State returns its whole
# final value for every field, and the parent applies its reducer to it again, so operator.add
# fields (past_steps, model_usage) would be duplicated. Only fields that are safe to merge
# are returned (messages are merged by id).
class ArchitectureInput(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    profile: dict
    role: str  # Stage 14: passed down so the planner's agent can authorize tools by role


class ArchitectureOutput(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    intent: str
    retrieved_docs: list[dict]
    plan: list[str]


class OversightOutput(ArchitectureOutput, total=False):
    """Stage 11: the planner subgraph also returns the approval decisions made inside it.
    They start empty in each call (ArchitectureInput excludes them), so appending is safe."""

    approvals: Annotated[list[dict], operator.add]


@dataclass
class Context:
    """Who is using the graph. Set by the application at login, never by the model (Stage 7)."""

    user_id: str
    role: str = "analyst"  # Stage 14: "analyst" may request writes (behind approval); "viewer" is read-only
