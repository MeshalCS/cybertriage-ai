import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command

from app.graph import build_stage03_graph, build_stage12_graph
from app.monitor import TraceCollector, emit, hash_user, run_traced
from app.state import Context
from eval.summary import format_summary, percentile, summarize
from tests.fakes import FakeChat, install
from tests.test_stage10 import hybrid_fake
from tests.test_stage11 import MODULES, WRITE_REQUEST, oversight_fake


@pytest.fixture(autouse=True)
def action_log(tmp_path, monkeypatch):
    monkeypatch.setenv("CYBERTRIAGE_ACTION_LOG", str(tmp_path / "actions.jsonl"))


def priced(fake):
    fake.fake_model_name = "gpt-4.1-mini-fake"  # matches the price table, so cost is computed
    return fake


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_trace_written(monkeypatch, tmp_path):
    """The tutorial's Stage 12 test."""
    install(monkeypatch, priced(hybrid_fake("simple")), MODULES)
    graph = build_stage12_graph()
    run = run_traced(graph, {"messages": [HumanMessage("What is SE 444?")]}, {"configurable": {"thread_id": "m1"}},
                     Context(user_id="u1"), log=tmp_path / "t.jsonl")
    assert run["status"] == "ok" and run["nodes"] and run["latency_s"] > 0
    assert len(lines(tmp_path / "t.jsonl")) == 1


def test_trace_counts_every_model_call_including_structured_ones(monkeypatch, tmp_path):
    install(monkeypatch, priced(hybrid_fake("simple")), MODULES)
    run = run_traced(build_stage12_graph(), {"messages": [HumanMessage("What is phishing?")]},
                     {"configurable": {"thread_id": "m2"}}, Context("u1"), log=tmp_path / "t.jsonl")
    nodes = [call["node"] for call in run["llm_calls"]]
    assert "classify_complexity" in nodes and "remember" in nodes and "direct_answer/direct_answer" in nodes
    assert run["usage_complete"] and run["tokens_in"] == sum(call["input_tokens"] for call in run["llm_calls"])
    assert run["cost_usd"] > 0
    assert run["complexity"] == "simple" and run["answer"] == "answer (simple)"
    assert "direct_answer/direct_answer" in run["node_timings"] and "direct_answer" in run["node_timings"]


def test_retrieval_events_are_recorded(monkeypatch, tmp_path, offline_rag):
    install(monkeypatch, hybrid_fake("predictable", intent="policy"), MODULES)
    run = run_traced(build_stage12_graph(), {"messages": [HumanMessage("Who approves isolating a server?")]},
                     {"configurable": {"thread_id": "m3"}}, Context("u1"), log=tmp_path / "t.jsonl")
    retrieval = [event for event in run["events"] if event["event"] == "retrieval"]
    assert retrieval and retrieval[0]["via"] == "retrieve" and retrieval[0]["n_docs"] == 4
    assert retrieval[0]["where"] == "workflow"


def test_interrupted_and_resumed_runs_are_both_logged(monkeypatch, tmp_path):
    install(monkeypatch, oversight_fake(), MODULES)
    graph, log = build_stage12_graph(), tmp_path / "t.jsonl"
    cfg, ctx = {"configurable": {"thread_id": "m4"}}, Context("u1")
    paused = run_traced(graph, {"messages": [HumanMessage(WRITE_REQUEST)]}, cfg, ctx, log=log, recursion_limit=60)
    assert paused["status"] == "interrupted" and paused["interrupt"][0]["tool_calls"][0]["name"] == "update_alert_status"
    assert any(event["event"] == "approval_requested" for event in paused["events"])
    assert any(event["event"] == "plan_created" for event in paused["events"])
    resumed = run_traced(graph, Command(resume={"action": "reject", "reason": "trace test"}), cfg, ctx, log=log, recursion_limit=60)
    assert resumed["resume"] is True and resumed["status"] == "ok"
    decisions = [event for event in resumed["events"] if event["event"] == "approval_decision"]
    assert decisions[0]["action"] == "reject" and decisions[0]["where"].startswith("planner/executor")
    assert any(event["event"] == "plan_finished" for event in resumed["events"])
    assert resumed["approvals"][0]["action"] == "reject"
    assert any(node.startswith("planner/executor/") for node in resumed["node_timings"])
    assert [entry["status"] for entry in lines(log)] == ["interrupted", "ok"]


def test_the_log_holds_a_hashed_user_and_no_secrets(monkeypatch, tmp_path):
    install(monkeypatch, hybrid_fake("simple"), MODULES)
    run_traced(build_stage12_graph(), {"messages": [HumanMessage("hello")]}, {"configurable": {"thread_id": "m5"}},
               Context("analyst-secret-name"), log=tmp_path / "t.jsonl")
    text = (tmp_path / "t.jsonl").read_text()
    assert "analyst-secret-name" not in text and hash_user("analyst-secret-name") in text
    assert "sk-" not in text and "OPENAI" not in text and "_values" not in text


def test_errors_are_logged_not_hidden(monkeypatch, tmp_path):
    def broken(messages, tools):
        raise RuntimeError("model unavailable")

    install(monkeypatch, FakeChat(respond=broken, structured=hybrid_fake("simple").structured), MODULES)
    run = run_traced(build_stage12_graph(), {"messages": [HumanMessage("hello")]}, {"configurable": {"thread_id": "m6"}},
                     Context("u1"), log=tmp_path / "t.jsonl")
    assert run["status"] == "error" and "model unavailable" in run["error"]
    assert lines(tmp_path / "t.jsonl")[0]["status"] == "error"


def test_graphs_without_a_checkpointer_are_traced_too(monkeypatch, tmp_path):
    from app.nodes import IntentClassification

    install(monkeypatch, FakeChat(respond=lambda m, t: AIMessage(content="stage 3 answer"),
                                  structured=lambda schema, messages: IntentClassification(intent="general")))
    run = run_traced(build_stage03_graph(), {"messages": [HumanMessage("What is malware?")]}, {}, log=tmp_path / "t.jsonl")
    assert run["route"] == "general" and run["answer"] == "stage 3 answer" and run["nodes"] == ["classify", "answer_general"]


def test_emit_outside_a_graph_does_nothing():
    emit("anything", value=1)  # must not raise


def test_collector_ignores_the_interrupt_signal_as_an_error():
    class GraphInterrupt(Exception):
        pass

    collector = TraceCollector()
    collector.on_chain_start({}, {}, run_id="r", metadata={"langgraph_node": "approval", "langgraph_checkpoint_ns": "approval:1"}, name="approval")
    collector.on_chain_error(GraphInterrupt(), run_id="r")
    assert collector.node_runs[0]["error"] is None


def test_summary_statistics():
    runs = [
        {"run_id": f"r{i}", "input": f"q{i}", "status": "ok", "latency_s": float(i), "cost_usd": 0.001 * i,
         "usage_complete": True, "tool_calls": [{"name": "get_alert"}] * (i % 3), "route": "policy" if i % 2 else None,
         "complexity": "simple", "node_timings": {"planner": {"total_s": i, "max_s": i}, "planner/executor": {"total_s": i, "max_s": i}}}
        for i in range(1, 11)
    ] + [{"run_id": "bad", "input": "x", "status": "error", "error": "boom", "latency_s": 0.5, "cost_usd": None,
          "usage_complete": False, "tool_calls": [], "node_timings": {}}]
    summary = summarize(runs)
    assert summary["runs"] == 11 and summary["error_rate"] == round(1 / 11, 4)
    assert summary["latency_p50_s"] == 5.0 and summary["latency_p95_s"] == 10.0
    assert summary["top_tools"][0] == ("get_alert", 10)  # i % 3 over 1..10 sums to 10
    assert summary["slowest_node"]["node"] == "planner/executor" and summary["slowest_top_level_node"]["node"] == "planner"
    assert summary["most_expensive_run"]["run_id"] == "r10" and summary["errors"][0]["error"] == "boom"
    assert "error rate" in format_summary(summary)
    assert percentile([], 50) is None
