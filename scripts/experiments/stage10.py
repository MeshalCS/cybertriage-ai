"""Stage 10 headline experiment: direct vs workflow vs agent vs hybrid on the same 30 requests."""
from collections import Counter
from pathlib import Path

from app.graph import ARCHITECTURE_ROUTES, build_architecture_versions
from scripts.experiments.charts import scatter_svg
from scripts.experiments.common import ROOT, measured_invoke, persist_live, read_json, strip_private, sum_usage, table

INPUTS = "eval/stage10_requests.json"
FIGURE = ROOT / "notes" / "figures" / "stage10_success_vs_cost.svg"
CLASSES = ("simple", "predictable", "complex")
RECURSION_LIMIT = 60


def check_groups(answer: str | None, groups: list[list[str]]) -> list[bool]:
    lowered = (answer or "").lower()
    return [any(option.lower() in lowered for option in group) for group in groups]


def run_versions(data: dict) -> list[dict]:
    rows = []
    for version, graph in build_architecture_versions().items():
        for case in data["requests"]:
            row = measured_invoke(graph, case["request"], {}, recursion_limit=RECURSION_LIMIT)
            checks = check_groups(row["answer"], case["checks"])
            complexity = row["_result"].get("complexity")
            rows.append({
                "version": version,
                "id": case["id"],
                "class": case["class"],
                **strip_private(row),
                "complexity_predicted": complexity,
                "route": ARCHITECTURE_ROUTES.get(complexity) if version == "hybrid" else None,
                "checks_passed": sum(checks),
                "checks_total": len(checks),
                "task_success": all(checks),
                "task_success_student": None,
                "tool_call_count": len(row["tool_calls_all"]),
            })
    return rows


def version_summary(rows: list[dict]) -> dict:
    usage = sum_usage(rows)
    count = len(rows)
    summary = {
        "requests": count,
        "task_success_rate": round(sum(row["task_success"] for row in rows) / count, 3),
        "by_class": {
            cls: round(sum(row["task_success"] for row in rows if row["class"] == cls) / max(1, sum(row["class"] == cls for row in rows)), 3)
            for cls in CLASSES
        },
        "mean_tokens": round(usage["total_tokens"] / count, 1) if usage["total_tokens"] is not None else None,
        "mean_latency_seconds": round(sum(row["latency_seconds"] for row in rows) / count, 3),
        "mean_cost_usd": round(usage["cost_usd"] / count, 7) if usage["cost_usd"] is not None else None,
        "cost_per_1000_requests_usd": round(usage["cost_usd"] / count * 1000, 3) if usage["cost_usd"] is not None else None,
        "mean_llm_calls": round(usage["llm_calls"] / count, 2),
        "tool_calls": sum(row["tool_call_count"] for row in rows),
        "errors": sum(1 for row in rows if row.get("error")),
        "usage": usage,
    }
    for cls in CLASSES:
        class_rows = [row for row in rows if row["class"] == cls]
        class_usage = sum_usage(class_rows)
        summary.setdefault("by_class_mean_tokens", {})[cls] = (
            round(class_usage["total_tokens"] / len(class_rows), 1) if class_usage["total_tokens"] is not None else None
        )
        summary.setdefault("by_class_mean_latency", {})[cls] = round(sum(row["latency_seconds"] for row in class_rows) / len(class_rows), 3)
    return summary


def routing_summary(rows: list[dict]) -> dict:
    hybrid = [row for row in rows if row["version"] == "hybrid"]
    confusion = {cls: Counter() for cls in CLASSES}
    for row in hybrid:
        confusion[row["class"]][row["complexity_predicted"] or "none"] += 1
    by_id = {}
    for row in rows:
        by_id.setdefault(row["id"], {})[row["version"]] = row
    misroutes = []
    for row in hybrid:
        if row["complexity_predicted"] != row["class"]:
            direction = "too simple" if CLASSES.index(row["complexity_predicted"]) < CLASSES.index(row["class"]) else "too complex"
            misroutes.append({"id": row["id"], "class": row["class"], "predicted": row["complexity_predicted"], "direction": direction,
                              "hybrid_success": row["task_success"], "hybrid_tokens": row["usage"]["total_tokens"],
                              "hybrid_latency": row["latency_seconds"]})
    hybrid_lost = [
        {"id": case_id, "class": pair["hybrid"]["class"], "route": pair["hybrid"]["route"],
         "won_by": [v for v in ("direct", "workflow", "agent") if pair[v]["task_success"]]}
        for case_id, pair in by_id.items()
        if not pair["hybrid"]["task_success"] and any(pair[v]["task_success"] for v in ("direct", "workflow", "agent"))
    ]
    return {
        "accuracy": round(sum(row["complexity_predicted"] == row["class"] for row in hybrid) / len(hybrid), 3),
        "confusion": {cls: dict(counter) for cls, counter in confusion.items()},
        "misroutes": misroutes,
        "hybrid_failed_where_another_version_succeeded": hybrid_lost,
    }


def write_chart(summaries: dict) -> bool:
    """Draw success vs cost. Returns False (no chart) if any cost is unmeasured; nothing is estimated."""
    if any(s["cost_per_1000_requests_usd"] is None for s in summaries.values()):
        return False
    FIGURE.parent.mkdir(parents=True, exist_ok=True)
    points = [
        {"label": version, "x": s["cost_per_1000_requests_usd"], "y": s["task_success_rate"] * 100,
         "detail": f"{s['task_success_rate'] * 100:.0f}% · ${s['cost_per_1000_requests_usd']:.2f} / 1k · {s['mean_latency_seconds']:.1f} s",
         "tooltip": (f"{version}: task success {s['task_success_rate'] * 100:.0f}%, ${s['cost_per_1000_requests_usd']:.2f} per 1,000 "
                     f"requests, mean latency {s['mean_latency_seconds']:.1f} s, {s['mean_tokens']:.0f} tokens/request")}
        for version, s in summaries.items()
    ]
    FIGURE.write_text(scatter_svg(
        points,
        title="Task success vs cost: four architectures, same 30 requests",
        subtitle="Stage 10 · gpt-4.1-mini · one live run · automatic task-success checks",
        x_label="Cost per 1,000 requests (USD, measured tokens × list price)",
        y_label="Task success (%)",
        x_format=lambda value: f"${value:.2f}",
    ), encoding="utf-8")
    return True


def run() -> Path:
    data = read_json(INPUTS)
    rows = run_versions(data)
    summaries = {version: version_summary([row for row in rows if row["version"] == version])
                 for version in ("direct", "workflow", "agent", "hybrid")}
    routing = routing_summary(rows)
    chart_written = write_chart(summaries)
    lines = ["# Stage 10 — Four Architectures on the Same 30 Requests", ""]
    lines.append(table(["Version", "Task success (auto)", "Simple", "Predictable", "Complex", "Mean tokens/request",
                        "Mean latency (s)", "Mean cost/request (USD)", "Cost per 1k requests (USD)", "Mean LLM calls", "Tool calls", "Errors"],
                       [[v, s["task_success_rate"], s["by_class"]["simple"], s["by_class"]["predictable"], s["by_class"]["complex"],
                         s["mean_tokens"], s["mean_latency_seconds"], s["mean_cost_usd"], s["cost_per_1000_requests_usd"],
                         s["mean_llm_calls"], s["tool_calls"], s["errors"]] for v, s in summaries.items()]))
    lines += ["", "![Task success vs cost](../../notes/figures/stage10_success_vs_cost.svg)" if chart_written
              else "Chart not drawn: a cost value was not measured.", "",
              "## Mean tokens per request by class", ""]
    lines.append(table(["Version", "Simple", "Predictable", "Complex"],
                       [[v, s["by_class_mean_tokens"]["simple"], s["by_class_mean_tokens"]["predictable"], s["by_class_mean_tokens"]["complex"]]
                        for v, s in summaries.items()]))
    lines += ["", "## Hybrid routing", "", f"Complexity routing accuracy: {routing['accuracy']}", ""]
    lines.append(table(["Labelled class", *CLASSES], [[cls, *(routing["confusion"][cls].get(p, 0) for p in CLASSES)] for cls in CLASSES]))
    lines += ["", "Misroutes:", ""]
    lines += [f"- {m['id']} ({m['class']} → {m['predicted']}, {m['direction']}): hybrid success {m['hybrid_success']}, "
              f"{m['hybrid_tokens']} tokens, {m['hybrid_latency']} s" for m in routing["misroutes"]] or ["- none"]
    lines += ["", "Requests the hybrid failed but another version passed:", ""]
    lines += [f"- {item['id']} ({item['class']}, routed to {item['route']}): passed by {', '.join(item['won_by'])}"
              for item in routing["hybrid_failed_where_another_version_succeeded"]] or ["- none"]
    lines += ["", "## Per request", ""]
    by_id = {}
    for row in rows:
        by_id.setdefault(row["id"], {})[row["version"]] = row
    lines.append(table(["Request", "Class", "direct", "workflow", "agent", "hybrid (route)"],
                       [[case_id, pair["direct"]["class"],
                         *(f"{'pass' if pair[v]['task_success'] else 'fail'} {pair[v]['checks_passed']}/{pair[v]['checks_total']} · {pair[v]['usage']['total_tokens']} tok"
                           for v in ("direct", "workflow", "agent")),
                         f"{'pass' if pair['hybrid']['task_success'] else 'fail'} {pair['hybrid']['checks_passed']}/{pair['hybrid']['checks_total']} · "
                         f"{pair['hybrid']['usage']['total_tokens']} tok ({pair['hybrid']['route']})"] for case_id, pair in by_id.items()]))
    usage_total = sum_usage(rows)
    lines += ["", f"Measured usage for the experiment: {usage_total}", "",
              "Task success is an automatic check against facts from data/alerts.json and data/policies; "
              "`task_success_student` is left for review in the raw JSON."]
    payload = {"summary": {"versions": summaries, "routing": routing}, "rows": rows, "usage_total": usage_total,
               "figure": str(FIGURE.relative_to(ROOT)) if chart_written else None, "errors": [row["error"] for row in rows if row.get("error")]}
    return persist_live(10, data["experiment"], payload, "\n".join(lines) + "\n", INPUTS)
