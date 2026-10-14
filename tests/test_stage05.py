from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.graph import build_prebuilt_agent, build_stage05_graph, invoke_stage05
from app.nodes import IntentClassification
from app.tools import get_alerts_by_severity, get_related_alerts


class FakeStructuredModel:
    def invoke(self, messages):
        return IntentClassification(intent="investigation")


class TwoRoundModel:
    def __init__(self):
        self.agent_calls = 0
        self.requested_tools = []

    def with_structured_output(self, schema):
        return FakeStructuredModel()

    def bind_tools(self, tools):
        self.tools = tools
        return self

    def invoke(self, messages):
        observations = [message for message in messages if isinstance(message, ToolMessage)]
        self.agent_calls += 1
        if len(observations) == 0:
            name, args, call_id = "get_alert", {"alert_id": "ALT-001"}, "call-1"
        elif len(observations) == 1:
            name, args, call_id = "get_related_alerts", {"alert_id": "ALT-001"}, "call-2"
        else:
            return AIMessage(content="ALT-016 shares a synthetic indicator with ALT-001.")
        self.requested_tools.append(name)
        return AIMessage(
            content="",
            tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}],
        )


class RepeatingToolModel:
    def __init__(self):
        self.call_number = 0

    def with_structured_output(self, schema):
        return FakeStructuredModel()

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.call_number += 1
        return AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "get_alert",
                    "args": {"alert_id": "ALT-001"},
                    "id": f"repeat-{self.call_number}",
                    "type": "tool_call",
                }
            ],
        )


def test_stage05_additional_tools_are_read_only_and_deterministic():
    high_alerts = get_alerts_by_severity.invoke({"severity": "HIGH"})
    assert high_alerts["count"] == 8
    assert get_alerts_by_severity.invoke({"severity": "urgent"})["error"]

    related = get_related_alerts.invoke({"alert_id": "ALT-001"})["related_alerts"]
    assert [row["alert"]["alert_id"] for row in related] == ["ALT-016"]
    assert related[0]["relationships"] == ["shared_indicator"]
    auth_related = get_related_alerts.invoke({"alert_id": "ALT-002"})["related_alerts"]
    assert [row["alert"]["alert_id"] for row in auth_related] == ["ALT-009"]
    assert get_related_alerts.invoke({"alert_id": "ALT-999"})["error"]


def test_react_loop_uses_sequential_tool_observations(monkeypatch):
    fake_model = TwoRoundModel()
    monkeypatch.setattr("app.nodes.get_model", lambda: fake_model)

    updates = list(
        build_stage05_graph().stream(
            {"messages": [HumanMessage(content="Investigate ALT-001 and related alerts")]},
            stream_mode="updates",
        )
    )
    node_names = [next(iter(update)) for update in updates]
    tool_messages = [
        message
        for update in updates
        for values in update.values()
        for message in values.get("messages", [])
        if isinstance(message, ToolMessage)
    ]

    assert node_names == ["classify", "agent", "tools", "agent", "tools", "agent"]
    assert fake_model.requested_tools == ["get_alert", "get_related_alerts"]
    assert fake_model.agent_calls == 3
    assert len(tool_messages) == 2


def test_recursion_limit_returns_explicit_failure(monkeypatch):
    looping_model = RepeatingToolModel()
    monkeypatch.setattr("app.nodes.get_model", lambda: looping_model)

    result = invoke_stage05(
        {"messages": [HumanMessage(content="Keep checking ALT-001")]},
        recursion_limit=4,
    )

    assert result["error"] == "recursion_limit"
    assert "step budget" in result["messages"][-1].content


def test_prebuilt_agent_compiles_with_comparison_model():
    graph = build_prebuilt_agent(model=FakeListChatModel(responses=["ok"]))
    diagram = graph.get_graph().draw_mermaid()

    assert "__start__" in diagram
    assert "tools" in graph.get_graph().nodes