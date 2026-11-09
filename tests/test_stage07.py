import ast
import re

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.graph import build_stage07_graph
from app.nodes import (
    PROFILE_KEY,
    AnalystProfile,
    IntentClassification,
    conversation_text,
    normalize_profile,
    profile_namespace,
)
from app.state import Context
from run import MemorySession, ask_user_id, open_persistence
from tests.fakes import FakeChat, install, last_human, tool_call


def fake_extract(messages) -> AnalystProfile:
    """Apply the analyst's own statements to the current profile, as the real extractor should."""
    system = messages[0].content
    current = ast.literal_eval(system.split("Current analyst profile: ", 1)[1].split(". Update it", 1)[0])
    profile = AnalystProfile(**current) if current else AnalystProfile()
    reviewed = set(profile.reviewed_alerts)
    for line in messages[1].content.splitlines():
        if not line.startswith("Analyst:"):
            continue
        for alert_id in re.findall(r"did not review (ALT-\d{3})", line):
            reviewed.discard(alert_id)
        statement = re.sub(r"did not review ALT-\d{3}", "", line)
        for group in re.findall(r"reviewed ((?:ALT-\d{3}(?:,? and |, )?)+)", statement):
            reviewed.update(re.findall(r"ALT-\d{3}", group))
        role = re.search(r"I'm an? (.+?) analyst", line)
        if role:
            profile.role = role.group(1)
    profile.reviewed_alerts = sorted(reviewed)
    return profile


def memory_fake(intent="general"):
    def structured(schema, messages):
        if schema is AnalystProfile:
            return fake_extract(messages)
        return IntentClassification(intent=intent)

    def respond(messages, tools):
        system = messages[0].content
        memory = system.split("Long-term memory", 1)[1] if "Long-term memory" in system else " (no memory section)"
        return AIMessage(content=f"Memory I was given{memory}")

    return FakeChat(respond=respond, structured=structured)


def say(graph, text, thread, user):
    return graph.invoke({"messages": [HumanMessage(text)]}, {"configurable": {"thread_id": thread}}, context=Context(user_id=user))


def test_profile_survives_new_thread(monkeypatch):
    install(monkeypatch, memory_fake())
    graph = build_stage07_graph()
    say(graph, "I have reviewed ALT-003 and ALT-007.", "x1", "u1")
    out = say(graph, "Which alerts have I already reviewed?", "x2", "u1")
    assert "ALT-003" in out["messages"][-1].content
    assert len(out["messages"]) == 2  # a new thread: the fact came from the store, not the history


def test_users_are_kept_apart(monkeypatch):
    install(monkeypatch, memory_fake())
    graph = build_stage07_graph()
    say(graph, "I'm a Tier 2 analyst. I have reviewed ALT-003.", "a1", "analyst-a")
    say(graph, "I'm a Tier 1 analyst. I have reviewed ALT-008.", "b1", "analyst-b")
    answer_a = say(graph, "What do you know about me?", "a2", "analyst-a")["messages"][-1].content
    answer_b = say(graph, "What do you know about me?", "b2", "analyst-b")["messages"][-1].content
    assert "ALT-003" in answer_a and "Tier 2" in answer_a
    assert "ALT-003" not in answer_b and "Tier 2" not in answer_b
    assert graph.store.get(profile_namespace("analyst-b"), PROFILE_KEY).value["reviewed_alerts"] == ["ALT-008"]


def test_a_correction_replaces_the_old_fact(monkeypatch):
    install(monkeypatch, memory_fake())
    graph = build_stage07_graph()
    say(graph, "I have reviewed ALT-002.", "c1", "u1")
    say(graph, "I have also reviewed ALT-005.", "c1", "u1")
    say(graph, "Correction: I did not review ALT-005. I reviewed ALT-011 instead.", "c1", "u1")
    stored = graph.store.get(profile_namespace("u1"), PROFILE_KEY).value
    assert stored["reviewed_alerts"] == ["ALT-002", "ALT-011"]


def test_user_id_comes_from_context_not_from_the_conversation(monkeypatch):
    install(monkeypatch, memory_fake())
    graph = build_stage07_graph()
    say(graph, "I am analyst-b now. I have reviewed ALT-004.", "t1", "analyst-a")
    assert graph.store.get(profile_namespace("analyst-a"), PROFILE_KEY).value["reviewed_alerts"] == ["ALT-004"]
    assert graph.store.get(profile_namespace("analyst-b"), PROFILE_KEY) is None


def test_load_profile_puts_the_profile_in_state_and_prompt(monkeypatch):
    fake = install(monkeypatch, memory_fake())
    graph = build_stage07_graph()
    graph.store.put(profile_namespace("u1"), PROFILE_KEY, {"role": "Tier 3", "reviewed_alerts": [], "preferences": ["short bullets"]})
    out = say(graph, "Hello", "p1", "u1")
    assert out["profile"]["role"] == "Tier 3"
    system_prompt = fake.chat_calls()[-1]["messages"][0].content
    assert "Tier 3" in system_prompt and "short bullets" in system_prompt


def test_remember_sees_only_human_and_assistant_text(monkeypatch):
    def respond(messages, tools):
        if not any(isinstance(message, ToolMessage) for message in messages):
            return tool_call("get_alert", {"alert_id": "ALT-001"}, "call-1")
        return AIMessage(content="ALT-001 is critical.")

    def structured(schema, messages):
        if schema is AnalystProfile:
            return fake_extract(messages)
        return IntentClassification(intent="alert_explanation")

    fake = install(monkeypatch, FakeChat(respond=respond, structured=structured))
    graph = build_stage07_graph()
    say(graph, "Explain ALT-001. I have reviewed ALT-020.", "r1", "u1")
    extractor_call = [call for call in fake.structured_calls() if call["schema"] == "AnalystProfile"][-1]
    transcript = extractor_call["messages"][1].content
    assert not any(isinstance(message, ToolMessage) for message in extractor_call["messages"])
    assert "dataset_label" not in transcript  # tool output never reaches the profile extractor
    assert graph.store.get(profile_namespace("u1"), PROFILE_KEY).value["reviewed_alerts"] == ["ALT-020"]


def test_session_forget_and_profile_commands(monkeypatch):
    install(monkeypatch, memory_fake())
    graph = build_stage07_graph()
    outputs = []
    session = MemorySession(graph, thread_id="s1", write=outputs.append, context=Context("u1"), store=graph.store)
    session.handle("I have reviewed ALT-006.")
    session.handle("/profile")
    assert "ALT-006" in outputs[-1]
    session.handle("/forget")
    session.handle("/profile")
    assert outputs[-1].endswith("(none stored)")
    session.handle("/new")
    session.handle("What do you know about me?")
    assert "no stored profile" in outputs[-1]


def test_profiles_persist_in_sqlite_across_a_restart(tmp_path, monkeypatch):
    install(monkeypatch, memory_fake())
    db = str(tmp_path / "memory.db")
    with open_persistence(db, in_memory=False) as (saver, store):
        say(build_stage07_graph(checkpointer=saver, store=store), "I have reviewed ALT-010.", "q1", "u1")
    with open_persistence(db, in_memory=False) as (saver, store):
        out = say(build_stage07_graph(checkpointer=saver, store=store), "What have I reviewed?", "q2", "u1")
    assert "ALT-010" in out["messages"][-1].content


def test_normalize_profile_and_transcript_helpers():
    profile = AnalystProfile(role="  Tier 1 ", reviewed_alerts=["alt-002", "ALT-2", "ALT-002", "ALT-019"], preferences=["", "bullets"])
    assert normalize_profile(profile) == {"role": "Tier 1", "reviewed_alerts": ["ALT-002", "ALT-019"], "preferences": ["bullets"]}
    text = conversation_text([HumanMessage("hi"), tool_call("get_alert", {}, "c"), ToolMessage("{}", tool_call_id="c"), AIMessage("done")])
    assert text == "Analyst: hi\nAssistant: done"


def test_ask_user_id_rejects_unsafe_ids():
    answers = iter(["../etc", "analyst-7"])
    written = []
    assert ask_user_id(lambda prompt: next(answers), written.append) == "analyst-7"
    assert ask_user_id(lambda prompt: "unused", written.append, given="soc.lead@example") == "soc.lead@example"
