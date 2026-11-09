import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from app.graph import build_direct_graph, build_oversight_agent_graph, build_stage11_graph, build_workflow_graph
from app.nodes import AnalystProfile, Complexity, PolicyAwareIntentClassification, route_after_agent
from app.planning import Decision, Plan
from app.state import Context
from app.tools import WRITE_TOOLS, isolate_host, read_action_log, update_alert_status
from run import MemorySession
from tests.fakes import FakeChat, install, last_human, tool_call

MODULES = ("app.nodes", "app.planning")
WRITE_REQUEST = "Mark ALT-007 as resolved."


@pytest.fixture(autouse=True)
def action_log(tmp_path, monkeypatch):
    path = tmp_path / "actions.jsonl"
    monkeypatch.setenv("CYBERTRIAGE_ACTION_LOG", str(path))
    return path


def oversight_fake():
    def respond(messages, tools):
        request = last_human(messages)
        results = [message for message in messages if isinstance(message, ToolMessage)]
        if "Mark ALT-007 as resolved" in request:
            if not results:
                return tool_call("update_alert_status", {"alert_id": "ALT-007", "status": "resolved", "note": "benign travel login"}, "w1")
            if results[-1].content.startswith("Rejected"):
                return AIMessage(content="ALT-007 was not changed: the analyst rejected the update.")
            return AIMessage(content=f"Done. {results[-1].content}")
        if not results:
            return tool_call("get_alert", {"alert_id": "ALT-007"}, "r1")
        return AIMessage(content="ALT-007 is a resolved synthetic login alert.")

    def structured(schema, messages):
        if schema is Complexity:
            return Complexity(level="complex")
        if schema is Plan:
            return Plan(steps=[WRITE_REQUEST])
        if schema is Decision:
            completed = messages[-1].content.split("Completed:", 1)[1]
            return Decision(done=True, final_answer=f"Summary of the step: {completed.strip()[:300]}")
        if schema is AnalystProfile:
            return AnalystProfile()
        return PolicyAwareIntentClassification(intent="alert_explanation")

    return FakeChat(respond=respond, structured=structured)


def test_write_action_pauses_and_resumes(monkeypatch, action_log):
    """The tutorial's Stage 11 test, applied to the agent loop that holds the approval node."""
    install(monkeypatch, oversight_fake(), MODULES)
    graph = build_oversight_agent_graph(checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": "hitl"}}
    out = graph.invoke({"messages": [HumanMessage(WRITE_REQUEST)]}, cfg)
    assert "__interrupt__" in out
    assert out["__interrupt__"][0].value["tool_calls"][0]["name"] == "update_alert_status"
    graph.invoke(Command(resume={"action": "reject", "reason": "test"}), cfg)
    history = graph.get_state(cfg).values["messages"]
    assert any(m.type == "tool" and m.content.startswith("Rejected") for m in history)
    assert history[-1].content == "ALT-007 was not changed: the analyst rejected the update."
    assert read_action_log(action_log) == []  # nothing was written


def test_approve_runs_the_write_exactly_once(monkeypatch, action_log):
    install(monkeypatch, oversight_fake(), MODULES)
    graph = build_oversight_agent_graph(checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": "approve-1"}}
    graph.invoke({"messages": [HumanMessage(WRITE_REQUEST)]}, cfg)
    assert read_action_log(action_log) == []  # paused before the write
    out = graph.invoke(Command(resume={"action": "approve"}), cfg)
    log = read_action_log(action_log)
    assert [(entry["tool"], entry["args"]["status"], entry["thread_id"]) for entry in log] == [("update_alert_status", "resolved", "approve-1")]
    assert out["messages"][-1].content.startswith("Done. MOCK: ALT-007 status set to resolved")
    assert out["approvals"] == [{"action": "approve", "tool_calls": [{"name": "update_alert_status",
                                 "args": {"alert_id": "ALT-007", "status": "resolved", "note": "benign travel login"}, "id": "w1"}]}]


def test_edit_changes_the_arguments_and_replaces_the_message(monkeypatch, action_log):
    install(monkeypatch, oversight_fake(), MODULES)
    graph = build_oversight_agent_graph(checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": "edit-1"}}
    graph.invoke({"messages": [HumanMessage(WRITE_REQUEST)]}, cfg)
    edited = {"action": "edit", "tool_calls": [{"id": "w1", "name": "isolate_host",  # a name change is ignored
                                                "args": {"alert_id": "ALT-007", "status": "investigating", "note": "re-opened by advisor"}}]}
    graph.invoke(Command(resume=edited), cfg)
    assert read_action_log(action_log)[0]["args"] == {"alert_id": "ALT-007", "status": "investigating", "note": "re-opened by advisor"}
    tool_call_messages = [m for m in graph.get_state(cfg).values["messages"] if getattr(m, "tool_calls", None)]
    assert len(tool_call_messages) == 1  # same id, so add_messages replaced the original
    assert tool_call_messages[0].tool_calls[0]["name"] == "update_alert_status"


def test_read_only_tool_calls_do_not_pause(monkeypatch, action_log):
    install(monkeypatch, oversight_fake(), MODULES)
    graph = build_oversight_agent_graph(checkpointer=InMemorySaver())
    out = graph.invoke({"messages": [HumanMessage("Explain ALT-007.")]}, {"configurable": {"thread_id": "read"}})
    assert "__interrupt__" not in out
    assert out["messages"][-1].content == "ALT-007 is a resolved synthetic login alert."


def test_approval_node_runs_again_on_resume(monkeypatch, capsys):
    install(monkeypatch, oversight_fake(), MODULES)
    graph = build_oversight_agent_graph(checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": "twice"}}
    graph.invoke({"messages": [HumanMessage(WRITE_REQUEST)]}, cfg)
    graph.invoke(Command(resume={"action": "reject", "reason": "check re-run"}), cfg)
    assert capsys.readouterr().err.count("[approval] node entered") == 2


def test_an_unrecognised_decision_is_treated_as_a_rejection(monkeypatch, action_log):
    install(monkeypatch, oversight_fake(), MODULES)
    graph = build_oversight_agent_graph(checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": "odd"}}
    graph.invoke({"messages": [HumanMessage(WRITE_REQUEST)]}, cfg)
    out = graph.invoke(Command(resume={"action": "yes please"}), cfg)
    assert read_action_log(action_log) == []
    assert out["approvals"][0]["action"] == "reject" and "unrecognised decision" in out["approvals"][0]["reason"]


def test_pending_approval_survives_a_restart_with_sqlite(monkeypatch, tmp_path, action_log):
    install(monkeypatch, oversight_fake(), MODULES)
    db, cfg = str(tmp_path / "hitl.db"), {"configurable": {"thread_id": "restart"}}
    with SqliteSaver.from_conn_string(db) as saver:
        assert "__interrupt__" in build_oversight_agent_graph(checkpointer=saver).invoke({"messages": [HumanMessage(WRITE_REQUEST)]}, cfg)
    with SqliteSaver.from_conn_string(db) as saver:  # a new connection and a new graph: the "restart"
        graph = build_oversight_agent_graph(checkpointer=saver)
        assert graph.get_state(cfg).interrupts[0].value["tool_calls"][0]["name"] == "update_alert_status"
        graph.invoke(Command(resume={"action": "approve"}), cfg)
    assert len(read_action_log(action_log)) == 1


def test_hybrid_write_request_pauses_at_the_top_and_records_the_decision(monkeypatch, action_log):
    install(monkeypatch, oversight_fake(), MODULES)
    graph = build_stage11_graph()
    cfg, ctx = {"configurable": {"thread_id": "hybrid"}}, Context("analyst-a")
    out = graph.invoke({"messages": [HumanMessage(WRITE_REQUEST)]}, cfg, context=ctx)
    assert out["__interrupt__"][0].value["tool_calls"][0]["name"] == "update_alert_status"
    out = graph.invoke(Command(resume={"action": "reject", "reason": "needs evidence"}), cfg, context=ctx)
    assert read_action_log(action_log) == []
    assert [record["action"] for record in out["approvals"]] == ["reject"]
    assert "rejected" in out["messages"][-1].content
    assert out["complexity"] == "complex"


def test_write_tools_validate_arguments_and_only_log_real_writes(action_log):
    config = {"configurable": {"thread_id": "direct-tool"}}
    assert update_alert_status.invoke({"alert_id": "ALT-999", "status": "resolved", "note": "x"}, config).startswith("Error")
    assert update_alert_status.invoke({"alert_id": "ALT-007", "status": "deleted", "note": "x"}, config).startswith("Error")
    assert isolate_host.invoke({"hostname": "SYNTH-NOPE-1", "reason": "x"}, config).startswith("Error")
    assert read_action_log(action_log) == []
    assert isolate_host.invoke({"hostname": "synth-ws-001", "reason": "confirmed malware"}, config).startswith("MOCK: SYNTH-WS-001 isolated")
    assert read_action_log(action_log)[0]["thread_id"] == "direct-tool"


def test_route_after_agent():
    assert route_after_agent({"messages": [AIMessage(content="answer")]}) == "__end__"
    assert route_after_agent({"messages": [tool_call("get_alert", {"alert_id": "ALT-001"}, "r")]}) == "tools"
    assert route_after_agent({"messages": [tool_call("isolate_host", {"hostname": "x", "reason": "y"}, "w")]}) == "approval"


def test_write_tools_exist_only_behind_approval():
    for graph in (build_direct_graph(), build_workflow_graph()):
        tool_nodes = [node.data for name, node in graph.get_graph().nodes.items() if name == "tools"]
        assert all(not (set(getattr(node, "tools_by_name", {})) & WRITE_TOOLS) for node in tool_nodes)
    nodes = build_oversight_agent_graph().get_graph().nodes
    assert WRITE_TOOLS <= set(nodes["tools"].data.tools_by_name) and "approval" in nodes


def test_session_resolves_an_approval_with_its_decider(monkeypatch, action_log):
    install(monkeypatch, oversight_fake(), MODULES)
    graph, outputs, payloads = build_stage11_graph(), [], []

    def decide(payload):
        payloads.append(payload)
        return {"action": "approve"}

    session = MemorySession(graph, thread_id="sess", write=outputs.append, context=Context("analyst-a"), recursion_limit=60, decide=decide)
    session.handle(WRITE_REQUEST)
    assert payloads[0]["tool_calls"][0]["name"] == "update_alert_status"
    assert "approval> approve" in outputs and len(read_action_log(action_log)) == 1
    assert outputs[-1].startswith("agent> Summary of the step")
