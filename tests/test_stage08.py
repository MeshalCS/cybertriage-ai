import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from pydantic import ValidationError

from app.graph import RAG_TOOLS, build_stage05_graph, build_stage08_graph, build_workflow_rag_graph
from app.nodes import AnalystProfile, PolicyAwareIntentClassification
from app.rag import POLICY_DIR, load_chunks, retrieve_docs, search_policies
from app.state import Context
from app.tools import TOOLS
from tests.fakes import FakeChat, install, tool_call


def rag_fake(intent="policy", respond=None):
    def structured(schema, messages):
        if schema is AnalystProfile:
            return AnalystProfile()
        return PolicyAwareIntentClassification(intent=intent)

    return FakeChat(respond=respond or (lambda messages, tools: AIMessage(content="answer [alert_triage_sla.md]")), structured=structured)


def ask(graph, text, thread="t"):
    return graph.invoke({"messages": [HumanMessage(text)]}, {"configurable": {"thread_id": thread}}, context=Context("u1"))


def test_policy_corpus_has_10_to_15_labelled_synthetic_documents():
    files = sorted(POLICY_DIR.glob("*.md"))
    assert 10 <= len(files) <= 15
    assert all("Synthetic training" in path.read_text(encoding="utf-8") for path in files)


@pytest.mark.parametrize("size", [400, 800, 1600])
def test_chunks_respect_size_overlap_and_keep_their_source(size):
    chunks = load_chunks(size=size, overlap=150)
    assert all(len(chunk.page_content) <= size for chunk in chunks)
    by_source = {}
    for chunk in chunks:
        by_source.setdefault(chunk.metadata["source"], []).append(chunk.metadata["start"])
    assert len(by_source) == len(list(POLICY_DIR.glob("*.md")))
    for starts in by_source.values():
        assert starts[0] == 0
        assert all(later - earlier == size - 150 for earlier, later in zip(starts, starts[1:]))


def test_smaller_chunks_make_more_chunks():
    assert len(load_chunks(size=400)) > len(load_chunks(size=800)) > len(load_chunks(size=1600))
    with pytest.raises(ValueError):
        load_chunks(size=100, overlap=150)


@pytest.mark.parametrize(
    "query,source",
    [
        ("deadline to acknowledge a critical alert", "alert_triage_sla.md"),
        ("who approves isolating a server from the network", "host_isolation_playbook.md"),
        ("hash algorithm for evidence files chain of custody", "evidence_preservation.md"),
        ("encoded PowerShell commands on workstations", "script_execution_policy.md"),
    ],
)
def test_retrieval_finds_the_right_policy(offline_rag, query, source):
    hits = retrieve_docs(query)
    assert len(hits) == 4
    assert any(hit["source"] == source for hit in hits)
    assert {"source", "start", "score", "text"} <= hits[0].keys()


def test_search_policies_tool_returns_passages_with_sources(offline_rag):
    hits = search_policies.invoke({"query": "lockout threshold failed sign-ins"})
    assert any(hit["source"] == "account_compromise_response.md" for hit in hits)


def test_policy_intent_routes_to_retrieve_then_grounded_answer(offline_rag, monkeypatch):
    fake = install(monkeypatch, rag_fake("policy"))
    graph = build_stage08_graph()
    updates = list(
        graph.stream(
            {"messages": [HumanMessage("How fast must a critical alert be acknowledged?")]},
            {"configurable": {"thread_id": "r1"}},
            context=Context("u1"),
            stream_mode="updates",
        )
    )
    assert [next(iter(update)) for update in updates] == ["load_profile", "classify", "retrieve", "grounded_answer", "remember"]
    system = fake.chat_calls()[0]["messages"][0].content
    assert "Answer ONLY from the sources below" in system and "Cite every claim as [source]" in system
    retrieved = next(update["retrieve"] for update in updates if "retrieve" in update)["retrieved_docs"]
    assert len(retrieved) == 4
    # Every retrieved passage reaches the prompt, labelled with its source file.
    assert all(f"[{doc['source']}] {doc['text']}" in system for doc in retrieved)


def test_grounded_answer_is_told_when_nothing_was_retrieved(monkeypatch):
    import app.nodes as nodes

    fake = install(monkeypatch, rag_fake())
    monkeypatch.setattr(nodes, "retrieve_docs", lambda query, k, size: [])
    out = build_workflow_rag_graph().invoke({"messages": [HumanMessage("What is the VPN log retention?")]})
    system = fake.chat_calls()[0]["messages"][0].content
    assert "(no sources were retrieved)" in system and "say you do not know" in system
    assert out["retrieved_docs"] == []


def test_agentic_variant_lets_the_agent_call_search_policies(offline_rag, monkeypatch):
    def respond(messages, tools):
        if not any(isinstance(message, ToolMessage) for message in messages):
            return tool_call("search_policies", {"query": "server isolation approval"}, "s1")
        return AIMessage(content="The IR Lead approves [host_isolation_playbook.md].")

    fake = install(monkeypatch, rag_fake("policy", respond))
    out = ask(build_stage08_graph(policy_route="agent"), "Who approves isolating a server?")
    tool_result = next(message for message in out["messages"] if isinstance(message, ToolMessage))
    assert "host_isolation_playbook.md" in tool_result.content
    assert "search_policies" in fake.chat_calls()[0]["tools"]
    with pytest.raises(ValueError):
        build_stage08_graph(policy_route="somewhere")


def test_data_and_general_routes_still_work(offline_rag, monkeypatch):
    install(monkeypatch, rag_fake("general", lambda messages, tools: AIMessage(content="general answer")))
    assert ask(build_stage08_graph(), "What is phishing?")["messages"][-1].content == "general answer"


def test_tool_lists_grow_without_changing_earlier_stages():
    assert [tool.name for tool in TOOLS] == [
        "get_alert", "get_alert_statistics", "get_host_alerts", "get_alerts_by_severity", "get_related_alerts"
    ]
    assert [tool.name for tool in RAG_TOOLS] == [tool.name for tool in TOOLS] + ["search_policies"]
    assert "search_policies" not in str(build_stage05_graph().get_graph().nodes["tools"].data)


def test_policy_aware_schema_accepts_policy_and_rejects_unknown_labels():
    assert PolicyAwareIntentClassification(intent="policy").intent == "policy"
    with pytest.raises(ValidationError):
        PolicyAwareIntentClassification(intent="planning")


@pytest.mark.live
def test_live_retrieval_finds_escalation_policy():
    """Tutorial-style test against real OpenAI embeddings (opt-in)."""
    hits = retrieve_docs("When must a Tier 1 analyst escalate an alert to Tier 2?")
    assert any(hit["source"] == "escalation_policy.md" for hit in hits)
