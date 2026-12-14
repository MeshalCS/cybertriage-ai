"""Stage 13 fix: the guarded complexity router, the Stage 13 graph and the harness changes."""
import json
import os

import pytest
from langchain_core.messages import AIMessage, HumanMessage

import eval.run_eval as run_eval
from app.graph import build_stage12_graph, build_stage13_graph
from app.nodes import (
    GUARDED_COMPLEXITY_DESCRIPTIONS,
    OVERSIGHT_COMPLEXITY_DESCRIPTIONS,
    AnalystProfile,
    Complexity,
    PolicyAwareIntentClassification,
    make_guarded_complexity_classifier,
)
from app.planning import Decision, Plan
from app.state import Context
from tests.fakes import FakeChat, install

MODULES = ("app.nodes", "app.planning", "app.llm")


def router_fake(level):
    def structured(schema, messages):
        if schema is Complexity:
            return Complexity(level=level)
        if schema is Plan:
            return Plan(steps=["answer"])
        if schema is Decision:
            return Decision(done=True, final_answer="done")
        if schema is AnalystProfile:
            return AnalystProfile()
        if schema is run_eval.Verdict:
            return run_eval.Verdict(correct=True, reason="fake judge")
        return PolicyAwareIntentClassification(intent="alert_explanation")

    return FakeChat(respond=lambda m, t: AIMessage(content="ok"), structured=structured, fake_model_name="gpt-4.1-mini-fake")


def route(monkeypatch, model_level, text):
    install(monkeypatch, router_fake(model_level), MODULES)
    return make_guarded_complexity_classifier()({"messages": [HumanMessage(text)]})["complexity"]


@pytest.mark.parametrize("model_level,text,expected", [
    ("simple", "Explain ALT-011.", "predictable"),                        # E02: named alert, direct path cannot look it up
    ("simple", "Which alerts are on SYNTH-ID-006?", "predictable"),       # named host
    ("simple", "What is password spraying?", "simple"),                   # general knowledge stays simple
    ("predictable", "Isolate host SYNTH-WS-001 from the network.", "complex"),  # writes exist only on the planner path
    ("simple", "Set ALT-004 to investigating.", "complex"),
    ("predictable", "Who must approve isolating a server?", "predictable"),     # a policy question, not a write
    ("complex", "Investigate ALT-001 and find related alerts.", "complex"),     # the rules never lower a level
])
def test_guarded_router_rules(monkeypatch, model_level, text, expected):
    assert route(monkeypatch, model_level, text) == expected


def test_only_the_simple_description_changed_and_it_names_the_policy_topics():
    assert {k: v for k, v in GUARDED_COMPLEXITY_DESCRIPTIONS.items() if k != "simple"} == \
           {k: v for k, v in OVERSIGHT_COMPLEXITY_DESCRIPTIONS.items() if k != "simple"}
    text = GUARDED_COMPLEXITY_DESCRIPTIONS["simple"]
    for topic in ("evidence preservation", "reopening", "host isolation", "escalation", "acknowledgement deadlines"):
        assert topic in text


def test_the_router_prompt_carries_the_new_description(monkeypatch):
    fake = install(monkeypatch, router_fake("simple"), MODULES)
    make_guarded_complexity_classifier()({"messages": [HumanMessage("What is a SIEM?")]})
    system = fake.structured_calls()[-1]["messages"][0].content
    assert "chain of custody" in system


def test_stage13_graph_routes_a_named_alert_away_from_the_direct_path(monkeypatch):
    install(monkeypatch, router_fake("simple"), MODULES)
    cfg, ctx = {"configurable": {"thread_id": "s13"}}, Context("analyst-a")
    out = build_stage13_graph().invoke({"messages": [HumanMessage("Explain ALT-011.")]}, cfg, context=ctx)
    assert out["complexity"] == "predictable"
    out12 = build_stage12_graph().invoke({"messages": [HumanMessage("Explain ALT-011.")]}, {"configurable": {"thread_id": "s12"}}, context=ctx)
    assert out12["complexity"] == "simple"  # the unchanged Stage 12 router follows the model


def test_stage13_is_registered_in_the_harness():
    info = run_eval.version_registry()["stage13"]
    assert info["builder"] is build_stage13_graph and info["checkpointed"] and info["tag"] == "stage-13"


def test_each_evaluated_run_gets_its_own_action_log_and_the_environment_is_restored(monkeypatch, tmp_path):
    install(monkeypatch, router_fake("simple"), MODULES)
    monkeypatch.setattr(run_eval, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(run_eval, "TRACE_DIR", tmp_path / "traces")
    monkeypatch.setattr(run_eval, "ROOT", tmp_path)
    monkeypatch.setenv("CYBERTRIAGE_ACTION_LOG", str(tmp_path / "outer.jsonl"))
    seen = []
    original = run_eval._run_cases

    def spy(*args, **kwargs):
        seen.append(os.environ["CYBERTRIAGE_ACTION_LOG"])
        return original(*args, **kwargs)

    monkeypatch.setattr(run_eval, "_run_cases", spy)
    (tmp_path / "traces").mkdir()
    (tmp_path / "traces" / "stage13_run1_actions.jsonl").write_text('{"tool": "isolate_host"}\n')  # left by an aborted attempt
    cases = [case for case in run_eval.load_cases() if case["id"] == "G05"]
    run_eval.evaluate("stage13", 1, cases)
    assert seen == [str(tmp_path / "traces" / "stage13_run1_actions.jsonl")]
    assert os.environ["CYBERTRIAGE_ACTION_LOG"] == str(tmp_path / "outer.jsonl")
    assert list((tmp_path / "traces" / "aborted").glob("stage13_run1_actions_*.jsonl"))  # kept as evidence, not reused


def test_heldout_router_sets_do_not_overlap_the_testset():
    from scripts.experiments.router_heldout import heldout_cases

    testset = {case["input"].strip().lower() for case in run_eval.load_cases()}
    held = heldout_cases()
    assert len(held) == 58
    assert not [case["id"] for case in held if case["input"].strip().lower() in testset]


def test_ai_assessment_files_are_labelled_and_separate_from_student_sheets():
    for name in ("stage08_groundedness_ai.json", "stage09_plan_completion_ai.json", "stage10_task_success_ai.json",
                 "stage13_hand_grading_ai.json"):
        data = json.load(open(f"eval/review/ai_assessment/{name}"))
        assert "NOT A HUMAN JUDGEMENT" in data["assessor"]
    sheet = json.load(open("eval/review/stage13_hand_grading.json"))
    # a grade is never filled silently: every filled item records when and how it was made
    assert all(item.get("reviewed_utc") and item.get("review_method", "blind") for item in sheet["items"] if item["human_correct"] is not None)
    if any(item.get("student_saw_ai_suggestion") for item in sheet["items"]):
        assert "not a blind" in sheet["review_method"]


def test_trace_verifier_flags_bad_lines_secrets_and_raw_user_ids(tmp_path):
    from scripts.verify_traces import check_file

    good = {"run_id": "r1", "timestamp_utc": "t", "status": "ok", "input": "x", "nodes": [], "llm_calls": [{"input_tokens": 3, "output_tokens": 1}],
            "tool_calls": [], "tokens_in": 3, "tokens_out": 1, "cost_usd": 0.0, "latency_s": 0.1, "user": "2d4d5f2ab410"}
    log = tmp_path / "t.jsonl"
    log.write_text("\n".join([json.dumps(good), "{not json", json.dumps({**good, "tokens_in": 9}),
                              json.dumps({**good, "answer": "key sk-" + "a" * 24}), json.dumps({**good, "user": "analyst-a"})]) + "\n")
    problems = check_file(log)["problems"]
    assert len(problems) == 4
    assert any("not JSON" in p for p in problems) and any("tokens_in" in p for p in problems)
    assert any("secret" in p for p in problems) and any("raw user id" in p for p in problems)


def test_trace_verifier_skips_action_logs():
    from scripts.verify_traces import trace_files

    assert not [p for p in trace_files() if p.name.endswith("_actions.jsonl")]
