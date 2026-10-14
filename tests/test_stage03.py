import pytest
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import ValidationError

from app.graph import build_stage03_graph
from app.nodes import IntentClassification


class FakeStructuredModel:
    def __init__(self, intent):
        self.intent = intent

    def invoke(self, messages):
        return IntentClassification(intent=self.intent)


class FakeModel:
    def __init__(self, intent):
        self.intent = intent

    def with_structured_output(self, schema):
        assert schema is IntentClassification
        return FakeStructuredModel(self.intent)

    def invoke(self, messages):
        return AIMessage(content="mocked answer")


@pytest.mark.parametrize(
    "intent",
    [
        "alert_explanation",
        "severity_analysis",
        "alert_statistics",
        "investigation",
        "general",
    ],
)
def test_each_intent_routes_to_its_answer_node(monkeypatch, intent):
    fake_model = FakeModel(intent)
    monkeypatch.setattr("app.nodes.get_model", lambda: fake_model)
    graph = build_stage03_graph()

    updates = list(
        graph.stream(
            {"messages": [HumanMessage(content="test request")]},
            stream_mode="updates",
        )
    )

    assert updates[0]["classify"]["intent"] == intent
    assert f"answer_{intent}" in updates[1]
    assert updates[1][f"answer_{intent}"]["messages"][0].content == "mocked answer"


def test_intent_schema_rejects_unknown_label():
    with pytest.raises(ValidationError):
        IntentClassification(intent="unknown")