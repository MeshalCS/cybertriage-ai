from langchain_core.messages import AIMessage, HumanMessage

from app.graph import build_stage02_graph


class FakeModel:
    def __init__(self):
        self.responses = iter(("request analysis", "draft answer", "reviewed answer"))

    def invoke(self, messages):
        return AIMessage(
            content=next(self.responses),
            usage_metadata={"input_tokens": 2, "output_tokens": 1, "total_tokens": 3},
        )


def test_workflow_propagates_state_and_returns_review(monkeypatch):
    fake_model = FakeModel()
    monkeypatch.setattr("app.nodes.get_model", lambda: fake_model)

    result = build_stage02_graph().invoke(
        {"messages": [HumanMessage(content="Explain ALT-001")]}
    )

    assert result["analysis"] == "request analysis"
    assert result["draft"] == "draft answer"
    assert result["messages"][-1].content == "reviewed answer"
    assert len(result["model_usage"]) == 2
    assert result["messages"][-1].usage_metadata["total_tokens"] == 3


def test_workflow_streams_nodes_in_order(monkeypatch):
    fake_model = FakeModel()
    monkeypatch.setattr("app.nodes.get_model", lambda: fake_model)
    graph = build_stage02_graph()

    updates = list(
        graph.stream(
            {"messages": [HumanMessage(content="Explain ALT-001")]},
            stream_mode="updates",
        )
    )

    assert [next(iter(update)) for update in updates] == ["analyze", "generate", "review"]