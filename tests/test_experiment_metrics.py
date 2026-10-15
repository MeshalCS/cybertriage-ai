from scripts.run_experiments import (
    compare_tool_calls,
    rebuild_existing_summary,
    render_comparison_table,
    summarize_routing,
    summarize_version,
)


def test_tool_metrics_distinguish_expected_and_extra_calls():
    result = compare_tool_calls(
        [
            {"name": "get_alert", "args": {"alert_id": "ALT-001"}},
            {"name": "get_alert_statistics", "args": {"severity": "high"}},
        ],
        ["get_alert", "get_related_alerts"],
    )

    assert result["tool_call_count"] == 2
    assert result["missing_expected_tools"] == ["get_related_alerts"]
    assert result["unnecessary_tool_calls"] == ["get_alert_statistics"]
    assert result["tool_selection_match"] is False
    assert result["tool_call_order_match"] is False


def test_summary_aggregates_only_recorded_measurements():
    rows = [
        {
            "latency_seconds": 0.2,
            "tool_call_count": 1,
            "quality_score": 4,
            "task_success": True,
            "token_usage": {"total_tokens": 10},
        },
        {
            "latency_seconds": 0.4,
            "tool_call_count": 3,
            "quality_score": 2,
            "task_success": False,
            "token_usage": {"total_tokens": 20},
        },
    ]
    summary = summarize_version(rows)

    assert summary["mean_latency_seconds"] == 0.3
    assert summary["total_tool_calls"] == 4
    assert summary["mean_quality_score"] == 3
    assert summary["task_success_rate"] == 0.5
    assert summary["total_tokens"] == 30


def test_summary_does_not_fill_unreviewed_or_missing_metrics():
    summary = summarize_version(
        [{
            "latency_seconds": 0.1,
            "tool_call_count": 0,
            "quality_score": None,
            "task_success": None,
            "token_usage": {"total_tokens": None},
        }]
    )

    assert summary["mean_quality_score"] is None
    assert summary["task_success_rate"] is None
    assert summary["total_tokens"] is None
    table = render_comparison_table("Test", {"mock": summary})
    assert "pending review" in table
    assert "unavailable" in table


def test_routing_summary_counts_unclassified_cases():
    summary = summarize_routing(
        [
            {"expected_intent": "general", "predicted_intent": "general"},
            {"expected_intent": "investigation", "predicted_intent": "general"},
            {"expected_intent": "alert_statistics", "predicted_intent": None},
        ]
    )

    assert summary["accuracy"] == 1 / 3
    assert summary["confusion_matrix"]["alert_statistics"]["unclassified"] == 1
    assert sum(sum(row.values()) for row in summary["confusion_matrix"].values()) == 3


def test_existing_results_can_be_summarized_without_model_calls(tmp_path):
    results_path = tmp_path / "stage02.json"
    results_path.write_text(
        '{"stage":"stage-02","results":['
        '{"version":"stage-01","actual_response":"answer 1","latency_seconds":0.2,"tool_call_count":0,'
        '"quality_score":4,"task_success":null,"token_usage":{"total_tokens":10}},'
        '{"version":"stage-02","actual_response":"answer 2","latency_seconds":0.4,"tool_call_count":0,'
        '"quality_score":null,"task_success":null,"token_usage":{"total_tokens":null}}]}',
        encoding="utf-8",
    )

    table_path = rebuild_existing_summary(results_path)

    assert table_path.is_file()
    assert "Stage 1 vs Stage 2" not in table_path.read_text(encoding="utf-8")
    assert "stage-02" in table_path.read_text(encoding="utf-8")
    updated = __import__("json").loads(results_path.read_text(encoding="utf-8"))
    assert all(row["status"] == "completed" for row in updated["results"])