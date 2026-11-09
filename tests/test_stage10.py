import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.graph import (
    ARCHITECTURE_ROUTES,
    build_architecture_versions,
    build_direct_graph,
    build_planner_subgraph,
    build_stage10_graph,
    build_workflow_graph,
    route_by_complexity,
)
from app.nodes import AnalystProfile, Complexity, PolicyAwareIntentClassification, classify_complexity
from app.planning import Decision, Plan
from app.state import Context
from tests.fakes import FakeChat, install, tool_call

MODULES = ("app.nodes", "app.planning")


def hybrid_fake(level="simple", intent="alert_explanation", respond=None):
    def structured(schema, messages):
        if schema is Complexity:
            return Complexity(level=level)
        if schema is PolicyAwareIntentClassification:
            return PolicyAwareIntentClassification(intent=intent)
        if schema is Plan:
            return Plan(steps=["Retrieve ALT-001"])
        if schema is Decision:
            return Decision(done=True, final_answer="Planned answer about ALT-001.")
        if schema is AnalystProfile:
            return AnalystProfile()
        raise AssertionError(schema)

    return FakeChat(respond=respond or (lambda messages, tools: AIMessage(content=f"answer ({level})")), structured=structured)


def top_level_nodes(graph, text, thread="t"):
    updates = graph.stream({"messages": [HumanMessage(text)]}, {"configurable": {"thread_id": thread}},
                           context=Context("u1"), stream_mode="updates")
    return [next(iter(update)) for update in updates]


@pytest.mark.parametrize("level", ["simple", "predictable", "complex"])
def test_complexity_router_writes_the_structured_level(monkeypatch, level):
    fake = install(monkeypatch, hybrid_fake(level), MODULES)
    assert classify_complexity({"messages": [HumanMessage("anything")]})["complexity"] == level
    prompt = fake.structured_calls()[0]["messages"][0].content
    assert all(name in prompt for name in ("simple", "predictable", "complex"))


@pytest.mark.parametrize("level,node", [("simple", "direct_answer"), ("predictable", "workflow"), ("complex", "planner")])
def test_each_level_runs_its_architecture_subgraph(monkeypatch, level, node):
    install(monkeypatch, hybrid_fake(level), MODULES)
    assert top_level_nodes(build_stage10_graph(), "request") == ["load_profile", "classify_complexity", node, "remember"]
    assert ARCHITECTURE_ROUTES[route_by_complexity({"complexity": level})] == node


def test_subgraphs_do_not_duplicate_reducer_fields_across_turns(monkeypatch):
    install(monkeypatch, hybrid_fake("complex"), MODULES)
    graph = build_stage10_graph()
    cfg = {"configurable": {"thread_id": "repeat"}}
    for text in ("Investigate ALT-001", "Investigate ALT-001 again"):
        graph.invoke({"messages": [HumanMessage(text)]}, cfg, context=Context("u1"))
    values = graph.get_state(cfg).values
    assert values.get("past_steps", []) == []  # the planner's working log stays inside its subgraph
    assert values.get("model_usage", []) == []
    assert [message.type for message in values["messages"]] == ["human", "ai", "human", "ai"]
    assert len({message.id for message in values["messages"]}) == 4


def test_planner_subgraph_output_hides_its_working_state(monkeypatch):
    install(monkeypatch, hybrid_fake("complex"), MODULES)
    out = build_planner_subgraph().invoke({"messages": [HumanMessage("Investigate ALT-001")]})
    assert "past_steps" not in out and out["plan"] == []
    assert out["messages"][-1].content == "Planned answer about ALT-001."


def test_workflow_runs_exactly_one_tool_round(monkeypatch):
    def always_tools(messages, tools):
        if tools:
            return tool_call("get_alert", {"alert_id": "ALT-001"}, f"c{len(messages)}")
        return AIMessage(content="final from the tool results")

    fake = install(monkeypatch, hybrid_fake("predictable", respond=always_tools), MODULES)
    out = build_workflow_graph().invoke({"messages": [HumanMessage("Explain ALT-001")]})
    assert sum(isinstance(message, ToolMessage) for message in out["messages"]) == 1
    assert out["messages"][-1].content == "final from the tool results"
    assert len(fake.chat_calls()) == 2  # tool step + answer; no loop back


def test_workflow_ends_when_the_tool_step_needs_no_tools(monkeypatch):
    fake = install(monkeypatch, hybrid_fake("predictable", respond=lambda m, t: AIMessage(content="no tools needed")), MODULES)
    out = build_workflow_graph().invoke({"messages": [HumanMessage("Explain ALT-001")]})
    assert out["messages"][-1].content == "no tools needed" and len(fake.chat_calls()) == 1


def test_workflow_answers_policy_questions_from_retrieval(monkeypatch, offline_rag):
    fake = install(monkeypatch, hybrid_fake("predictable", intent="policy"), MODULES)
    out = build_workflow_graph().invoke({"messages": [HumanMessage("Who approves isolating a server?")]})
    assert len(out["retrieved_docs"]) == 4
    assert "Answer ONLY from the sources below" in fake.chat_calls()[0]["messages"][0].content


def test_direct_architecture_has_no_tools(monkeypatch):
    fake = install(monkeypatch, hybrid_fake("simple"), MODULES)
    build_direct_graph().invoke({"messages": [HumanMessage("What is phishing?")]})
    assert fake.chat_calls()[0]["tools"] is None


def test_four_comparable_versions_exist():
    versions = build_architecture_versions()
    assert set(versions) == {"direct", "workflow", "agent", "hybrid"}
    assert {"classify_complexity", "direct_answer", "workflow", "planner"} <= set(versions["hybrid"].get_graph().nodes)


@pytest.mark.live
@pytest.mark.parametrize("text,level", [
    ("What is password spraying?", "simple"),
    ("What is the severity of ALT-002?", "predictable"),
    ("Investigate every open critical alert, correlate related alerts and tell me what our escalation policy requires for each.", "complex"),
])
def test_live_complexity_router(text, level):
    """The tutorial's router test against the real model (opt-in)."""
    assert classify_complexity({"messages": [HumanMessage(text)]})["complexity"] == level
