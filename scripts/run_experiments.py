"""Run live experiments and preserve raw, timestamped outputs for review."""
import argparse
import json
import os
import sys
import time
import statistics
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.errors import GraphRecursionError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.graph import (
    build_graph,
    build_prebuilt_agent,
    build_stage02_graph,
    build_stage03_classifier_graph,
    build_stage03_graph,
    build_stage04_graph,
    build_stage05_graph,
    invoke_stage05,
)
from app.nodes import ORIGINAL_INTENT_DESCRIPTIONS, REVISED_INTENT_DESCRIPTIONS

RESULTS_DIR = ROOT / "eval" / "results"
RECURSION_LIMIT = 12
ROUTING_LABELS = (
    "alert_explanation",
    "severity_analysis",
    "alert_statistics",
    "investigation",
    "general",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(relative_path: str) -> dict:
    return json.loads((ROOT / relative_path).read_text(encoding="utf-8"))


def read_jsonl(relative_path: str) -> list[dict]:
    return [
        json.loads(line)
        for line in (ROOT / relative_path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def output_details(result: dict) -> dict:
    messages = result.get("messages", [])
    answer = messages[-1].content if messages else None
    calls = [
        {"name": call["name"], "args": call["args"]}
        for message in messages
        for call in getattr(message, "tool_calls", [])
    ]
    usages = list(result.get("model_usage", []))
    usages.extend(
        dict(message.usage_metadata)
        for message in messages
        if isinstance(message, AIMessage) and message.usage_metadata
    )
    has_structured_router = "intent" in result
    ai_messages = [message for message in messages if isinstance(message, AIMessage)]
    expected_usage_records = len(ai_messages) + len(result.get("model_usage", []))
    complete = (
        not has_structured_router
        and expected_usage_records > 0
        and len(usages) == expected_usage_records
    )
    if has_structured_router:
        usage_status = "partial; structured classifier usage metadata is not exposed"
    elif complete:
        usage_status = "complete"
    elif usages:
        usage_status = "partial; usage metadata was missing for one or more model calls"
    else:
        usage_status = "unavailable; model returned no usage metadata"
    total_tokens = (
        sum(item["total_tokens"] for item in usages)
        if complete and all("total_tokens" in item for item in usages)
        else None
    )
    return {
        "answer": answer,
        "intent": result.get("intent"),
        "tool_calls": calls,
        "tool_call_count": len(calls),
        "token_usage": {
            "status": usage_status,
            "per_call": usages,
            "total_tokens": total_tokens,
        },
        "error": result.get("error"),
    }


def compare_tool_calls(actual_calls: list[dict], expected_tools: list[str]) -> dict:
    actual = Counter(call["name"] for call in actual_calls)
    expected = Counter(expected_tools)
    missing = list((expected - actual).elements())
    extra = list((actual - expected).elements())
    return {
        "tool_selection_match": not missing and not extra,
        "tool_call_order_match": [call["name"] for call in actual_calls] == expected_tools,
        "missing_expected_tools": missing,
        "unnecessary_tool_calls": extra,
        "tool_call_count": len(actual_calls),
    }


def summarize_routing(rows: list[dict]) -> dict:
    predicted_labels = (*ROUTING_LABELS, "unclassified")
    confusion = {
        actual: {predicted: 0 for predicted in predicted_labels}
        for actual in ROUTING_LABELS
    }
    correct = 0
    for row in rows:
        expected = row["expected_intent"]
        predicted = row.get("predicted_intent") or "unclassified"
        if expected not in confusion:
            raise ValueError(f"Unknown expected intent: {expected}")
        if predicted not in predicted_labels:
            predicted = "unclassified"
        confusion[expected][predicted] += 1
        correct += predicted == expected
    return {
        "accuracy": correct / len(rows) if rows else None,
        "correct": correct,
        "total": len(rows),
        "confusion_matrix": confusion,
    }


def summarize_version(rows: list[dict]) -> dict:
    latencies = [row["latency_seconds"] for row in rows if row.get("latency_seconds") is not None]
    tool_counts = [row.get("tool_call_count", 0) for row in rows]
    quality_scores = [row.get("quality_score") for row in rows]
    task_scores = [row.get("task_success") for row in rows]
    token_totals = [row.get("token_usage", {}).get("total_tokens") for row in rows]
    all_tokens = bool(token_totals) and all(value is not None for value in token_totals)
    return {
        "cases": len(rows),
        "mean_latency_seconds": round(statistics.fmean(latencies), 6) if latencies else None,
        "total_tool_calls": sum(tool_counts),
        "mean_tool_calls": round(statistics.fmean(tool_counts), 3) if tool_counts else None,
        "mean_quality_score": (
            round(statistics.fmean(quality_scores), 3)
            if quality_scores and all(value is not None for value in quality_scores)
            else None
        ),
        "task_success_rate": (
            sum(bool(value) for value in task_scores) / len(task_scores)
            if task_scores and all(value is not None for value in task_scores)
            else None
        ),
        "total_tokens": sum(token_totals) if all_tokens else None,
        "unnecessary_tool_calls": sum(
            len(row.get("unnecessary_tool_calls", [])) for row in rows
        ),
    }


def render_comparison_table(title: str, summaries: dict[str, dict]) -> str:
    columns = (
        ("Version", None),
        ("Cases", "cases"),
        ("Mean latency (s)", "mean_latency_seconds"),
        ("Mean quality (1-5)", "mean_quality_score"),
        ("Task success rate", "task_success_rate"),
        ("Tool calls", "total_tool_calls"),
        ("Total tokens", "total_tokens"),
    )
    lines = [f"# {title}", "", "| " + " | ".join(label for label, _ in columns) + " |"]
    lines.append("|" + "|".join("---" for _ in columns) + "|")
    for version, summary in summaries.items():
        values = [version]
        for _, key in columns[1:]:
            value = summary.get(key)
            if value is None:
                label = "unavailable" if key == "total_tokens" else "pending review"
                values.append(label)
            else:
                values.append(str(value))
        lines.append("| " + " | ".join(values) + " |")
    lines.extend(("", "Quality/task-success fields are student-reviewed; unavailable token totals are not estimated."))
    return "\n".join(lines) + "\n"


def render_routing_comparison(summaries: dict[str, dict]) -> str:
    lines = [
        "# Stage 3 Classifier Comparison",
        "",
        "| Description set | Accuracy | Correct | Total |",
        "|---|---:|---:|---:|",
    ]
    for version, summary in summaries.items():
        lines.append(
            f"| {version} | {summary['accuracy']:.3f} | {summary['correct']} | {summary['total']} |"
        )
    for version, summary in summaries.items():
        matrix = summary["confusion_matrix"]
        actual_labels = tuple(matrix)
        predicted_labels = tuple(next(iter(matrix.values())))
        lines.extend(("", f"### {version} confusion matrix", ""))
        lines.append("| Actual \\ Predicted | " + " | ".join(predicted_labels) + " |")
        lines.append("|---|" + "|".join("---:" for _ in predicted_labels) + "|")
        for actual_intent in actual_labels:
            counts = " | ".join(
                str(matrix[actual_intent][predicted]) for predicted in predicted_labels
            )
            lines.append(f"| {actual_intent} | {counts} |")
        lines.append("")
    return "\n".join(lines) + "\n"


def invoke_case(graph, stage: int, text: str, version: str) -> dict:
    started = time.perf_counter()
    error = None
    result = {}
    try:
        inputs = {"messages": [HumanMessage(content=text)]}
        if stage == 5 and version == "stage-05":
            result = invoke_stage05(inputs, recursion_limit=RECURSION_LIMIT)
        else:
            result = graph.invoke(inputs, {"recursion_limit": RECURSION_LIMIT})
    except GraphRecursionError as exception:
        error = {"type": type(exception).__name__, "message": str(exception)}
    except Exception as exception:
        error = {"type": type(exception).__name__, "message": str(exception)}
    elapsed = round(time.perf_counter() - started, 6)
    details = output_details(result)
    details["latency_seconds"] = elapsed
    details["error"] = error or details["error"]
    details["timestamp_utc"] = utc_now()
    return details


def persist(stage: int, experiment_id: str, cases: list[dict], summary: dict | None = None) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = RESULTS_DIR / f"stage{stage:02d}_live_{stamp}.json"
    timestamp = utc_now()
    payload = {
        "stage": f"stage-{stage:02d}",
        "experiment_id": experiment_id,
        "timestamp_utc": timestamp,
        "model_name": os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        "summary": summary or {},
        "results": cases,
        "student_review_required": True,
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    comparison_markdown = (summary or {}).get("comparison_markdown")
    if comparison_markdown:
        path.with_suffix(".md").write_text(comparison_markdown, encoding="utf-8")
    manifest_path = RESULTS_DIR / f"stage{stage:02d}.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["run_status"] = (
            "COMPLETED_WITH_ERRORS"
            if any(row.get("error") for row in cases)
            else "COMPLETED_NEEDS_STUDENT_REVIEW"
        )
        manifest["timestamp_utc"] = timestamp
        manifest["model_name"] = payload["model_name"]
        manifest["latest_live_results_file"] = path.name
        manifest["latest_live_summary"] = {
            key: value
            for key, value in (summary or {}).items()
            if key != "comparison_markdown"
        }
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path


def rebuild_existing_summary(results_path: Path) -> Path:
    path = results_path if results_path.is_absolute() else ROOT / results_path
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload["results"]
    stage = int(payload["stage"].split("-")[-1])
    for row in rows:
        has_run_output = (
            "actual_response" in row
            or "predicted_intent" in row
            or row.get("id") == "S1-MEMORY"
        )
        if has_run_output:
            successful = (
                row.get("first_actual_response") is not None
                and row.get("second_actual_response") is not None
                if row.get("id") == "S1-MEMORY"
                else row.get("error") is None
            )
            row["status"] = "completed" if successful else "error"
    if stage == 1:
        question_rows = [
            row for row in rows if str(row.get("id", "")).startswith("S1-Q")
        ]
        summaries = {"stage-01": summarize_version(question_rows)}
        memory_row = next(
            (row for row in rows if row.get("id") == "S1-MEMORY"), None
        )
        if memory_row:
            summaries["separate_run_memory"] = {
                "runs": 2,
                "first_latency_seconds": memory_row.get("first_latency_seconds"),
                "second_latency_seconds": memory_row.get("second_latency_seconds"),
                "token_usage": "unavailable; not preserved in the initial live record",
                "observation": (
                    "First response addressed Sara; the fresh invocation said no name "
                    "had been given. No cross-run name recall was observed."
                ),
            }
        markdown = render_comparison_table(
            "Stage 1 Five-Question Baseline", {"stage-01": summaries["stage-01"]}
        )
        if memory_row:
            markdown += (
                "\n## Separate-Run Memory Test\n\n"
                "The first response addressed Sara; the fresh invocation said no name "
                "had been given. No cross-run recall was observed. Token metadata for "
                "these two calls was not preserved in the original result record.\n"
            )
    elif stage == 3:
        summaries = {
            version: summarize_routing([row for row in rows if row["version"] == version])
            for version in ("original", "revised")
        }
        markdown = render_routing_comparison(summaries)
    else:
        versions = sorted({row.get("version", f"stage-{stage:02d}") for row in rows})
        summaries = {
            version: summarize_version(
                [
                    row
                    for row in rows
                    if row.get("version", f"stage-{stage:02d}") == version
                ]
            )
            for version in versions
        }
        markdown = render_comparison_table(f"Stage {stage:02d} Experiment Summary", summaries)
    payload["summary"] = summaries
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    path.with_suffix(".md").write_text(markdown, encoding="utf-8")
    manifest_path = RESULTS_DIR / f"stage{stage:02d}.json"
    if path.parent == RESULTS_DIR and manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["run_status"] = (
            "COMPLETED_WITH_ERRORS"
            if any(row.get("status") == "error" for row in rows)
            else "COMPLETED_NEEDS_STUDENT_REVIEW"
        )
        manifest["timestamp_utc"] = payload["timestamp_utc"]
        manifest["model_name"] = payload["model_name"]
        manifest["latest_live_results_file"] = path.name
        manifest["latest_live_summary"] = summaries
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path.with_suffix(".md")


def run_stage01() -> Path:
    data = read_json("eval/stage01_questions.json")
    graph = build_graph()
    rows = []
    for case in data["questions"]:
        actual = invoke_case(graph, 1, case["question"], "stage-01")
        rows.append({
            **case,
            "actual_response": actual["answer"],
            "token_usage": actual["token_usage"],
            "latency_seconds": actual["latency_seconds"],
            "tool_calls": actual["tool_calls"],
            "correctness": None,
            "unsupported_claims": None,
            "error": actual["error"],
            "student_review_required": True,
            "status": "completed" if actual["error"] is None else "error",
        })
    memory = data["separate_run_memory_test"]
    first = invoke_case(graph, 1, memory["first_request"], "stage-01")
    second = invoke_case(graph, 1, memory["second_request_in_a_fresh_invoke"], "stage-01")
    rows.append({
        "id": "S1-MEMORY",
        "first_actual_response": first["answer"],
        "second_actual_response": second["answer"],
        "first_latency_seconds": first["latency_seconds"],
        "second_latency_seconds": second["latency_seconds"],
        "observation": None,
        "student_review_required": True,
        "status": "completed" if first["error"] is None and second["error"] is None else "error",
        "token_usage": {
            "first": first["token_usage"],
            "second": second["token_usage"],
            "total_tokens": (
                first["token_usage"]["total_tokens"] + second["token_usage"]["total_tokens"]
                if first["token_usage"]["total_tokens"] is not None
                and second["token_usage"]["total_tokens"] is not None
                else None
            ),
        },
    })
    summary = {"stage-01": summarize_version([row for row in rows if "latency_seconds" in row])}
    summary["comparison_markdown"] = render_comparison_table("Stage 1 Baseline", summary)
    return persist(1, data["experiment"], rows, summary)


def run_stage02() -> Path:
    data = read_json("eval/stage02_questions.json")
    rows = []
    for version, builder in (("stage-01", build_graph), ("stage-02", build_stage02_graph)):
        graph = builder()
        for case in data["questions"]:
            actual = invoke_case(graph, 2 if version == "stage-02" else 1, case["question"], version)
            rows.append({
                "version": version,
                **case,
                "actual_response": actual["answer"],
                "token_usage": actual["token_usage"],
                "latency_seconds": actual["latency_seconds"],
                "tool_calls": actual["tool_calls"],
                "quality_score": None,
                "error": actual["error"],
                "student_review_required": True,
                "status": "completed" if actual["error"] is None else "error",
            })
    summaries = {
        version: summarize_version([row for row in rows if row["version"] == version])
        for version in ("stage-01", "stage-02")
    }
    summaries["comparison_markdown"] = render_comparison_table("Stage 1 vs Stage 2", summaries)
    return persist(2, data["experiment"], rows, summaries)


def run_stage03() -> Path:
    cases = read_jsonl("eval/routing.jsonl")
    if any(case.get("label_status") != "confirmed" for case in cases):
        raise ValueError(
            "Review the 20 draft labels in eval/routing.jsonl and change each "
            "label_status to 'confirmed' before scoring routing accuracy."
        )
    rows = []
    summaries = {}
    for version, descriptions in (
        ("original", ORIGINAL_INTENT_DESCRIPTIONS),
        ("revised", REVISED_INTENT_DESCRIPTIONS),
    ):
        graph = build_stage03_classifier_graph(descriptions=descriptions)
        predictions = []
        for case in cases:
            actual = invoke_case(graph, 3, case["input"], version)
            predicted = actual["intent"] or "unclassified"
            if predicted not in (*ROUTING_LABELS, "unclassified"):
                predicted = "unclassified"
            predictions.append({"case_id": case["case_id"], "predicted": predicted})
            rows.append({
                "version": version,
                **case,
                "predicted_intent": predicted,
                "correct": predicted == case["expected_intent"],
                "latency_seconds": actual["latency_seconds"],
                "token_usage": actual["token_usage"],
                "error": actual["error"],
                "status": "completed" if actual["error"] is None else "error",
            })
        version_rows = [row for row in rows if row["version"] == version]
        summaries[version] = {
            **summarize_routing(version_rows),
            "predictions": predictions,
        }
    summaries["comparison_markdown"] = render_routing_comparison(summaries)
    path = persist(3, "intent-routing-original-vs-revised-descriptions", rows, summaries)
    return path


def run_stage04() -> Path:
    data = read_json("eval/stage04_requests.json")
    graph = build_stage04_graph()
    rows = []
    for case in data["requests"]:
        actual = invoke_case(graph, 4, case["request"], "stage-04")
        rows.append({
            **case,
            "actual_response": actual["answer"],
            "tool_calls": actual["tool_calls"],
            **compare_tool_calls(actual["tool_calls"], case.get("expected_tools", [])),
            "latency_seconds": actual["latency_seconds"],
            "token_usage": actual["token_usage"],
            "task_success": None,
            "error": actual["error"],
            "student_review_required": True,
            "status": "completed" if actual["error"] is None else "error",
        })
    summaries = {"stage-04": summarize_version(rows)}
    summaries["comparison_markdown"] = render_comparison_table("Stage 4 Tool Results", summaries)
    return persist(4, data["experiment"], rows, summaries)


def run_stage05() -> Path:
    data = read_json("eval/stage05_requests.json")
    versions = (
        ("stage-04", build_stage04_graph),
        ("stage-05", build_stage05_graph),
        ("prebuilt-create-agent", build_prebuilt_agent),
    )
    rows = []
    for version, builder in versions:
        graph = builder()
        for case in data["requests"]:
            actual = invoke_case(graph, 5, case["request"], version)
            rows.append({
                "version": version,
                **case,
                "actual_response": actual["answer"],
                "tool_calls": actual["tool_calls"],
                **compare_tool_calls(actual["tool_calls"], case.get("expected_tools", [])),
                "latency_seconds": actual["latency_seconds"],
                "token_usage": actual["token_usage"],
                "task_success": None,
                "error": actual["error"],
                "student_review_required": True,
                "status": "completed" if actual["error"] is None else "error",
            })
    summaries = {
        version: summarize_version([row for row in rows if row["version"] == version])
        for version in ("stage-04", "stage-05", "prebuilt-create-agent")
    }
    summaries["comparison_markdown"] = render_comparison_table(
        "Stage 4 vs Stage 5 vs create_agent", summaries
    )
    return persist(5, data["experiment"], rows, summaries)


RUNNERS = {1: run_stage01, 2: run_stage02, 3: run_stage03, 4: run_stage04, 5: run_stage05}


def _stage_module_runner(stage: int):
    """Stage 6+ runners live in scripts/experiments/stageNN.py and are imported on demand."""

    def runner() -> Path:
        import importlib

        return importlib.import_module(f"scripts.experiments.stage{stage:02d}").run()

    return runner


M2_M3_STAGES = (6, 7, 8, 9, 10, 11, 12, 13)
RUNNERS.update({stage: _stage_module_runner(stage) for stage in M2_M3_STAGES})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=int, choices=RUNNERS)
    parser.add_argument(
        "--summarize-file",
        type=Path,
        help="Rebuild comparison tables from an existing raw results JSON without model calls",
    )
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    if args.summarize_file:
        table_path = rebuild_existing_summary(args.summarize_file)
        print(f"Comparison table written to {table_path.relative_to(ROOT)}")
        return
    if args.stage is None:
        parser.error("--stage is required unless --summarize-file is provided")
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit(
            "BLOCKED: set OPENAI_API_KEY in .env before running live experiments. "
            "No model responses or scores were generated."
        )
    try:
        output_path = RUNNERS[args.stage]()
    except Exception as error:
        raise SystemExit(f"Experiment failed: {type(error).__name__}: {error}") from error
    print(f"Raw results written to {output_path.relative_to(ROOT)}")
    print("Review answers and subjective scores before reporting them.")


if __name__ == "__main__":
    main()
