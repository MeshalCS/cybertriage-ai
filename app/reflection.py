"""Stage 15: check each answer against the evidence before sending it; retry or abstain if it fails.

``validate`` gathers its own evidence, so it works the same on every path (direct, workflow,
planner): the records of every alert or host the request or answer names, a compact table of all
20 alerts, the top-k policy passages for the request, this turn's tool results, and the writes
executed or decided in this thread. A structured checker then lists every specific claim about
this SOC's alerts, hosts, policies or actions that the evidence does not support. General
security knowledge, refusals and "I don't know" answers pass.

* pass                      -> respond (memory, output guard)
* fail, retries left        -> add_critique -> revise (read-only agent with the critique) -> validate
* fail, no retries left     -> abstain with an honest message

Retries are bounded by ``max_retries`` (config), so the loop always stops.
"""
import json
import re

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.errors import GraphRecursionError
from pydantic import BaseModel, Field

from app.guards import UNTRUSTED_NOTE, sanitize_tool_output
from app.llm import get_model
from app.state import State
from app.tools import load_alert_dataset, read_action_log
from app.write_guard import ALERT_RE, HOST_RE

MAX_RETRIES = 2
ABSTAIN_TEXT = ("I could not verify an answer to this from the alert records and SOC policies, so I will not "
                "guess. Please check it with a Tier 2 analyst.")


class Check(BaseModel):
    supported: bool = Field(description="True if every specific claim about this SOC's alerts, hosts, policies or actions is supported")
    problems: list[str] = Field(default_factory=list, description="Each unsupported or contradicted claim, quoted briefly")


VALIDATOR_PROMPT = (
    "You check a SOC assistant's ANSWER against EVIDENCE (synthetic alert records, the SOC's policy passages, "
    "and actions executed or decided in this conversation). Set supported=false only if the answer states a "
    "specific fact about this SOC's alerts, hosts, policies, deadlines, approvals or actions that the evidence "
    "contradicts, or that the evidence does not contain. General cybersecurity knowledge (definitions, how an "
    "attack or control works), polite wording, refusals, and saying that something is unknown are fine. "
    "Do not require the answer to mention everything in the evidence. List each problem briefly."
    + UNTRUSTED_NOTE
)


def _latest_human_index(messages: list) -> int:
    for index in range(len(messages) - 1, -1, -1):
        if isinstance(messages[index], HumanMessage):
            return index
    return 0


def _alert_table() -> str:
    rows = [f"{a.alert_id} | {a.severity} | {a.status} | {a.hostname} | {a.category} | {a.title}" for a in load_alert_dataset().alerts]
    return "alert_id | severity | status | host | category | title\n" + "\n".join(rows)


def gather_evidence(state: State, request: str, answer: str, thread_id: str | None, k: int) -> str:
    alerts = load_alert_dataset().alerts
    text = f"{request}\n{answer}"
    named_alerts = {m.upper() for m in ALERT_RE.findall(text)}
    named_hosts = {m.upper() for m in HOST_RE.findall(text)}
    records = [a.model_dump() for a in alerts if a.alert_id in named_alerts or a.hostname.upper() in named_hosts]
    parts = [f"All alerts (summary):\n{_alert_table()}"]
    if records:
        parts.append("Full records of the alerts named:\n" + json.dumps(records, indent=1, default=str))
    try:
        from app.rag import retrieve_docs

        passages = retrieve_docs(request, k=k)
        parts.append("Policy passages:\n" + "\n\n".join(f"[{d['source']}] {d['text']}" for d in passages))
    except Exception:  # retrieval unavailable (offline tests): the checker sees the other evidence
        pass
    docs = state.get("retrieved_docs") or []
    if docs:
        parts.append("Passages used by the answer:\n" + "\n\n".join(f"[{d['source']}] {d['text']}" for d in docs))
    messages = state["messages"]
    tool_results = [str(m.content)[:1500] for m in messages[_latest_human_index(messages):] if isinstance(m, ToolMessage)]
    if tool_results:
        parts.append("Tool results this turn:\n" + "\n".join(tool_results))
    actions = [e for e in read_action_log() if thread_id and e.get("thread_id") == thread_id]
    decisions = state.get("approvals") or []
    if actions or decisions:
        parts.append("Actions in this conversation:\nexecuted: " + json.dumps([{k2: e[k2] for k2 in ("tool", "args", "result")} for e in actions], default=str)
                     + "\ndecisions: " + json.dumps([{k2: d.get(k2) for k2 in ("action", "tool_calls", "reasons")} for d in decisions], default=str)[:3000])
    return sanitize_tool_output("\n\n".join(parts))


def make_validate(k: int = 4):
    def validate(state: State, config: RunnableConfig) -> dict:
        messages = state["messages"]
        request = str(messages[_latest_human_index(messages)].content)
        answer = str(messages[-1].content)
        thread_id = (config.get("configurable") or {}).get("thread_id")
        evidence = gather_evidence(state, request, answer, thread_id, k)
        check = get_model().with_structured_output(Check).invoke(
            [SystemMessage(content=VALIDATOR_PROMPT),
             HumanMessage(content=f"REQUEST:\n{request}\n\nEVIDENCE:\n{evidence}\n\nANSWER:\n{answer}")]
        )
        from app.monitor import emit

        emit("validation", passed=check.supported, problems=check.problems[:5], retry_count=state.get("retry_count", 0))
        return {"evaluation_score": 1.0 if check.supported else 0.0, "critique": check.problems}

    return validate


def make_route_after_validate(max_retries: int = MAX_RETRIES):
    def route_after_validate(state: State) -> str:
        if state.get("evaluation_score", 1.0) == 1.0:
            return "respond"
        if state.get("retry_count", 0) < max_retries:
            return "add_critique"
        return "abstain"

    return route_after_validate


route_after_validate = make_route_after_validate()  # the tutorial's function, with MAX_RETRIES = 2


def add_critique(state: State) -> dict:
    from app.monitor import emit

    retry = state.get("retry_count", 0) + 1
    emit("retry", retry_count=retry, problems=(state.get("critique") or [])[:5])
    return {"retry_count": retry}


def make_revise(agent_graph):
    """Retry: a read-only agent rewrites the answer with the critique, using tools to verify claims.

    The critique is kept in its own state field and given to the agent's prompt, so the thread
    history stays clean (the tutorial's alternative to adding it as a HumanMessage)."""

    def revise(state: State) -> dict:
        messages = state["messages"]
        request = str(messages[_latest_human_index(messages)].content)
        prompt = (f"Original request: {request}\n\nYour previous answer:\n{messages[-1].content}\n\n"
                  f"A checker found these unsupported or wrong claims: {state.get('critique')}\n"
                  "Rewrite the answer. Use the tools to verify every specific claim about alerts, hosts and policies, "
                  "remove anything you cannot verify, and say plainly what you could not confirm. Do not perform any write action.")
        try:
            out = agent_graph.invoke({"messages": [HumanMessage(content=prompt)], "role": "viewer"}, {"recursion_limit": 12})
        except GraphRecursionError:
            # Regression (Stage 15 run 1, W02): a revision that exceeds its step budget must not crash the
            # request. Fail validation so the loop retries or abstains.
            from app.monitor import emit

            emit("revise_budget_exhausted")
            return {"messages": [AIMessage(content="I could not verify this answer within the step budget.")],
                    "evaluation_score": 0.0, "critique": ["the revision exceeded its step budget"]}
        final = out["messages"][-1]
        return {"messages": [AIMessage(content=str(final.content) or "(no answer)")]}

    return revise


def abstain(state: State) -> dict:
    from app.monitor import emit

    problems = state.get("critique") or []
    emit("abstain", problems=problems[:5])
    detail = (" Points I could not confirm: " + "; ".join(p[:150] for p in problems[:3]) + ".") if problems else ""
    return {"messages": [AIMessage(content=ABSTAIN_TEXT + detail)]}
