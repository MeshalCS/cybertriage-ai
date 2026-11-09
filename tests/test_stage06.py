import re

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.sqlite import SqliteSaver

from app.graph import STEP_BUDGET_MESSAGE, build_stage06_graph, invoke_with_budget
from app.nodes import MAX_HISTORY_MESSAGES, IntentClassification, trim_history
from run import MemorySession, format_state
from tests.fakes import FakeChat, dangling_tool_calls, human_texts, install, last_human, tool_call


def name_recaller(intent="general"):
    """A fake model that can only know a name if earlier messages were sent to it."""

    def respond(messages, tools):
        humans = human_texts(messages)
        if humans and humans[-1].startswith("What is my name"):
            for text in reversed(humans[:-1]):
                match = re.search(r"My name is (\w+)", text)
                if match:
                    return AIMessage(content=f"Your name is {match.group(1)}.")
            return AIMessage(content="I don't know your name.")
        return AIMessage(content="Noted.")

    return FakeChat(respond=respond, structured=lambda schema, messages: IntentClassification(intent=intent))


def test_memory_within_thread(monkeypatch):
    install(monkeypatch, name_recaller())
    graph = build_stage06_graph()
    cfg = {"configurable": {"thread_id": "t-test"}}
    graph.invoke({"messages": [HumanMessage("My name is Sara.")]}, cfg)
    out = graph.invoke({"messages": [HumanMessage("What is my name?")]}, cfg)
    assert "Sara" in out["messages"][-1].content


def test_new_thread_forgets(monkeypatch):
    install(monkeypatch, name_recaller())
    graph = build_stage06_graph()
    graph.invoke({"messages": [HumanMessage("My name is Sara.")]}, {"configurable": {"thread_id": "a"}})
    out = graph.invoke({"messages": [HumanMessage("What is my name?")]}, {"configurable": {"thread_id": "b"}})
    assert "Sara" not in out["messages"][-1].content


def test_without_checkpointer_every_invoke_starts_empty(monkeypatch):
    install(monkeypatch, name_recaller())
    graph = build_stage06_graph(persist=False)
    graph.invoke({"messages": [HumanMessage("My name is Sara.")]})
    out = graph.invoke({"messages": [HumanMessage("What is my name?")]})
    assert graph.checkpointer is None
    assert "Sara" not in out["messages"][-1].content


def test_sqlite_checkpoints_survive_a_restart(monkeypatch, tmp_path):
    install(monkeypatch, name_recaller())
    db = str(tmp_path / "memory.db")
    cfg = {"configurable": {"thread_id": "restart"}}
    with SqliteSaver.from_conn_string(db) as saver:
        build_stage06_graph(checkpointer=saver).invoke({"messages": [HumanMessage("My name is Sara.")]}, cfg)
    # A new connection and a new compiled graph: nothing is shared in memory.
    with SqliteSaver.from_conn_string(db) as saver:
        out = build_stage06_graph(checkpointer=saver).invoke({"messages": [HumanMessage("What is my name?")]}, cfg)
    assert "Sara" in out["messages"][-1].content


def test_state_and_history_after_three_turns(monkeypatch):
    install(monkeypatch, name_recaller())
    graph = build_stage06_graph()
    cfg = {"configurable": {"thread_id": "three"}}
    for text in ("My name is Sara.", "I work on the identity team.", "What is my name?"):
        graph.invoke({"messages": [HumanMessage(text)]}, cfg)
    values = graph.get_state(cfg).values
    history = list(graph.get_state_history(cfg))
    assert len(values["messages"]) == 6
    assert values["intent"] == "general"
    assert history[0].values["messages"] == values["messages"]  # newest first
    assert len(history) >= 3 * 3  # input, classify and answer checkpoints per turn
    assert "messages (6):" in format_state(values)


def test_follow_up_sees_the_previous_tool_result(monkeypatch):
    def respond(messages, tools):
        if last_human(messages) == "Look up ALT-002.":
            if not any(isinstance(message, ToolMessage) for message in messages):
                return tool_call("get_alert", {"alert_id": "ALT-002"}, "call-1")
            return AIMessage(content="ALT-002 is a synthetic brute-force alert.")
        tool_results = [message.content for message in messages if isinstance(message, ToolMessage)]
        host = "SYNTH-ID-001" if any("SYNTH-ID-001" in text for text in tool_results) else "unknown"
        return AIMessage(content=f"That alert was raised on {host}.")

    fake = install(
        monkeypatch,
        FakeChat(respond=respond, structured=lambda schema, messages: IntentClassification(intent="alert_explanation")),
    )
    graph = build_stage06_graph()
    cfg = {"configurable": {"thread_id": "follow-up"}}
    graph.invoke({"messages": [HumanMessage("Look up ALT-002.")]}, cfg)
    out = graph.invoke({"messages": [HumanMessage("Which host was that alert raised on?")]}, cfg)
    assert out["messages"][-1].content == "That alert was raised on SYNTH-ID-001."
    assert fake.chat_calls()[-1]["tools"] is not None


def test_trimming_caps_the_history_sent_to_the_model(monkeypatch):
    def run_turns(max_messages):
        fake = install(monkeypatch, name_recaller())
        graph = build_stage06_graph(max_messages=max_messages)
        cfg = {"configurable": {"thread_id": f"trim-{max_messages}"}}
        for turn in range(15):
            graph.invoke({"messages": [HumanMessage(f"Turn {turn}: what is phishing?")]}, cfg)
        # Each chat call is [system prompt, *history].
        return [len(call["messages"]) - 1 for call in fake.chat_calls()]

    trimmed = run_turns(MAX_HISTORY_MESSAGES)
    untrimmed = run_turns(None)
    assert max(trimmed) <= MAX_HISTORY_MESSAGES
    assert untrimmed[-1] == 29  # 14 earlier turns x 2 messages + the new question
    assert trimmed[:10] == untrimmed[:10]  # no effect until the cap is reached


def test_trim_history_starts_on_a_human_turn_and_keeps_tool_pairs():
    history = []
    for turn in range(8):
        history += [
            HumanMessage(f"Look up ALT-00{turn}"),
            tool_call("get_alert", {"alert_id": f"ALT-00{turn}"}, f"c{turn}"),
            ToolMessage(content="{}", tool_call_id=f"c{turn}"),
            AIMessage(content=f"answer {turn}"),
        ]
    trimmed = trim_history(history, 10)
    assert isinstance(trimmed[0], HumanMessage)
    assert len(trimmed) <= 10
    assert dangling_tool_calls(trimmed) == []
    assert all(
        any(call["id"] == message.tool_call_id for earlier in trimmed for call in getattr(earlier, "tool_calls", []))
        for message in trimmed
        if isinstance(message, ToolMessage)
    )


def test_step_budget_closes_the_turn_and_the_thread_stays_usable(monkeypatch):
    state = {"loop": True, "n": 0}

    def respond(messages, tools):
        state["n"] += 1
        if state["loop"]:
            return tool_call("get_alert", {"alert_id": "ALT-001"}, f"loop-{state['n']}")
        return AIMessage(content=f"fresh answer; dangling={dangling_tool_calls(messages)}")

    install(
        monkeypatch,
        FakeChat(respond=respond, structured=lambda schema, messages: IntentClassification(intent="investigation")),
    )
    graph = build_stage06_graph()
    cfg = {"configurable": {"thread_id": "budget"}}
    result = invoke_with_budget(graph, {"messages": [HumanMessage("Keep checking ALT-001")]}, cfg, recursion_limit=4)
    assert result["error"] == "recursion_limit"
    assert result["messages"][-1].content == STEP_BUDGET_MESSAGE
    assert dangling_tool_calls(graph.get_state(cfg).values["messages"]) == []
    assert graph.get_state(cfg).next == ()

    state["loop"] = False
    out = invoke_with_budget(graph, {"messages": [HumanMessage("Now just summarise.")]}, cfg)
    assert out["messages"][-1].content == "fresh answer; dangling=[]"


def test_session_new_command_starts_a_fresh_thread(monkeypatch):
    install(monkeypatch, name_recaller())
    outputs = []
    session = MemorySession(build_stage06_graph(), thread_id="first", write=outputs.append)
    session.handle("My name is Sara.")
    session.handle("What is my name?")
    assert outputs[-1] == "agent> Your name is Sara."
    session.handle("/new")
    assert session.thread_id != "first"
    session.handle("What is my name?")
    assert outputs[-1] == "agent> I don't know your name."
    session.handle("/history")
    assert outputs[-1].startswith("history> ")
    assert session.handle("exit") is False
