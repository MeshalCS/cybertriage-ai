import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from pydantic import ValidationError

from app.graph import build_stage04_graph
from app.tools import (
    get_alert,
    get_alert_statistics,
    get_host_alerts,
    AlertDataset,
    load_alert_dataset,
)
from app.nodes import IntentClassification


class FakeStructuredModel:
    def invoke(self, messages):
        return IntentClassification(intent="alert_explanation")


class FakeModel:
    def __init__(self):
        self.agent_calls = 0
        self.final_calls = 0

    def with_structured_output(self, schema):
        return FakeStructuredModel()

    def bind_tools(self, tools):
        self.tools = tools
        return self

    def invoke(self, messages):
        if any(isinstance(message, ToolMessage) for message in messages):
            self.final_calls += 1
            return AIMessage(content="ALT-001 is a synthetic training alert.")
        self.agent_calls += 1
        return AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "get_alert",
                    "args": {"alert_id": "ALT-001"},
                    "id": "call-1",
                    "type": "tool_call",
                }
            ],
        )


def test_dataset_schema_and_minimum_record_count():
    dataset = load_alert_dataset()
    assert len(dataset.alerts) >= 15
    assert "SYNTHETIC" in dataset.dataset_label


def test_dataset_schema_rejects_invalid_timestamp_and_nonreserved_ip():
    payload = load_alert_dataset().model_dump(mode="python")
    payload["alerts"][0]["timestamp"] = "not-a-timestamp"
    with pytest.raises(ValidationError):
        AlertDataset.model_validate(payload)

    payload = load_alert_dataset().model_dump(mode="python")
    payload["alerts"][0]["source_ip"] = "8.8.8.8"
    with pytest.raises(ValidationError):
        AlertDataset.model_validate(payload)


def test_get_alert_returns_record_and_safe_errors():
    result = get_alert.invoke({"alert_id": "ALT-001"})
    assert result["alert"]["title"] == "Suspicious PowerShell encoded command"
    assert get_alert.invoke({"alert_id": "ALT-999"})["error"]
    assert get_alert.invoke({"alert_id": "not-an-id"})["error"]
    with pytest.raises(ValidationError):
        get_alert.invoke({})


def test_statistics_and_host_lookup_are_deterministic():
    stats = get_alert_statistics.invoke({"severity": "critical"})
    assert stats["matched_alerts"] == 4
    assert stats["severity_counts"] == {
        "critical": 4,
        "high": 8,
        "medium": 5,
        "low": 3,
    }
    assert get_alert_statistics.invoke({"severity": "urgent"})["error"]
    host_alerts = get_host_alerts.invoke({"hostname": "synth-ws-014"})
    assert [alert["alert_id"] for alert in host_alerts["alerts"]] == ["ALT-014"]
    assert get_host_alerts.invoke({"hostname": "   "})["error"]


def test_stage04_executes_one_tool_round_then_final_answer(monkeypatch):
    fake_model = FakeModel()
    monkeypatch.setattr("app.nodes.get_model", lambda: fake_model)
    graph = build_stage04_graph()

    updates = list(
        graph.stream(
            {"messages": [HumanMessage(content="Explain ALT-001")]},
            stream_mode="updates",
        )
    )
    node_names = [next(iter(update)) for update in updates]
    tool_update = next(update["tools"] for update in updates if "tools" in update)

    assert node_names == ["classify", "tool_agent", "tools", "final_answer"]
    assert isinstance(tool_update["messages"][0], ToolMessage)
    assert fake_model.agent_calls == 1
    assert fake_model.final_calls == 1