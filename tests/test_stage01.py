from langchain_core.messages import AIMessage, HumanMessage

from app.graph import build_graph


def test_graph_compiles():
    graph = build_graph()
    assert "model" in graph.get_graph().nodes


def test_single_node_updates_message_history(monkeypatch):
    class FakeModel:
        def invoke(self, messages):
            assert messages[-1].content == "Explain ALT-001"
            return AIMessage(content="ALT-001 is a synthetic training alert.")

    monkeypatch.setattr("app.nodes.get_model", lambda: FakeModel())
    result = build_graph().invoke(
        {"messages": [HumanMessage(content="Explain ALT-001")]}
    )

    assert len(result["messages"]) == 2
    assert result["messages"][0].content == "Explain ALT-001"
    assert result["messages"][1].content == "ALT-001 is a synthetic training alert."
