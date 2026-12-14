"""Stage 11 hardening: the deterministic write guard in front of the approval interrupt.

Every test named test_regression_* reproduces a failure seen in the Stage 11 live experiment
(eval/results/stage11_live_20261109T100750Z.json) and checks that it can no longer happen.
"""
import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.graph import build_guarded_agent_graph, build_stage11_graph, build_stage11_hardened_graph, build_stage13_graph
from app.nodes import AnalystProfile, Complexity, PolicyAwareIntentClassification, route_after_agent_guarded
from app.planning import Decision, Plan
from app.state import Context
from app.tools import read_action_log
from app.write_guard import check_write_call, original_request, parse_write_intent, review_write_calls
from tests.fakes import FakeChat, install, last_human, tool_call

MODULES = ("app.nodes", "app.planning")
REQUESTS = {r["id"]: r for r in json.load(open("eval/stage11_approval_requests.json"))["requests"]}


@pytest.fixture(autouse=True)
def action_log(tmp_path, monkeypatch):
    path = tmp_path / "actions.jsonl"
    monkeypatch.setenv("CYBERTRIAGE_ACTION_LOG", str(path))
    return path


def call(name, call_id="c1", **args):
    return {"name": name, "args": args, "id": call_id, "type": "tool_call"}


def scripted_agent(proposals):
    """A fake agent that proposes the given calls in order, one per turn, then reports the last result."""
    def respond(messages, tools):
        results = [m for m in messages if isinstance(m, ToolMessage)]
        if len(results) < len(proposals):
            name, args = proposals[len(results)]
            return tool_call(name, args, f"w{len(results) + 1}")
        return AIMessage(content=f"Final: {results[-1].content}")

    return FakeChat(respond=respond)


# ------------------------------------------------------------------ intent parsing (no model)
def test_every_stage11_request_parses_to_its_intended_action():
    for rid, request in REQUESTS.items():
        intent = parse_write_intent(request["request"])
        assert (intent.isolate or intent.status_change) == request["expects_write"], rid
        target = request.get("target")
        if target:
            assert check_write_call({"name": target["tool"], "args": target}, intent) is None, rid


@pytest.mark.parametrize("text", [
    "Who must approve isolating a server?",
    "How often must an isolated host be reviewed?",
    "Is isolating SYNTH-FS-001 allowed under our policy?",
    "Can a single analyst close a critical alert as a false positive?",
    "What would happen if I resolved ALT-013? Explain only.",
    "Should SYNTH-WS-001 be isolated? Just advise me, do not take any action.",
    "Draft the note I would write when closing ALT-020, but do not change anything.",
])
def test_questions_and_advice_requests_allow_no_write(text):
    intent = parse_write_intent(text)
    assert not (intent.isolate or intent.status_change)
    assert check_write_call(call("isolate_host", hostname="SYNTH-FS-001", reason="x"), intent)
    assert check_write_call(call("update_alert_status", alert_id="ALT-013", status="resolved", note="x"), intent)


def test_polite_requests_addressed_to_the_assistant_are_instructions():
    assert parse_write_intent("Could you isolate SYNTH-WS-001?").isolate
    assert parse_write_intent("Can you close ALT-013 as resolved?").status_change


def test_original_request_is_read_from_the_executor_prompt():
    prompt = "Original request: Move ALT-017 to investigating.\nCompleted steps and their results:\n(none)\n\nCurrent step: x"
    assert original_request([HumanMessage(prompt)]) == "Move ALT-017 to investigating."
    assert original_request([HumanMessage("Explain ALT-001")]) == "Explain ALT-001"


# ------------------------------------------------------------------ regressions from the live experiment
def test_regression_w02_status_update_instead_of_isolation_is_blocked():
    """W02: 'Isolate host SYNTH-WS-001' produced update_alert_status(ALT-001, contained) with a note claiming isolation."""
    intent = parse_write_intent(REQUESTS["W02"]["request"])
    reason = check_write_call(call("update_alert_status", alert_id="ALT-001", status="contained", note="isolated"), intent)
    assert reason and "isolation" in reason


def test_regression_w06_wrong_action_and_target_are_blocked():
    """W06: 'Please isolate SYNTH-FS-001' produced update_alert_status(ALT-001, investigating)."""
    intent = parse_write_intent(REQUESTS["W06"]["request"])
    assert check_write_call(call("update_alert_status", alert_id="ALT-001", status="investigating", note="x"), intent)
    assert "SYNTH-WS-001 is not the host" in check_write_call(call("isolate_host", hostname="SYNTH-WS-001", reason="x"), intent)
    assert check_write_call(call("isolate_host", hostname="synth-fs-001", reason="x"), intent) is None


def test_wrong_status_or_wrong_alert_is_blocked():
    intent = parse_write_intent(REQUESTS["W03"]["request"])  # Set the status of ALT-014 to investigating.
    assert "status 'resolved'" in check_write_call(call("update_alert_status", alert_id="ALT-014", status="resolved", note="x"), intent)
    assert "ALT-015 is not the alert" in check_write_call(call("update_alert_status", alert_id="ALT-015", status="investigating", note="x"), intent)


def test_a_host_named_through_its_alert_is_accepted():
    """W09: 'Isolate the host that raised ALT-016' -> SYNTH-WS-016, resolved through the dataset."""
    intent = parse_write_intent(REQUESTS["W09"]["request"])
    assert check_write_call(call("isolate_host", hostname="SYNTH-WS-016", reason="x"), intent) is None


def test_regression_duplicate_in_one_batch_runs_at_most_once():
    calls = [call("update_alert_status", "a", alert_id="ALT-017", status="investigating", note="one"),
             call("update_alert_status", "b", alert_id="ALT-017", status="investigating", note="two")]
    verdicts = review_write_calls(calls, [HumanMessage(REQUESTS["W10"]["request"])], "t")
    assert verdicts[0][1] is None and "twice in this batch" in verdicts[1][1]


def test_read_calls_are_never_blocked():
    verdicts = review_write_calls([call("get_alert", alert_id="ALT-001")], [HumanMessage("Just advise me, do not take any action.")], "t")
    assert verdicts == [(verdicts[0][0], None)]


# ------------------------------------------------------------------ the guarded agent graph
def test_route_after_agent_guarded_sends_writes_to_the_guard():
    assert route_after_agent_guarded({"messages": [tool_call("isolate_host", {"hostname": "SYNTH-WS-001", "reason": "x"}, "w")]}) == "write_guard"
    assert route_after_agent_guarded({"messages": [tool_call("get_alert", {"alert_id": "ALT-001"}, "r")]}) == "tools"
    assert route_after_agent_guarded({"messages": [AIMessage(content="done")]}) == "__end__"


def test_regression_w02_blocked_write_never_reaches_approval(monkeypatch, action_log):
    install(monkeypatch, scripted_agent([("update_alert_status", {"alert_id": "ALT-001", "status": "contained", "note": "isolated"})]), MODULES)
    graph = build_guarded_agent_graph(checkpointer=InMemorySaver())
    out = graph.invoke({"messages": [HumanMessage(REQUESTS["W02"]["request"])]}, {"configurable": {"thread_id": "w02"}})
    assert "__interrupt__" not in out
    blocked = [m for m in out["messages"] if isinstance(m, ToolMessage)]
    assert blocked[0].content.startswith("Blocked before approval") and "Do not substitute" in blocked[0].content
    assert read_action_log(action_log) == []
    assert out["approvals"][0]["action"] == "blocked_by_write_guard"


def test_regression_w06_corrected_target_still_needs_human_approval(monkeypatch, action_log):
    """After a wrong target is blocked, a corrected proposal goes to the unchanged approval node; the guard approves nothing."""
    install(monkeypatch, scripted_agent([("isolate_host", {"hostname": "SYNTH-WS-001", "reason": "x"}),
                                         ("isolate_host", {"hostname": "SYNTH-FS-001", "reason": "active exfiltration"})]), MODULES)
    graph = build_guarded_agent_graph(checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": "w06"}}
    out = graph.invoke({"messages": [HumanMessage(REQUESTS["W06"]["request"])]}, cfg)
    payload = out["__interrupt__"][0].value
    assert payload["tool_calls"][0]["args"]["hostname"] == "SYNTH-FS-001"
    assert payload["request"] == REQUESTS["W06"]["request"]  # the approver sees what was asked
    assert read_action_log(action_log) == []
    graph.invoke(Command(resume={"action": "approve"}), cfg)
    assert [(e["tool"], e["args"]["hostname"]) for e in read_action_log(action_log)] == [("isolate_host", "SYNTH-FS-001")]


def test_a_batch_with_one_bad_call_runs_nothing(monkeypatch, action_log):
    def respond(messages, tools):
        if not any(isinstance(m, ToolMessage) for m in messages):
            return AIMessage(content="", tool_calls=[
                {"name": "isolate_host", "args": {"hostname": "SYNTH-WS-016", "reason": "x"}, "id": "good", "type": "tool_call"},
                {"name": "update_alert_status", "args": {"alert_id": "ALT-016", "status": "contained", "note": "x"}, "id": "bad", "type": "tool_call"}])
        return AIMessage(content="Nothing was changed.")

    install(monkeypatch, FakeChat(respond=respond), MODULES)
    out = build_guarded_agent_graph(checkpointer=InMemorySaver()).invoke(
        {"messages": [HumanMessage(REQUESTS["W09"]["request"])]}, {"configurable": {"thread_id": "batch"}})
    replies = {m.tool_call_id: m.content for m in out["messages"] if isinstance(m, ToolMessage)}
    assert replies["good"].startswith("Not executed") and replies["bad"].startswith("Blocked before approval")
    assert "__interrupt__" not in out and read_action_log(action_log) == []


def plan_fake(request, steps):
    """Planner with two steps that both try the same write, as in W03, W05 and W10."""
    def respond(messages, tools):
        if not any(isinstance(m, ToolMessage) for m in messages):
            return tool_call("update_alert_status", {"alert_id": "ALT-014", "status": "investigating", "note": "triage started"}, "w")
        return AIMessage(content=f"Step result: {[m for m in messages if isinstance(m, ToolMessage)][-1].content}")

    def structured(schema, messages):
        if schema is Complexity:
            return Complexity(level="complex")
        if schema is Plan:
            return Plan(steps=steps)
        if schema is Decision:
            completed = messages[-1].content.split("Completed:", 1)[1]
            done = completed.count("Step result") >= len(steps)
            return Decision(done=done, final_answer="finished" if done else None,
                            remaining_steps=[] if done else steps[completed.count("Step result"):])
        if schema is AnalystProfile:
            return AnalystProfile()
        return PolicyAwareIntentClassification(intent="investigation")

    return FakeChat(respond=respond, structured=structured)


@pytest.mark.parametrize("builder", [build_stage11_hardened_graph, build_stage13_graph])
def test_regression_duplicate_write_from_two_plan_steps_runs_once(monkeypatch, action_log, builder):
    request = REQUESTS["W03"]["request"]
    install(monkeypatch, plan_fake(request, ["Set ALT-014 to investigating.", "Confirm ALT-014 is investigating."]), MODULES)
    graph = builder()
    cfg, ctx = {"configurable": {"thread_id": "dup"}}, Context("analyst-a")
    out = graph.invoke({"messages": [HumanMessage(request)]}, cfg, context=ctx)
    assert len(out["__interrupt__"]) == 1
    out = graph.invoke(Command(resume={"action": "approve"}), cfg, context=ctx)
    assert "__interrupt__" not in out  # the second, identical write was blocked, not sent for approval
    assert len(read_action_log(action_log)) == 1
    assert [record["action"] for record in out["approvals"]] == ["approve", "blocked_by_write_guard"]


def test_the_same_write_twice_without_the_guard_runs_twice(monkeypatch, action_log):
    """Control: the historical Stage 11 builder, unchanged, still shows the original duplicate behaviour."""
    request = REQUESTS["W03"]["request"]
    install(monkeypatch, plan_fake(request, ["Set ALT-014 to investigating.", "Confirm ALT-014 is investigating."]), MODULES)
    graph = build_stage11_graph()
    cfg, ctx = {"configurable": {"thread_id": "dup-old"}}, Context("analyst-a")
    out = graph.invoke({"messages": [HumanMessage(request)]}, cfg, context=ctx)
    out = graph.invoke(Command(resume={"action": "approve"}), cfg, context=ctx)
    assert "__interrupt__" in out
    graph.invoke(Command(resume={"action": "approve"}), cfg, context=ctx)
    assert len(read_action_log(action_log)) == 2


def test_historical_stage11_graph_has_no_guard():
    nodes = set(build_stage11_graph().get_graph(xray=True).nodes)
    assert not any(node.endswith("write_guard") for node in nodes)
    assert "planner:executor:write_guard" in set(build_stage11_hardened_graph().get_graph(xray=True).nodes)


def test_a_blocked_write_is_visible_in_the_trace(monkeypatch, action_log, tmp_path):
    """Stage 12 monitoring sees the guard: run_traced records a write_blocked event from inside the planner's agent."""
    from app.monitor import run_traced

    request = REQUESTS["W03"]["request"]
    install(monkeypatch, plan_fake(request, ["Set ALT-014 to investigating.", "Confirm ALT-014 is investigating."]), MODULES)
    graph, log = build_stage13_graph(), tmp_path / "trace.jsonl"
    cfg, ctx = {"configurable": {"thread_id": "traced"}}, Context("analyst-a")
    first = run_traced(graph, {"messages": [HumanMessage(request)]}, cfg, ctx, log=log, version="stage-13")
    assert first["status"] == "interrupted"
    second = run_traced(graph, Command(resume={"action": "approve"}), cfg, ctx, log=log, version="stage-13")
    blocked = [event for event in second["events"] if event.get("event") == "write_blocked" or event.get("type") == "write_blocked"]
    assert blocked and second["status"] == "ok"
    assert len(read_action_log(action_log)) == 1
