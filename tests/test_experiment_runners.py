from pathlib import Path

from scripts import run_experiments


def fake_result(answer="mock answer", intent=None, tool_calls=None, latency=0.25, tokens=10):
    return {
        "answer": answer,
        "intent": intent,
        "tool_calls": tool_calls or [],
        "token_usage": {"status": "complete", "total_tokens": tokens, "per_call": []},
        "latency_seconds": latency,
        "error": None,
    }


def capture_persist(monkeypatch, tmp_path):
    captured = {}

    def persist(stage, experiment_id, rows, summary=None):
        captured.update(stage=stage, experiment_id=experiment_id, rows=rows, summary=summary or {})
        return Path(tmp_path) / f"stage{stage:02d}.json"

    monkeypatch.setattr(run_experiments, "persist", persist)
    return captured


def test_stage01_runner_captures_questions_and_separate_run(monkeypatch, tmp_path):
    captured = capture_persist(monkeypatch, tmp_path)
    monkeypatch.setattr(
        run_experiments,
        "read_json",
        lambda _: {
            "experiment": "stage01-test",
            "questions": [{"id": "Q1", "question": "Explain ALT-001", "expected_behavior": "Use evidence"}],
            "separate_run_memory_test": {
                "first_request": "My name is Sara",
                "second_request_in_a_fresh_invoke": "What name did I give you?",
            },
        },
    )
    monkeypatch.setattr(run_experiments, "build_graph", lambda: object())
    monkeypatch.setattr(
        run_experiments,
        "invoke_case",
        lambda graph, stage, text, version: fake_result(answer=f"observed: {text}"),
    )

    run_experiments.run_stage01()

    assert captured["stage"] == 1
    assert len(captured["rows"]) == 2
    assert captured["rows"][0]["actual_response"] == "observed: Explain ALT-001"
    assert captured["rows"][0]["status"] == "completed"
    assert captured["rows"][1]["id"] == "S1-MEMORY"
    assert captured["rows"][0]["correctness"] is None


def test_stage02_runner_creates_same_input_comparison(monkeypatch, tmp_path):
    captured = capture_persist(monkeypatch, tmp_path)
    monkeypatch.setattr(
        run_experiments,
        "read_json",
        lambda _: {"experiment": "stage02-test", "questions": [{"id": "Q1", "question": "Explain ALT-001"}]},
    )
    monkeypatch.setattr(run_experiments, "build_graph", lambda: object())
    monkeypatch.setattr(run_experiments, "build_stage02_graph", lambda: object())
    monkeypatch.setattr(
        run_experiments,
        "invoke_case",
        lambda graph, stage, text, version: fake_result(answer=version),
    )

    run_experiments.run_stage02()

    assert [row["version"] for row in captured["rows"]] == ["stage-01", "stage-02"]
    assert captured["summary"]["stage-01"]["cases"] == 1
    assert captured["summary"]["stage-02"]["total_tokens"] == 10
    assert captured["summary"]["stage-02"]["mean_quality_score"] is None
    assert "Stage 1 vs Stage 2" in captured["summary"]["comparison_markdown"]


def test_stage03_runner_calculates_accuracy_and_confusion(monkeypatch, tmp_path):
    captured = capture_persist(monkeypatch, tmp_path)
    monkeypatch.setattr(
        run_experiments,
        "read_jsonl",
        lambda _: [{
            "case_id": "R1",
            "input": "What is malware?",
            "expected_intent": "general",
            "label_status": "confirmed",
        }],
    )
    monkeypatch.setattr(
        run_experiments,
        "build_stage03_classifier_graph",
        lambda descriptions=None: object(),
    )
    monkeypatch.setattr(
        run_experiments,
        "invoke_case",
        lambda graph, stage, text, version: fake_result(intent="general"),
    )

    run_experiments.run_stage03()

    for version in ("original", "revised"):
        summary = captured["summary"][version]
        assert summary["accuracy"] == 1.0
        assert summary["confusion_matrix"]["general"]["general"] == 1
        assert summary["total"] == 1
    assert "confusion matrix" in captured["summary"]["comparison_markdown"]


def test_stage04_runner_records_tools_latency_and_ungraded_success(monkeypatch, tmp_path):
    captured = capture_persist(monkeypatch, tmp_path)
    monkeypatch.setattr(
        run_experiments,
        "read_json",
        lambda _: {
            "experiment": "stage04-test",
            "requests": [{"id": "Q1", "request": "Explain ALT-001", "expected_tools": ["get_alert"]}],
        },
    )
    monkeypatch.setattr(run_experiments, "build_stage04_graph", lambda: object())
    monkeypatch.setattr(
        run_experiments,
        "invoke_case",
        lambda graph, stage, text, version: fake_result(
            tool_calls=[{"name": "get_alert", "args": {"alert_id": "ALT-001"}}]
        ),
    )

    run_experiments.run_stage04()

    row = captured["rows"][0]
    assert row["tool_call_count"] == 1
    assert row["tool_selection_match"] is True
    assert row["latency_seconds"] == 0.25
    assert row["task_success"] is None


def test_stage05_runner_compares_three_agent_versions(monkeypatch, tmp_path):
    captured = capture_persist(monkeypatch, tmp_path)
    monkeypatch.setattr(
        run_experiments,
        "read_json",
        lambda _: {
            "experiment": "stage05-test",
            "requests": [{"id": "M1", "request": "Investigate ALT-001", "expected_tools": ["get_alert"]}],
        },
    )
    monkeypatch.setattr(run_experiments, "build_stage04_graph", lambda: object())
    monkeypatch.setattr(run_experiments, "build_stage05_graph", lambda: object())
    monkeypatch.setattr(run_experiments, "build_prebuilt_agent", lambda: object())
    monkeypatch.setattr(
        run_experiments,
        "invoke_case",
        lambda graph, stage, text, version: fake_result(
            answer=version,
            tool_calls=[{"name": "get_alert", "args": {"alert_id": "ALT-001"}}],
        ),
    )

    run_experiments.run_stage05()

    assert [row["version"] for row in captured["rows"]] == [
        "stage-04",
        "stage-05",
        "prebuilt-create-agent",
    ]
    assert set(captured["summary"]) == {
        "stage-04",
        "stage-05",
        "prebuilt-create-agent",
        "comparison_markdown",
    }
    assert "create_agent" in captured["summary"]["comparison_markdown"]
    assert all(row["task_success"] is None for row in captured["rows"])
