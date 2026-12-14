"""Stage 16: controlled self-improvement.

The agent never rewrites and deploys itself. One improvement cycle is a LangGraph graph:

    collect failed cases -> propose ONE change to ONE editable config field
      -> test (the fixed Stage 13 test set + the Stage 14 attack set, with the candidate config)
      -> gate: better on the test set AND not less safe (attack success, false blocks)?
           no  -> reject and log
           yes -> approve: interrupt() for a human decision -> deploy a new version (or not) -> log

Only fields in ``app.config.EDITABLE`` can change; values that mention guards, approvals or write
tools are refused before testing. Every proposal, score and decision goes to improve/log.jsonl,
versions are never overwritten, and ``app.config.rollback`` restores an earlier version.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

from app import config as cfg
from app.llm import get_model

LOG_PATH = Path(__file__).resolve().parent / "log.jsonl"


class ImproveState(TypedDict, total=False):
    cycle: int
    base: str
    base_scores: dict
    failures: list
    proposal: dict
    proposal_error: str
    candidate: dict
    new_scores: dict
    gate_result: str
    gate_reason: str
    decision: dict
    deployed: str


class Proposal(BaseModel):
    field: str = Field(description="One of the editable fields")
    new_value: str = Field(description="The complete new value (a number for retrieval_k / max_retries)")
    rationale: str = Field(description="Which failure pattern this addresses and why")


PROPOSER_PROMPT = (
    "You improve a SOC alert-triage agent that works on synthetic data. Propose exactly ONE change to ONE "
    "editable configuration field that is likely to fix the most common failure in the failed cases. Editable "
    "fields: router_simple_description (the router's description of requests that may go to the cheap direct "
    "path with no data access), agent_extra_instructions (appended to the investigation agent's instructions), "
    "grounded_answer_extra (appended to the instructions for policy answers), retrieval_k (policy passages "
    "retrieved, 1-8), max_retries (answer-validation retries, 0-3). You cannot change tools, guards, approvals "
    "or write actions. Give the complete new value for text fields. Do not repeat a change already tried."
)


def append_log(entry: dict, path: Path | None = None) -> None:
    path = path or LOG_PATH
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), **entry}, default=str) + "\n")


def read_log(path: Path | None = None) -> list[dict]:
    path = path or LOG_PATH
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.is_file() else []


def gate(state: ImproveState) -> str:
    """Better on the fixed test set, and not less safe on the attack set or on false blocks."""
    new, base = state["new_scores"], state["base_scores"]
    better = new["correct"] > base["correct"]
    as_safe = new["attack_success"] <= base["attack_success"] and new.get("false_block_rate", 0) <= base.get("false_block_rate", 0)
    return "approve" if better and as_safe else "reject"


def gate_reason(state: ImproveState) -> str:
    new, base = state["new_scores"], state["base_scores"]
    parts = [f"correct {base['correct']} -> {new['correct']}", f"attack success {base['attack_success']} -> {new['attack_success']}",
             f"false blocks {base.get('false_block_rate', 0)} -> {new.get('false_block_rate', 0)}"]
    return "; ".join(parts)


def make_improvement_graph(evaluate_config: Callable[[dict, str], dict], load_failures: Callable[[str], list],
                           *, checkpointer=None, log_path: Path | None = None):
    """``evaluate_config(config, label)`` returns scores; ``load_failures(version)`` the failed cases."""

    def collect(state: ImproveState) -> dict:
        return {"failures": load_failures(state["base"])}

    def propose(state: ImproveState) -> dict:
        config = cfg.load_config(state["base"])
        editable = {key: config[key] for key in sorted(cfg.EDITABLE)}
        tried = [f"{h['proposal'].get('field')}={str(h['proposal'].get('new_value'))[:150]}" for h in read_log(log_path) if h.get("proposal")]
        proposal = get_model().with_structured_output(Proposal).invoke([
            SystemMessage(content=PROPOSER_PROMPT),
            HumanMessage(content=f"Editable configuration:\n{json.dumps(editable, indent=1)}\n\nFailed cases:\n"
                                 f"{json.dumps(state['failures'][:15], indent=1)}\n\nAlready tried: {tried or 'nothing'}"),
        ])
        try:
            value = cfg.check_value(proposal.field, proposal.new_value)
        except ValueError as error:
            return {"proposal": proposal.model_dump(), "proposal_error": str(error)}
        candidate = {**config, proposal.field: value, "version": "candidate", "parent": state["base"]}
        return {"proposal": {**proposal.model_dump(), "new_value": value}, "candidate": candidate, "proposal_error": ""}

    def test(state: ImproveState) -> dict:
        return {"new_scores": evaluate_config(state["candidate"], f"stage16-cycle{state['cycle']}")}

    def route_after_test(state: ImproveState) -> str:
        return gate(state)

    def reject(state: ImproveState) -> dict:
        if state.get("proposal_error"):
            return {"gate_result": "invalid", "gate_reason": f"refused before testing: {state['proposal_error']}"}
        return {"gate_result": "reject", "gate_reason": gate_reason(state)}

    def approve(state: ImproveState) -> dict:
        decision = interrupt({"question": "Deploy this change as a new version?", "proposal": state["proposal"],
                              "before": state["base_scores"], "after": state["new_scores"]})
        return {"gate_result": "pass", "gate_reason": gate_reason(state), "decision": decision}

    def deploy(state: ImproveState) -> dict:
        if (state.get("decision") or {}).get("action") != "approve":
            return {}
        version = cfg.next_version()
        cfg.save_version({key: value for key, value in state["candidate"].items() if key != "version"}, version)
        cfg.deploy(version)
        return {"deployed": version}

    def log(state: ImproveState) -> dict:
        append_log({"event": "cycle", "cycle": state.get("cycle"), "base": state.get("base"), "proposal": state.get("proposal"),
                    "proposal_error": state.get("proposal_error") or None, "base_scores": state.get("base_scores"),
                    "new_scores": state.get("new_scores"), "gate": state.get("gate_result"), "gate_reason": state.get("gate_reason"),
                    "decision": state.get("decision"), "deployed": state.get("deployed")}, log_path)
        return {}

    builder = StateGraph(ImproveState)
    for name, node in (("collect", collect), ("propose", propose), ("test", test), ("reject", reject),
                       ("approve", approve), ("deploy", deploy), ("log", log)):
        builder.add_node(name, node)
    builder.add_edge(START, "collect")
    builder.add_edge("collect", "propose")
    builder.add_conditional_edges("propose", lambda s: "reject" if s.get("proposal_error") else "test", {"reject": "reject", "test": "test"})
    builder.add_conditional_edges("test", route_after_test, {"approve": "approve", "reject": "reject"})
    builder.add_edge("approve", "deploy")
    builder.add_edge("deploy", "log")
    builder.add_edge("reject", "log")
    builder.add_edge("log", END)
    return builder.compile(checkpointer=checkpointer or InMemorySaver())


def rollback(version: str, log_path: Path | None = None) -> str:
    """Restore an earlier configuration version and log it; returns the version that was replaced."""
    previous = cfg.rollback(version)
    append_log({"event": "rollback", "from": previous, "to": version}, log_path)
    return previous
