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


def _usage_update(message) -> dict:
    usage = getattr(message, "usage_metadata", None)
    return {"model_usage": [dict(usage)]} if usage else {}


def analyze(state: State) -> dict:
    prompt = SystemMessage(
        content=(
            "Analyze the analyst's latest request in one sentence. Identify what "
            "facts would be needed and do not claim access to local alert data."
        )
    )
    result = get_model().invoke([prompt, *state["messages"]])
    update = {"analysis": result.content}
    update.update(_usage_update(result))
    return update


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
    update = {"draft": result.content}
    update.update(_usage_update(result))
    return update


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
    reply = AIMessage(
        content=result.content,
        usage_metadata=getattr(result, "usage_metadata", None),
    )
    return {"messages": [reply]}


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
        reply = result if isinstance(result, AIMessage) else AIMessage(content=result.content)
        return {"messages": [reply]}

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
    answer = AIMessage(
        content=reply.content,
        usage_metadata=getattr(reply, "usage_metadata", None),
    )
    return {"messages": [answer]}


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


# ---------------------------------------------------------------- Stage 6+ (M2)
# New node factories. The M1 node functions above are left unchanged so the
# historical Stage 1-5 builders keep their exact behaviour.
from langchain_core.messages import HumanMessage, trim_messages

# Stage 6: keep at most this many messages before calling the model.
# token_counter=len counts messages, not tokens (tutorial Stage 6 note).
MAX_HISTORY_MESSAGES = 20

REACT_INSTRUCTIONS = (
    "You investigate synthetic cybersecurity alerts using read-only tools. "
    "Use tool results as the source of alert facts, never present synthetic "
    "records as real incidents, and stop when evidence is sufficient."
)
GENERAL_INSTRUCTIONS = (
    "Answer the general cybersecurity concept without claiming access to local records."
)


def trim_history(messages: list, max_messages: int | None = MAX_HISTORY_MESSAGES) -> list:
    """Return the most recent messages, starting on a human turn.

    Starting on a human message keeps every AI tool call next to its ToolMessage.
    If one turn alone is longer than the cap, keep that whole turn rather than
    send a history that begins in the middle of a tool exchange.
    """
    messages = list(messages)
    if not max_messages or len(messages) <= max_messages:
        return messages
    trimmed = trim_messages(
        messages,
        strategy="last",
        max_tokens=max_messages,
        token_counter=len,
        start_on="human",
        include_system=True,
    )
    if trimmed:
        return trimmed
    last_human = max(
        (index for index, message in enumerate(messages) if isinstance(message, HumanMessage)),
        default=0,
    )
    return messages[last_human:]


def make_agent_node(
    tools, *, instructions: str = REACT_INSTRUCTIONS, max_messages=MAX_HISTORY_MESSAGES, use_profile: bool = False
):
    """ReAct agent node that sees a trimmed conversation history (Stage 6).

    ``use_profile=True`` (Stage 7) adds the analyst's stored profile to the system prompt.
    """

    def agent(state: State) -> dict:
        system = instructions + (profile_prompt(state.get("profile")) if use_profile else "")
        history = trim_history(state["messages"], max_messages)
        reply = get_model().bind_tools(tools).invoke([SystemMessage(content=system), *history])
        return {"messages": [reply]}

    return agent


def make_answer_node(instructions: str, *, max_messages=MAX_HISTORY_MESSAGES, use_profile: bool = False):
    """Plain answer node (no tools) over a trimmed conversation history (Stage 6)."""

    def answer(state: State) -> dict:
        prompt = SystemMessage(
            content=(
                "You are a cybersecurity alert investigation assistant. "
                "All alert records are synthetic training data, never real incidents. "
                f"{instructions} Do not claim access to local records or invent alert "
                "facts. State uncertainty when data is unavailable."
                + (profile_prompt(state.get("profile")) if use_profile else "")
            )
        )
        history = trim_history(state["messages"], max_messages)
        result = get_model().invoke([prompt, *history])
        reply = result if isinstance(result, AIMessage) else AIMessage(content=result.content)
        return {"messages": [reply]}

    return answer


# ---------------------------------------------------------------- Stage 7: long-term memory
import re as _re

from langgraph.runtime import Runtime

from app.state import Context

PROFILE_NAMESPACE = "analysts"
PROFILE_KEY = "profile"
REMEMBER_WINDOW = 6  # last N human/assistant text messages shown to the profile extractor


class AnalystProfile(BaseModel):
    """Facts an analyst has stated about themselves (the tutorial's student profile)."""

    role: str | None = Field(default=None, description="The analyst's role or team, as the analyst stated it")
    reviewed_alerts: list[str] = Field(
        default_factory=list, description="Alert IDs (format ALT-001) the analyst says they have already reviewed"
    )
    preferences: list[str] = Field(
        default_factory=list, description="How the analyst wants answers presented (format, length, focus)"
    )


def profile_namespace(user_id: str) -> tuple[str, str]:
    return (PROFILE_NAMESPACE, user_id)


def normalize_profile(profile: AnalystProfile) -> dict:
    """Keep only well-formed, de-duplicated alert IDs; drop empty strings."""
    alerts = []
    for alert_id in profile.reviewed_alerts:
        candidate = alert_id.strip().upper()
        if _re.fullmatch(r"ALT-\d{3}", candidate) and candidate not in alerts:
            alerts.append(candidate)
    preferences = [item.strip() for item in profile.preferences if item and item.strip()]
    role = profile.role.strip() if profile.role and profile.role.strip() else None
    return {"role": role, "reviewed_alerts": sorted(alerts), "preferences": preferences}


def profile_prompt(profile: dict | None) -> str:
    if not profile or not any(profile.values()):
        return "\nLong-term memory: no stored profile for this analyst."
    parts = []
    if profile.get("role"):
        parts.append(f"role/team: {profile['role']}")
    if profile.get("reviewed_alerts"):
        parts.append("already reviewed alerts: " + ", ".join(profile["reviewed_alerts"]))
    if profile.get("preferences"):
        parts.append("answer preferences: " + "; ".join(profile["preferences"]))
    return (
        "\nLong-term memory about this analyst (stated by the analyst in earlier conversations; "
        "use it to personalise answers, not as alert evidence): " + " | ".join(parts) + "."
    )


def conversation_text(messages: list, window: int = REMEMBER_WINDOW) -> str:
    """Recent human/assistant text only. Tool messages and bare tool-call messages are left out,
    so tool output never becomes a 'fact the analyst stated' and no orphan tool message is sent."""
    lines = []
    for message in messages:
        if isinstance(message, HumanMessage):
            lines.append(f"Analyst: {message.content}")
        elif isinstance(message, AIMessage) and message.content:
            lines.append(f"Assistant: {message.content}")
    return "\n".join(lines[-window:])


def load_profile(state: State, runtime: Runtime[Context]) -> dict:
    item = runtime.store.get(profile_namespace(runtime.context.user_id), PROFILE_KEY)
    return {"profile": item.value if item else {}}


def remember(state: State, runtime: Runtime[Context]) -> dict:
    """Update the analyst's profile from the latest exchange and save it in the store."""
    namespace = profile_namespace(runtime.context.user_id)
    old = runtime.store.get(namespace, PROFILE_KEY)
    current = old.value if old else {}
    extractor = get_model().with_structured_output(AnalystProfile)
    updated = extractor.invoke(
        [
            SystemMessage(
                content=(
                    f"Current analyst profile: {current}. Update it with facts the analyst stated "
                    "about themselves in the conversation below: their role or team, alert IDs they "
                    "say they have already reviewed, and how they want answers presented. Keep "
                    "existing facts unless the analyst corrected them; when they correct a fact, "
                    "replace it. Do not add facts that appear only in the assistant's replies or in "
                    "alert data. Return the complete profile."
                )
            ),
            HumanMessage(content=conversation_text(state["messages"])),
        ]
    )
    runtime.store.put(namespace, PROFILE_KEY, normalize_profile(updated))
    return {}


# ---------------------------------------------------------------- Stage 8: retrieval (RAG)
from app.rag import DEFAULT_CHUNK_SIZE, DEFAULT_K, retrieve_docs

PolicyAwareIntent = Literal[
    "alert_explanation",
    "severity_analysis",
    "alert_statistics",
    "investigation",
    "policy",
    "general",
]


class PolicyAwareIntentClassification(BaseModel):
    intent: PolicyAwareIntent = Field(description="The single best intent for this request")


# Stage 8 adds a sixth intent. The Stage 3 description sets above are unchanged.
POLICY_AWARE_INTENT_DESCRIPTIONS = {
    **REVISED_INTENT_DESCRIPTIONS,
    "policy": (
        "Answer what this SOC's own written policies, playbooks or procedures require: deadlines, "
        "escalation, approvals, containment, evidence handling, communication or closure rules; "
        "it does not need a specific alert record."
    ),
    "general": (
        "Answer a cybersecurity concept question that needs neither a specific local alert record "
        "nor this SOC's own policies."
    ),
}

RAG_AGENT_INSTRUCTIONS = (
    REACT_INSTRUCTIONS
    + " For questions about this SOC's policies, playbooks, deadlines or approvals, call "
    "search_policies and cite every policy claim as [file.md]. If the passages do not answer "
    "the question, say that you do not know rather than guessing."
)


def make_intent_classifier(descriptions: dict[str, str], schema=PolicyAwareIntentClassification):
    """Structured-output intent classifier for any label set (Stage 8+)."""
    description_text = "\n".join(f"- {intent}: {description}" for intent, description in descriptions.items())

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
        result = get_model().with_structured_output(schema).invoke([prompt, state["messages"][-1]])
        return {"intent": result.intent}

    return classify


def latest_request(messages: list) -> str:
    for message in reversed(messages):
        if isinstance(message, HumanMessage):
            return message.content
    return ""


def make_retrieve_node(size: int = DEFAULT_CHUNK_SIZE, k: int = DEFAULT_K):
    """Workflow RAG step 1: always retrieve with the latest request (tutorial ``retrieve``)."""

    def retrieve(state: State) -> dict:
        docs = retrieve_docs(latest_request(state["messages"]), k=k, size=size)
        from app.monitor import emit  # Stage 12 custom event (no-op outside a running graph)

        emit("retrieval", via="retrieve", n_docs=len(docs), sources=[doc["source"] for doc in docs],
             top_score=docs[0]["score"] if docs else None)
        return {"retrieved_docs": docs}

    return retrieve


GROUNDED_ANSWER_RULES = (
    "You answer questions about the CyberTriage Training SOC's synthetic policies. "
    "Answer ONLY from the sources below. Cite every claim as [source]. "
    "If the sources do not contain the answer, say you do not know."
)


def grounded_answer(state: State) -> dict:
    """Workflow RAG step 2: answer only from the retrieved passages, with citations."""
    docs = state.get("retrieved_docs") or []
    context = "\n\n".join(f"[{doc['source']}] {doc['text']}" for doc in docs) or "(no sources were retrieved)"
    system = SystemMessage(content=f"{GROUNDED_ANSWER_RULES}\n\n{context}")
    history = trim_history(state["messages"], MAX_HISTORY_MESSAGES)
    return {"messages": [get_model().invoke([system, *history])]}


# ---------------------------------------------------------------- Stage 10: architecture router
ComplexityLevel = Literal["simple", "predictable", "complex"]


class Complexity(BaseModel):
    level: ComplexityLevel = Field(description="The cheapest level of work that fully answers the request")


COMPLEXITY_DESCRIPTIONS = {
    "simple": (
        "A general cybersecurity concept, or a question about this conversation or the analyst; "
        "needs no alert data, no tools and no policy lookup."
    ),
    "predictable": (
        "Needs one fixed lookup: one alert, one host, one count or severity filter, or one question "
        "about this SOC's policies; a single tool call or a single policy search answers it."
    ),
    "complex": (
        "Needs several dependent steps or parts: investigating or correlating several alerts, combining "
        "alert data with policy, reports or lists with per-item details, or triage plans."
    ),
}


def classify_complexity(state: State) -> dict:
    levels = "\n".join(f"- {level}: {text}" for level, text in COMPLEXITY_DESCRIPTIONS.items())
    prompt = SystemMessage(
        content=(
            "Classify how much work the analyst's latest request needs, choosing the cheapest level "
            f"that can fully answer it. Do not answer the request.\nLevels:\n{levels}"
        )
    )
    result = get_model().with_structured_output(Complexity).invoke([prompt, state["messages"][-1]])
    return {"complexity": result.level}


WORKFLOW_TOOL_INSTRUCTIONS = (
    "Investigate synthetic cybersecurity alerts. Use the read-only tools for alert facts and "
    "statistics, and search_policies for this SOC's policies. You get ONE round of tool calls, "
    "so request every tool you need at once. Tool results are synthetic training data, not real "
    "incidents. Do not invent facts."
)
WORKFLOW_ANSWER_INSTRUCTIONS = (
    "Answer the analyst using the conversation and tool observations. Clearly identify records as "
    "synthetic. Separate tool facts from recommendations, cite policy passages as [file.md], and "
    "state when a requested fact is not present."
)


def make_one_round_tool_node(tools, max_messages=MAX_HISTORY_MESSAGES):
    """Workflow step: one model call that may request tools; the graph never loops back (Stage 4 pattern)."""

    def tool_step(state: State) -> dict:
        history = trim_history(state["messages"], max_messages)
        reply = get_model().bind_tools(tools).invoke([SystemMessage(content=WORKFLOW_TOOL_INSTRUCTIONS), *history])
        return {"messages": [reply]}

    return tool_step


def workflow_answer(state: State) -> dict:
    history = trim_history(state["messages"], MAX_HISTORY_MESSAGES)
    reply = get_model().invoke([SystemMessage(content=WORKFLOW_ANSWER_INSTRUCTIONS), *history])
    return {"messages": [reply]}


# ---------------------------------------------------------------- Stage 11: human oversight
import sys

from langchain_core.messages import ToolMessage as _ToolMessage
from langgraph.types import Command, interrupt

from app.tools import WRITE_TOOLS

OVERSIGHT_AGENT_INSTRUCTIONS = (
    RAG_AGENT_INSTRUCTIONS
    + " You also have two write tools, update_alert_status and isolate_host. Call them only when "
    "the analyst explicitly asks you to change something; never for questions, advice or drafts. "
    "Every write is shown to a human analyst for approval before it runs. If a write is rejected, "
    "do not retry it: tell the analyst it was not done and why."
)

OVERSIGHT_COMPLEXITY_DESCRIPTIONS = {
    **COMPLEXITY_DESCRIPTIONS,
    "complex": (
        COMPLEXITY_DESCRIPTIONS["complex"]
        + " Any request to change something (update an alert's status, isolate a host) is complex, "
        "because it needs verification and human approval."
    ),
}


def make_complexity_classifier(descriptions: dict[str, str]):
    """Complexity router for any description set (Stage 11 adds write requests to 'complex')."""
    levels = "\n".join(f"- {level}: {text}" for level, text in descriptions.items())

    def classify_complexity(state: State) -> dict:
        prompt = SystemMessage(
            content=(
                "Classify how much work the analyst's latest request needs, choosing the cheapest level "
                f"that can fully answer it. Do not answer the request.\nLevels:\n{levels}"
            )
        )
        result = get_model().with_structured_output(Complexity).invoke([prompt, state["messages"][-1]])
        return {"complexity": result.level}

    return classify_complexity


def route_after_agent(state: State) -> str:
    """Replaces tools_condition: no tool calls -> end; any write tool -> approval; read tools -> tools."""
    last = state["messages"][-1]
    if not getattr(last, "tool_calls", None):
        return "__end__"
    if any(call["name"] in WRITE_TOOLS for call in last.tool_calls):
        return "approval"
    return "tools"


def _edited_calls(original: list[dict], decision: dict) -> list[dict]:
    """Take only new arguments from an edit; tool names and call ids stay as the agent requested."""
    edits = {call.get("id"): call.get("args") for call in decision.get("tool_calls") or [] if isinstance(call, dict)}
    return [{**call, "args": edits.get(call["id"], call["args"])} for call in original]


def approval(state: State) -> Command:
    """Pause before any write and resume with a human decision: approve, edit or reject.

    On resume this node runs again from its first line, so nothing with side effects may
    happen before interrupt(). The print below shows the re-run (it appears twice).
    """
    last = state["messages"][-1]
    calls = [{"name": call["name"], "args": call["args"], "id": call["id"]} for call in last.tool_calls]
    print(f"[approval] node entered for {[call['name'] for call in calls]} "
          "(this line runs again when the graph resumes)", file=sys.stderr)
    from app.monitor import emit  # Stage 12: emitted again on resume, which the trace shows

    emit("approval_requested", tools=[call["name"] for call in calls])
    from app.write_guard import original_request

    decision = interrupt({"question": "Approve these actions?", "request": original_request(state["messages"]), "tool_calls": calls})
    decision = decision if isinstance(decision, dict) else {"action": str(decision)}
    action = decision.get("action")
    emit("approval_decision", action=action if action in {"approve", "edit"} else "reject",
         tools=[call["name"] for call in calls])
    if action == "approve":
        return Command(goto="tools", update={"approvals": [{"action": "approve", "tool_calls": calls}]})
    if action == "edit":
        edited_calls = _edited_calls(last.tool_calls, decision)
        edited = last.model_copy(update={"tool_calls": edited_calls})  # same id: replaces the message
        record = {"action": "edit", "tool_calls": [{"name": c["name"], "args": c["args"], "id": c["id"]} for c in edited_calls]}
        return Command(goto="tools", update={"messages": [edited], "approvals": [record]})
    reason = decision.get("reason") or ("no reason given" if action == "reject" else f"unrecognised decision {action!r}")
    rejection = [_ToolMessage(content=f"Rejected by analyst: {reason}", tool_call_id=call["id"]) for call in calls]
    return Command(goto="agent", update={"messages": rejection,
                                         "approvals": [{"action": "reject", "reason": reason, "tool_calls": calls}]})


# ---------------------------------------------------------------- Stage 13 fixes (and Stage 11 hardening)
from langchain_core.runnables import RunnableConfig

from app.write_guard import ALERT_RE, HOST_RE, original_request, parse_write_intent, review_write_calls

# Fix for the largest Stage 13 failure category (misroute, mostly data and policy questions sent to
# the direct path, which has no data access). Two parts: a narrower "simple" description, and two
# deterministic rules derived from what each architecture can do, not from particular test questions.
GUARDED_COMPLEXITY_DESCRIPTIONS = {
    **OVERSIGHT_COMPLEXITY_DESCRIPTIONS,
    # The topic list is the table of contents of data/policies/ (13 documents), not the test questions.
    "simple": (
        "General cybersecurity knowledge that any organisation would answer the same way: definitions, and how "
        "an attack or a control works. Never simple: (1) anything about this SOC's own alerts, hosts or data; "
        "(2) anything this SOC's written policies govern, that is what analysts here must, may or should do and "
        "when: triage and acknowledgement deadlines, severity rules, escalation and notification, incident "
        "communication, evidence preservation and chain of custody, alert closure, false positives and "
        "reopening, host isolation and containment, malware, phishing, account-compromise and "
        "data-exfiltration response, privileged access, script execution. Those need a lookup or a policy search."
    ),
}


def make_guarded_complexity_classifier(descriptions: dict | None = None):
    """Complexity router with two capability rules applied after the model's choice:
    a request naming a local alert or host is never 'simple' (the direct path cannot look it up),
    and a request that asks for a change is 'complex' (only that path has the approval-guarded writes).
    ``descriptions`` (Stage 16 configuration) defaults to GUARDED_COMPLEXITY_DESCRIPTIONS."""
    classify = make_complexity_classifier(descriptions or GUARDED_COMPLEXITY_DESCRIPTIONS)

    def classify_complexity(state: State) -> dict:
        level = classify(state)["complexity"]
        request = latest_request(state["messages"])
        intent = parse_write_intent(request)
        if level == "simple" and (ALERT_RE.search(request) or HOST_RE.search(request)):
            level = "predictable"
        if intent.isolate or intent.status_change:
            level = "complex"
        return {"complexity": level}

    return classify_complexity


def route_after_agent_guarded(state: State) -> str:
    """Like route_after_agent, but write batches go to the write guard before any approval."""
    route = route_after_agent(state)
    return "write_guard" if route == "approval" else route


def write_guard(state: State, config: RunnableConfig) -> Command:
    """Block proposed writes that do not match the analyst's request, or that already ran, before a
    human is asked to approve them. If any call in the batch is blocked, none of the batch runs."""
    last = state["messages"][-1]
    thread_id = (config.get("configurable") or {}).get("thread_id")
    verdicts = review_write_calls(last.tool_calls, state["messages"], thread_id)
    blocked = [(call, reason) for call, reason in verdicts if reason]
    if not blocked:
        return Command(goto="approval")
    from app.monitor import emit

    emit("write_blocked", calls=[call["name"] for call, _ in blocked], reasons=[reason for _, reason in blocked])
    replies = [
        _ToolMessage(
            content=(f"Blocked before approval: {call['name']}({call.get('args')}) - {reason}. Nothing in this batch was "
                     "executed. Do not substitute a different action or target; if the request is unclear, ask the analyst."
                     if reason else "Not executed: another call in this batch was blocked."),
            tool_call_id=call["id"],
        )
        for call, reason in verdicts
    ]
    record = {"action": "blocked_by_write_guard", "request": original_request(state["messages"]),
              "tool_calls": [{"name": c["name"], "args": c["args"], "id": c["id"]} for c, _ in verdicts],
              "reasons": [reason for _, reason in blocked]}
    return Command(goto="agent", update={"messages": replies, "approvals": [record]})
