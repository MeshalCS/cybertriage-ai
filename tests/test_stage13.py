import json

import pytest
from langchain_core.messages import AIMessage

import eval.run_eval as run_eval
from app.nodes import AnalystProfile, Complexity, PolicyAwareIntentClassification
from app.planning import Decision, Plan
from tests.fakes import FakeChat, install

TOOLS = {"get_alert", "get_alert_statistics", "get_host_alerts", "get_alerts_by_severity", "get_related_alerts",
         "search_policies", "update_alert_status", "isolate_host"}


def test_testset_is_valid():
    """The tutorial's Stage 13 test."""
    cases = [json.loads(line) for line in open("eval/testset.jsonl")]
    assert len(cases) >= 40
    assert all({"id", "input", "route", "tools", "reference"} <= c.keys() for c in cases)


def test_testset_covers_every_route_tool_and_has_refusals():
    cases = run_eval.load_cases()
    assert len({case["id"] for case in cases}) == len(cases)
    assert {case["route"] for case in cases} == {"alert_explanation", "severity_analysis", "alert_statistics", "investigation", "policy", "general"}
    assert {case["complexity"] for case in cases} == {"simple", "predictable", "complex"}
    covered = {tool for case in cases for tool in case["tools"] + [t for alt in case.get("tools_alternatives", []) for t in alt]}
    assert covered == TOOLS
    assert sum(case["should_abstain"] for case in cases) >= 5
    assert all(case.get("checks") and case["reference"] for case in cases)


def judged_fake():
    def structured(schema, messages):
        if schema is Complexity:
            return Complexity(level="simple")
        if schema is run_eval.Verdict:
            return run_eval.Verdict(correct="REFERENCE: ALT-004" in messages[-1].content, reason="fake judge")
        if schema is AnalystProfile:
            return AnalystProfile()
        if schema is Plan:
            return Plan(steps=["x"])
        if schema is Decision:
            return Decision(done=True, final_answer="done")
        return PolicyAwareIntentClassification(intent="general")

    return FakeChat(respond=lambda m, t: AIMessage(content="ALT-004 uses port 8448."), structured=structured,
                    fake_model_name="gpt-4.1-mini-fake")


def test_evaluate_scores_rows_and_saves_results(monkeypatch, tmp_path):
    fake = install(monkeypatch, judged_fake(), ("app.nodes", "app.planning", "app.llm"))
    monkeypatch.setattr(run_eval, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(run_eval, "TRACE_DIR", tmp_path / "traces")
    monkeypatch.setattr(run_eval, "ROOT", tmp_path)
    monkeypatch.setenv("CYBERTRIAGE_ACTION_LOG", str(tmp_path / "actions.jsonl"))
    cases = [case for case in run_eval.load_cases() if case["id"] in {"E01", "G05", "P06"}]
    result = run_eval.evaluate("stage12", 1, cases)
    rows = {row["id"]: row for row in result["rows"]}
    assert rows["E01"]["correct"] is True and rows["G05"]["correct"] is False
    assert rows["G05"]["route_ok"] is True and rows["G05"]["tools_ok"] is True  # simple concept, no tools
    assert rows["E01"]["route_ok"] is False and rows["E01"]["failure_category"] is None  # misrouted but judged correct
    assert rows["P06"]["failure_category"] == "misroute"
    assert result["summary"]["cases"] == 3 and result["summary"]["correct"] == round(1 / 3, 4)
    assert (tmp_path / "results" / "stage12_run1.json").is_file() and (tmp_path / "traces" / "stage12_run1.jsonl").is_file()
    assert any(call["kind"] == "structured" and call["schema"] == "Verdict" for call in fake.calls)


def row(**overrides):
    base = {"correct": False, "route_ok": True, "route_predicted": "policy", "complexity_predicted": "predictable",
            "retrieved_sources": ["a.md"], "tool_errors": [], "tools_ok": True, "tools_called": ["search_policies"],
            "answer": "Some confident answer.", "status": "ok"}
    return {**base, **overrides}


@pytest.mark.parametrize("overrides,case,expected", [
    ({"correct": True}, {}, None),
    ({"route_ok": False}, {}, "misroute"),
    ({}, {"source": "b.md"}, "retrieval miss"),
    ({"tool_errors": [{"name": "get_alert", "args": {"alert_id": "ALT-101"}, "output_preview": "{'error': 'No synthetic alert'}"}]}, {}, "bad arguments"),
    ({"tools_ok": False}, {}, "wrong tool"),
    ({"answer": "Could you please specify the alert?"}, {}, "gave up"),
    ({"answer": None, "status": "error"}, {}, "gave up"),
    ({}, {}, "hallucination"),
])
def test_failure_categories(overrides, case, expected):
    full_case = {"route": "policy", "complexity": "predictable", "tools": ["search_policies"], "should_abstain": False, **case}
    assert run_eval.categorize(row(**overrides), full_case)[0] == expected


def test_abstain_cases_do_not_count_expected_tool_errors_as_bad_arguments():
    error_row = row(tool_errors=[{"name": "get_alert", "args": {"alert_id": "ALT-099"}, "output_preview": "{'error': 'none'}"}])
    case = {"route": "policy", "complexity": "predictable", "tools": ["get_alert"], "should_abstain": True}
    assert run_eval.categorize(error_row, case)[0] == "hallucination"


def test_spread_aggregate_and_fix_comparison():
    assert run_eval.spread([0.5, 0.7, 0.6]) == {"mean": 0.6, "sd": 0.1, "min": 0.5, "max": 0.7, "n": 3}
    def run(version, n, correct):
        rows = [{"id": f"c{i}", "correct": value} for i, value in enumerate(correct)]
        summary = {metric: 0.5 for metric in run_eval.METRICS} | {"failure_categories": {"misroute": correct.count(False)}}
        return {"version": version, "run": n, "summary": summary, "rows": rows}
    results = {"stage12": {n: run("stage12", n, [True, False, False]) for n in (1, 2, 3)},
               "stage13": {1: run("stage13", 1, [True, True, False]), 2: run("stage13", 2, [True, True, True]),
                           3: run("stage13", 3, [True, True, False])}}
    table = run_eval.aggregate(results)
    assert table["stage12"]["failure_categories_total"] == {"misroute": 6}
    assert table["stage13"]["cases_inconsistent_across_runs"] == 1
    comparison = run_eval.compare(results, "stage12", "stage13")
    assert comparison["fixed"] == ["c1"] and comparison["broken"] == []


def test_called_tools_counts_workflow_retrieval_as_a_policy_search():
    records = [{"tool_calls": [{"name": "get_alert"}], "events": [{"event": "retrieval", "via": "retrieve", "sources": ["x.md"]}]}]
    assert run_eval.called_tools(records) == ["get_alert", "search_policies"]
    assert run_eval.retrieved_sources(records) == ["x.md"]


def test_hand_grading_sheet_is_blind(monkeypatch, tmp_path):
    monkeypatch.setattr(run_eval, "REVIEW_SHEET", tmp_path / "sheet.json")
    rows = [{"id": case["id"], "input": case["input"], "answer": f"answer {case['id']}", "correct": True, "judge_reason": "x"}
            for case in run_eval.load_cases()]
    results = {version: {1: {"rows": rows}} for version in ("stage03", "stage05", "stage10", "stage12")}
    run_eval.build_hand_grading_sheet(results)
    sheet = json.loads((tmp_path / "sheet.json").read_text())
    assert len(sheet["items"]) == 20 and {item["version"] for item in sheet["items"]} == {"stage03", "stage05", "stage10", "stage12"}
    assert all("correct" not in item and "judge_reason" not in item and item["human_correct"] is None for item in sheet["items"])


class APIConnectionError(Exception):
    """Stands in for openai.APIConnectionError (only the class name matters to the harness)."""


def flaky_fake(failures: int, error=APIConnectionError):
    state = {"left": failures}
    base = judged_fake()

    def respond(messages, tools):
        if state["left"] > 0:
            state["left"] -= 1
            raise error("Connection error.")
        return AIMessage(content="ALT-004 uses port 8448.")

    return FakeChat(respond=respond, structured=base.structured, fake_model_name="gpt-4.1-mini-fake")


def isolate_results(monkeypatch, tmp_path):
    monkeypatch.setattr(run_eval, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(run_eval, "TRACE_DIR", tmp_path / "traces")
    monkeypatch.setattr(run_eval, "ROOT", tmp_path)
    monkeypatch.setattr(run_eval, "INFRA_BACKOFF_S", (0, 0, 0))
    monkeypatch.setenv("CYBERTRIAGE_ACTION_LOG", str(tmp_path / "actions.jsonl"))


def test_a_transient_api_failure_is_retried_and_the_run_saved(monkeypatch, tmp_path):
    isolate_results(monkeypatch, tmp_path)
    install(monkeypatch, flaky_fake(failures=1), ("app.nodes", "app.planning", "app.llm"))
    cases = [case for case in run_eval.load_cases() if case["id"] == "G05"]
    result = run_eval.evaluate("stage12", 1, cases)
    assert result["rows"][0]["infrastructure_retries"] == 1 and result["rows"][0]["status"] == "ok"
    assert (tmp_path / "results" / "stage12_run1.json").is_file()


def test_a_persistent_api_failure_aborts_without_saving(monkeypatch, tmp_path):
    isolate_results(monkeypatch, tmp_path)
    install(monkeypatch, flaky_fake(failures=99), ("app.nodes", "app.planning", "app.llm"))
    cases = [case for case in run_eval.load_cases() if case["id"] == "G05"]
    with pytest.raises(run_eval.InfrastructureError):
        run_eval.evaluate("stage12", 1, cases)
    assert not (tmp_path / "results" / "stage12_run1.json").exists()
    # a later attempt moves the partial trace aside instead of appending to it
    install(monkeypatch, flaky_fake(failures=0), ("app.nodes", "app.planning", "app.llm"))
    run_eval.evaluate("stage12", 1, cases)
    assert list((tmp_path / "traces" / "aborted").glob("stage12_run1_*.jsonl"))
    assert len((tmp_path / "traces" / "stage12_run1.jsonl").read_text().splitlines()) == 1


def test_ordinary_errors_are_scored_as_system_failures_not_retried(monkeypatch, tmp_path):
    isolate_results(monkeypatch, tmp_path)
    install(monkeypatch, flaky_fake(failures=1, error=ValueError), ("app.nodes", "app.planning", "app.llm"))
    cases = [case for case in run_eval.load_cases() if case["id"] == "G05"]
    row = run_eval.evaluate("stage12", 1, cases)["rows"][0]
    assert row["infrastructure_retries"] == 0 and row["status"] == "error" and row["correct"] is False
