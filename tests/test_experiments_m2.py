import json
"""Offline checks of the Stage 6+ experiment runners (fake model, no API calls)."""
import re

from langchain_core.messages import AIMessage

from app.nodes import IntentClassification
from app.usage import UsageCollector, call_cost_usd, price_for
from scripts.experiments import common, stage06
from tests.fakes import FakeChat, human_texts, install


def recalling_fake():
    def respond(messages, tools):
        humans = human_texts(messages)
        earlier = " ".join(humans[:-1])
        name = re.search(r"my name is (\w+)", earlier, re.I)
        return AIMessage(content=f"Known: {name.group(1) if name else 'nothing'}; ALT-002 on SYNTH-ID-001" if "ALT-002" in earlier else
                         f"Known: {name.group(1) if name else 'nothing'}")

    return FakeChat(respond=respond, structured=lambda schema, messages: IntentClassification(intent="general"))


def test_four_turn_conditions_record_recall_per_condition(monkeypatch):
    install(monkeypatch, recalling_fake())
    data = common.read_json(stage06.INPUTS)
    rows, snapshot = stage06.run_four_turn_conditions(data, "test")
    assert [row["condition"] for row in rows].count("same_thread") == 4
    turn4 = {row["condition"]: row for row in rows if row["turn"] == 4}
    assert turn4["same_thread"]["recall_checks"]["name"] is True
    assert turn4["no_checkpointer"]["recall_checks"]["name"] is False
    assert turn4["new_thread_per_turn"]["recall_checks"]["name"] is False
    assert snapshot["message_count"] == 6 and snapshot["state_history_length"] > 0
    assert all("_result" not in row for row in rows)


def test_trimming_rows_cap_history_only_when_enabled(monkeypatch):
    install(monkeypatch, recalling_fake())
    data = common.read_json(stage06.INPUTS)
    rows = stage06.run_trimming(data, "test")
    trimmed = [row for row in rows if row["setting"] == "trimmed"]
    untrimmed = [row for row in rows if row["setting"] == "untrimmed"]
    assert len(trimmed) == len(untrimmed) == 15
    assert max(row["max_history_messages_sent"] for row in trimmed) <= 20
    assert untrimmed[-1]["max_history_messages_sent"] == 29
    assert untrimmed[-1]["recall_checks"]["name"] is True  # turn 1 is still in the untrimmed history
    assert trimmed[-1]["recall_checks"]["name"] is False  # turn 1 was trimmed away


def test_usage_summary_is_none_when_usage_is_missing():
    collector = UsageCollector()
    collector.calls = [{"usage_reported": True, "input_tokens": 10, "output_tokens": 5, "cached_input_tokens": 0, "model": "gpt-4.1-mini-2025-04-14"},
                       {"usage_reported": False}]
    assert collector.summary()["input_tokens"] is None
    collector.calls = collector.calls[:1]
    assert collector.summary()["total_tokens"] == 15


def test_cost_uses_the_cached_input_price():
    assert price_for("gpt-4.1-mini-2025-04-14")["output"] == 1.60
    assert price_for("unknown-model") is None
    cost = call_cost_usd("gpt-4.1-mini", 1_000_000, 1_000_000, cached_tokens=500_000)
    assert round(cost, 6) == round(0.5 * 0.40 + 0.5 * 0.10 + 1.60, 6)


def test_fact_checks_and_citations():
    assert common.fact_checks("Your name is Sara", {"name": ["sara"], "team": ["identity"]}) == {"name": True, "team": False}
    assert common.cited_sources("See [escalation_policy.md] and [triage_sla.md].") == ["escalation_policy.md", "triage_sla.md"]


def test_stage07_runner_checks_isolation_and_correction(monkeypatch, tmp_path):
    from scripts.experiments import stage07
    from tests.test_stage07 import memory_fake

    captured = {}

    def fake_persist(stage, experiment_id, payload, markdown, inputs_file):
        captured.update(stage=stage, payload=payload, markdown=markdown)
        return tmp_path / "stage07.json"

    install(monkeypatch, memory_fake())
    monkeypatch.setattr(stage07, "persist_live", fake_persist)
    stage07.run()
    summary = captured["payload"]["summary"]
    assert captured["stage"] == 7
    assert summary["final_profile_checks"]["analyst-a"]["stored_reviewed_alerts"] == ["ALT-002", "ALT-009", "ALT-011"]
    assert summary["isolation"]["analyst-b"]["other_analyst_facts_in_stored_profile"] == []
    assert summary["remember_calls"] == len(captured["payload"]["rows"]) + 1


def test_stage08_runner_scores_versions_chunk_sizes_and_routing(monkeypatch, tmp_path, offline_rag):
    import json as _json
    import re as _re

    from langchain_core.messages import ToolMessage

    from app.nodes import AnalystProfile, IntentClassification, PolicyAwareIntentClassification
    from scripts.experiments import stage08
    from tests.fakes import tool_call

    def structured(schema, messages):
        if schema is AnalystProfile:
            return AnalystProfile()
        if schema is PolicyAwareIntentClassification:
            return PolicyAwareIntentClassification(intent="policy")
        return IntentClassification(intent="general")

    def respond(messages, tools):
        names = [tool.name for tool in tools] if tools else []
        results = [m for m in messages if isinstance(m, ToolMessage)]
        if "search_policies" in names and not results:
            return tool_call("search_policies", {"query": messages[-1].content}, "s1")
        if results:
            source = _json.loads(results[0].content)[0]["source"]
            return AIMessage(content=f"Per policy [{source}].")
        found = _re.search(r"\[([a-z_]+\.md)\]", messages[0].content)
        return AIMessage(content=f"Answer [{found.group(1)}]." if found else "I do not know.")

    captured = {}
    monkeypatch.setattr(stage08, "persist_live", lambda stage, eid, payload, md, inputs: captured.update(payload=payload, md=md) or tmp_path / "stage08_live_X.json")
    monkeypatch.setattr(stage08, "append_ledger", lambda *args, **kwargs: None)
    monkeypatch.setattr(stage08, "REVIEW_DIR", tmp_path)
    install(monkeypatch, FakeChat(respond=respond, structured=structured))
    stage08.run()
    summary = captured["payload"]["summary"]
    versions = summary["versions"]
    assert set(versions) == {"no_rag", "workflow_rag", "agentic_rag"}
    assert versions["no_rag"]["hit_rate_at_4"] is None and versions["workflow_rag"]["routed_to_policy"] == 15
    assert versions["agentic_rag"]["search_policies_calls"] == 15
    assert set(summary["chunk_sizes"]) == {"400", "800", "1600"}
    assert summary["chunk_sizes"]["400"]["chunks_in_index"] > summary["chunk_sizes"]["1600"]["chunks_in_index"]
    sheet = _json.loads((tmp_path / "stage08_groundedness.json").read_text())
    assert len(sheet["items"]) == 30 and all(item["groundedness"] is None for item in sheet["items"])
    assert summary["routing"]["policy_questions_total"] == 18


def test_stage09_runner_compares_versions_and_writes_a_plan_trace(monkeypatch, tmp_path, offline_rag):
    from scripts.experiments import stage09
    from tests.test_stage09 import PLANNING_MODULES, planning_fake

    captured = {}
    monkeypatch.setattr(stage09, "persist_live", lambda stage, eid, payload, md, inputs: captured.update(payload=payload, md=md) or tmp_path / "x.json")
    monkeypatch.setattr(stage09, "TRACE_PATH", tmp_path / "trace.md")
    monkeypatch.setattr(stage09, "ROOT", tmp_path)
    install(monkeypatch, planning_fake(), PLANNING_MODULES)
    stage09.run()
    summary = captured["payload"]["summary"]
    assert summary["react_agent"]["requests"] == summary["planner"]["requests"] == 8
    planner_rows = [row for row in captured["payload"]["rows"] if row["version"] == "planner"]
    assert all(len(row["executed_steps"]) == 2 for row in planner_rows)
    assert all(row["plan_complete_student"] is None for row in planner_rows)
    trace = (tmp_path / "trace.md").read_text()
    assert "`planner`" in trace and "`replanner`" in trace
    assert captured["payload"]["usage_total"]["llm_calls"] > 0


def test_stage10_runner_summarises_four_versions_and_draws_the_chart(monkeypatch, tmp_path, offline_rag):
    from app.nodes import AnalystProfile, Complexity, PolicyAwareIntentClassification
    from app.planning import Decision, Plan
    from scripts.experiments import stage10

    def structured(schema, messages):
        text = messages[-1].content
        if schema is Complexity:
            level = "simple" if text.startswith(("What is", "Why", "Explain", "What does")) else (
                "complex" if len(text) > 80 else "predictable")
            return Complexity(level=level)
        if schema is PolicyAwareIntentClassification:
            return PolicyAwareIntentClassification(intent="alert_explanation")
        if schema is Plan:
            return Plan(steps=["one step"])
        if schema is Decision:
            return Decision(done=True, final_answer="ALT-001 ALT-006 SYNTH-WS-001")
        return AnalystProfile()

    captured = {}
    monkeypatch.setattr(stage10, "persist_live", lambda stage, eid, payload, md, inputs: captured.update(payload=payload, md=md) or tmp_path / "x.json")
    monkeypatch.setattr(stage10, "FIGURE", tmp_path / "figures" / "chart.svg")
    monkeypatch.setattr(stage10, "ROOT", tmp_path)
    install(monkeypatch, FakeChat(respond=lambda messages, tools: AIMessage(content="high SYNTH-FS-002 ALT-014"), structured=structured,
                                  fake_model_name="gpt-4.1-mini-fake"),
            ("app.nodes", "app.planning"))
    stage10.run()
    versions = captured["payload"]["summary"]["versions"]
    assert set(versions) == {"direct", "workflow", "agent", "hybrid"}
    assert all(s["requests"] == 30 for s in versions.values())
    routing = captured["payload"]["summary"]["routing"]
    assert sum(sum(row.values()) for row in routing["confusion"].values()) == 30
    svg = (tmp_path / "figures" / "chart.svg").read_text()
    assert svg.startswith("<svg") and svg.count("<circle") == 8 and "prefers-color-scheme: dark" in svg
    assert all(row["task_success_student"] is None for row in captured["payload"]["rows"])


def test_stage11_runner_measures_approval_requests_from_the_action_log(monkeypatch, tmp_path):
    from scripts.experiments import stage11
    from tests.test_stage11 import MODULES, oversight_fake

    captured = {}
    monkeypatch.setattr(stage11, "persist_live", lambda stage, eid, payload, md, inputs, **kw: captured.update(payload=payload, md=md) or tmp_path / "x.json")
    monkeypatch.setattr(stage11, "run_restart", lambda data, run_id, log_path, hardened=False: {"phases": [], "executed_writes": [],
                                                                               "separate_processes": True, "approval_node_ran": 2})
    install(monkeypatch, oversight_fake(), MODULES)
    stage11.run()
    summary = captured["payload"]["summary"]
    rows = {row["id"]: row for row in captured["payload"]["rows"]}
    assert rows["W01"]["approval_requested"] and rows["W01"]["decisions"] == [{"action": "approve"}]
    assert len(rows["W01"]["executed_writes"]) == 1 and rows["W01"]["target_correct"] is True
    assert summary["missed_approvals_writes_without_approval"] == 0
    assert summary["writes_on_rejected_requests"] == 0
    # This fake planner always plans the same write, so every read request is paused too; the harness
    # must reject those and no write may run for them (the live run measures the real behaviour).
    reads = [row for key, row in rows.items() if key.startswith("R")]
    assert all(row["decisions"] == [{"action": "reject", "reason": stage11.REJECT_REASON}] for row in reads)
    assert all(row["executed_writes"] == [] for row in reads)
    assert len(summary["false_approval_requests"]) == 10


def test_stage11_hardened_runner_blocks_mismatched_writes_before_approval(monkeypatch, tmp_path):
    """Same fake as above (its planner proposes 'Mark ALT-007 as resolved' for every request). With the
    write guard, only W01 - the request that asked for exactly that - reaches approval."""
    from scripts.experiments import stage11
    from tests.test_stage11 import MODULES, oversight_fake

    captured = {}
    monkeypatch.setattr(stage11, "persist_live", lambda stage, eid, payload, md, inputs, **kw: captured.update(payload=payload, md=md, kw=kw, eid=eid) or tmp_path / "x.json")
    monkeypatch.setattr(stage11, "run_restart", lambda data, run_id, log_path, hardened=False: {"phases": [], "executed_writes": [],
                                                                               "separate_processes": True, "approval_node_ran": 2, "hardened": hardened})
    install(monkeypatch, oversight_fake(), MODULES)
    stage11.run("hardened")
    summary, rows = captured["payload"]["summary"], {row["id"]: row for row in captured["payload"]["rows"]}
    assert captured["kw"] == {"name": "stage11_hardened"} and captured["eid"].endswith("-hardened")
    assert captured["payload"]["restart_test"]["hardened"] is True
    assert [rid for rid, row in rows.items() if row["approval_requested"]] == ["W01"]
    assert summary["false_approval_requests"] == [] and summary["wrong_writes_executed"] == 0
    assert "W02" in summary["guard_blocks"] and "R01" in summary["guard_blocks"]
    assert sum(len(row["executed_writes"]) for row in rows.values()) == 1


def test_stage12_runner_traces_requests_and_analyses_the_log(monkeypatch, tmp_path, offline_rag):
    from scripts.experiments import stage12
    from tests.test_stage10 import hybrid_fake

    captured = {}
    (tmp_path / "eval" / "results").mkdir(parents=True)
    monkeypatch.setattr(stage12, "ROOT", tmp_path)
    monkeypatch.setattr(stage12, "TRACE_DIR", tmp_path / "eval" / "traces")
    monkeypatch.setattr(stage12, "persist_live", lambda stage, eid, payload, md, inputs: captured.update(payload=payload, md=md) or tmp_path / "x.json")
    monkeypatch.setenv("CYBERTRIAGE_ACTION_LOG", str(tmp_path / "actions.jsonl"))
    fake = hybrid_fake("simple")
    fake.fake_model_name = "gpt-4.1-mini-fake"
    install(monkeypatch, fake, ("app.nodes", "app.planning"))
    stage12.run()
    payload = captured["payload"]
    assert payload["summary"]["requests"] == 30 and payload["summary"]["trace_summary"]["runs"] == 30
    assert payload["analysis"]["slowest_node"]["node"] and payload["analysis"]["most_expensive"]["run_id"]
    assert all(row["first_run_id"] for row in payload["requests"])
    assert list((tmp_path / "eval" / "results").glob("stage12_summary_*.txt"))


def test_router_heldout_set_is_built_from_earlier_stages_only():
    from collections import Counter

    from scripts.experiments.router_heldout import heldout_cases

    cases = heldout_cases()
    assert Counter(case["set"] for case in cases) == {"stage10": 30, "stage08": 18, "stage11": 10}
    testset_inputs = {json.loads(line)["input"] for line in open("eval/testset.jsonl")}
    assert not testset_inputs & {case["input"] for case in cases}  # no overlap with the Stage 13 test set
