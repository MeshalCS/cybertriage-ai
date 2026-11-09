import operator
import re
from typing import Annotated

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from app.graph import build_agent_graph, build_planner_graph, build_stage09_graph
from app.nodes import AnalystProfile, PolicyAwareIntentClassification
from app.planning import MAX_EXECUTED_STEPS, Decision, Plan, make_executor, should_continue
from app.state import Context
from app.usage import UsageCollector
from tests.fakes import FakeChat, install, tool_call

PLANNING_MODULES = ("app.nodes", "app.planning")


def test_should_continue():
    assert should_continue({"plan": ["a"]}) == "executor"
    assert should_continue({"plan": []}) == "__end__"


def test_past_steps_reducer_appends_while_plan_is_overwritten():
    class S(TypedDict, total=False):
        plan: list[str]
        past_steps: Annotated[list[tuple[str, str]], operator.add]

    builder = StateGraph(S)
    builder.add_node("first", lambda state: {"plan": ["b"], "past_steps": [("a", "done a")]})
    builder.add_node("second", lambda state: {"plan": [], "past_steps": [("b", "done b")]})
    builder.add_edge(START, "first")
    builder.add_edge("first", "second")
    builder.add_edge("second", END)
    out = builder.compile().invoke({"plan": ["a", "b"], "past_steps": []})
    assert out["past_steps"] == [("a", "done a"), ("b", "done b")]
    assert out["plan"] == []


def completed_count(messages) -> int:
    text = messages[-1].content
    return len(re.findall(r"^\d+\. ", text.split("Completed:", 1)[-1], flags=re.M))


def planning_fake(steps=("Retrieve ALT-001", "Find alerts related to ALT-001"), decide=None):
    def structured(schema, messages):
        if schema is Plan:
            return Plan(steps=list(steps))
        if schema is Decision:
            if decide:
                return decide(messages)
            done = completed_count(messages) >= len(steps)
            return Decision(done=done, final_answer="Final: ALT-001 relates to ALT-016." if done else None,
                            remaining_steps=[] if done else list(steps[completed_count(messages):]))
        if schema is AnalystProfile:
            return AnalystProfile()
        return PolicyAwareIntentClassification(intent="investigation")

    def respond(messages, tools):
        request = messages[-1].content if isinstance(messages[-1], HumanMessage) else ""
        has_result = any(isinstance(message, ToolMessage) for message in messages)
        if "Current step: Retrieve ALT-001" in request and not has_result:
            return tool_call("get_alert", {"alert_id": "ALT-001"}, "c1")
        if has_result:
            return AIMessage(content="ALT-001 is on SYNTH-WS-001.")
        return AIMessage(content="ALT-016 shares an indicator with ALT-001.")

    return FakeChat(respond=respond, structured=structured)


def test_full_plan_loop_runs_each_step_and_passes_earlier_results(monkeypatch):
    fake = install(monkeypatch, planning_fake(), PLANNING_MODULES)
    updates = list(build_planner_graph().stream({"messages": [HumanMessage("Investigate ALT-001 and related alerts")]}, stream_mode="updates"))
    assert [next(iter(update)) for update in updates] == ["planner", "executor", "replanner", "executor", "replanner"]
    final = updates[-1]["replanner"]
    assert final["plan"] == [] and final["messages"][0].content == "Final: ALT-001 relates to ALT-016."
    step_two_prompt = [call for call in fake.chat_calls() if "Current step: Find alerts related" in call["messages"][-1].content][0]
    assert "ALT-001 is on SYNTH-WS-001." in step_two_prompt["messages"][-1].content  # step 1's result is passed on


def test_executor_tool_calls_stay_inside_the_react_graph_but_are_measured(monkeypatch):
    install(monkeypatch, planning_fake(), PLANNING_MODULES)
    collector = UsageCollector()
    out = build_planner_graph().invoke({"messages": [HumanMessage("Investigate ALT-001")]}, {"callbacks": [collector]})
    assert not any(isinstance(message, ToolMessage) for message in out["messages"])  # outer state stays clean
    assert [call["name"] for call in collector.tool_calls] == ["get_alert"]
    assert len(out["past_steps"]) == 2


def test_planner_resets_past_steps_for_each_new_request(monkeypatch):
    install(monkeypatch, planning_fake(), PLANNING_MODULES)
    graph = build_stage09_graph()
    cfg = {"configurable": {"thread_id": "plans"}}
    for text in ("Investigate ALT-001", "Investigate ALT-001 again"):
        out = graph.invoke({"messages": [HumanMessage(text)]}, cfg, context=Context("u1"))
    assert len(out["past_steps"]) == 2  # not 4: the first request's steps were cleared
    assert out["messages"][-1].content == "Final: ALT-001 relates to ALT-016."


def test_step_cap_stops_a_replanner_that_never_finishes(monkeypatch):
    install(monkeypatch, planning_fake(decide=lambda messages: Decision(done=False, remaining_steps=["Check once more"])), PLANNING_MODULES)
    out = build_planner_graph().invoke({"messages": [HumanMessage("Never-ending request")]}, {"recursion_limit": 60})
    assert len(out["past_steps"]) == MAX_EXECUTED_STEPS
    assert out["messages"][-1].content.startswith(f"The plan was stopped after {MAX_EXECUTED_STEPS} executed steps")


def test_done_without_an_answer_still_returns_the_step_results(monkeypatch):
    install(monkeypatch, planning_fake(steps=("Retrieve ALT-001",), decide=lambda messages: Decision(done=True)), PLANNING_MODULES)
    out = build_planner_graph().invoke({"messages": [HumanMessage("Look at ALT-001")]})
    assert "The planner did not produce a final answer" in out["messages"][-1].content
    assert "ALT-001 is on SYNTH-WS-001." in out["messages"][-1].content


def test_executor_reports_a_step_that_hits_the_step_budget(monkeypatch):
    looping = FakeChat(respond=lambda messages, tools: tool_call("get_alert", {"alert_id": "ALT-001"}, f"c{len(messages)}"))
    install(monkeypatch, looping, PLANNING_MODULES)
    executor = make_executor(build_agent_graph(), recursion_limit=4)
    update = executor({"messages": [HumanMessage("x")], "plan": ["Loop forever"], "past_steps": []})
    assert update["past_steps"] == [("Loop forever", "Step stopped at the step budget; its result is incomplete.")]


def test_only_investigation_requests_go_to_the_planner(monkeypatch):
    fake = install(monkeypatch, planning_fake(), PLANNING_MODULES)
    graph = build_stage09_graph()
    planned = [next(iter(u)) for u in graph.stream({"messages": [HumanMessage("Investigate ALT-001")]},
                                                   {"configurable": {"thread_id": "p"}}, context=Context("u1"), stream_mode="updates")]
    assert planned[:3] == ["load_profile", "classify", "planner"] and planned[-1] == "remember"
    fake.structured = lambda schema, messages: (AnalystProfile() if schema is AnalystProfile
                                                else PolicyAwareIntentClassification(intent="alert_explanation"))
    direct = [next(iter(u)) for u in graph.stream({"messages": [HumanMessage("Explain ALT-001")]},
                                                  {"configurable": {"thread_id": "d"}}, context=Context("u1"), stream_mode="updates")]
    assert "planner" not in direct and direct[2] == "agent"
