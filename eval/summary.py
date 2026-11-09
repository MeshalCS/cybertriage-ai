"""Summarise a JSONL trace log written by app.monitor.run_traced (Stage 12).

    python eval/summary.py                      # eval/traces.jsonl
    python eval/summary.py eval/traces/stage12_hybrid_<UTC>.jsonl [--json]

Prints runs, error rate, p50/p95 latency, mean cost, top 3 tools, route distribution, and
the slowest node and most expensive request found in the log. Percentiles use the
nearest-rank method (p95 of 30 runs is the 29th smallest value).
"""
import argparse
import json
import math
from collections import Counter
from pathlib import Path

DEFAULT_LOG = Path(__file__).resolve().parent / "traces.jsonl"


def load_traces(path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(pct / 100 * len(ordered)) - 1)]


def summarize(runs: list[dict]) -> dict:
    latencies = [run["latency_s"] for run in runs if run.get("latency_s") is not None]
    costs = [run["cost_usd"] for run in runs if run.get("cost_usd") is not None]
    statuses = Counter(run.get("status") for run in runs)
    tools = Counter(call["name"] for run in runs for call in run.get("tool_calls", []))
    node_max, node_total = {}, Counter()
    for run in runs:
        for node, timing in (run.get("node_timings") or {}).items():
            node_total[node] += timing["total_s"]
            if timing["max_s"] > node_max.get(node, (0, None))[0]:
                node_max[node] = (timing["max_s"], run["run_id"])
    # A "leaf" node has no recorded child (planner/executor/agent is a leaf; planner is not).
    leaves = [node for node in node_max if not any(other.startswith(node + "/") for other in node_max)]
    slowest_leaf = max(leaves, key=lambda node: node_max[node][0]) if leaves else None
    slowest_top = max((node for node in node_max if "/" not in node), key=lambda node: node_max[node][0], default=None)
    priced = [run for run in runs if run.get("cost_usd") is not None]
    expensive = max(priced, key=lambda run: run["cost_usd"]) if priced else None
    return {
        "runs": len(runs),
        "requests": sum(not run.get("resume") for run in runs),
        "resumes": sum(bool(run.get("resume")) for run in runs),
        "status_counts": dict(statuses),
        "error_rate": round(statuses.get("error", 0) / len(runs), 4) if runs else None,
        "latency_p50_s": percentile(latencies, 50),
        "latency_p95_s": percentile(latencies, 95),
        "mean_cost_usd": round(sum(costs) / len(costs), 6) if costs else None,
        "total_cost_usd": round(sum(costs), 6) if costs else None,
        "runs_with_incomplete_usage": sum(not run.get("usage_complete") for run in runs),
        "top_tools": tools.most_common(3),
        "route_distribution": dict(Counter(run.get("route") or "none" for run in runs)),
        "complexity_distribution": dict(Counter(run.get("complexity") or "none" for run in runs)),
        "slowest_node": {"node": slowest_leaf, "max_s": node_max[slowest_leaf][0], "run_id": node_max[slowest_leaf][1],
                         "total_s_all_runs": round(node_total[slowest_leaf], 3)} if slowest_leaf else None,
        "slowest_top_level_node": {"node": slowest_top, "max_s": node_max[slowest_top][0], "run_id": node_max[slowest_top][1]}
        if slowest_top else None,
        "most_time_overall": [(node, round(seconds, 3)) for node, seconds in node_total.most_common(5) if node in leaves][:3],
        "most_expensive_run": {"run_id": expensive["run_id"], "input": expensive["input"][:200], "cost_usd": expensive["cost_usd"],
                               "tokens_in": expensive.get("tokens_in"), "tokens_out": expensive.get("tokens_out"),
                               "complexity": expensive.get("complexity"), "latency_s": expensive.get("latency_s")} if expensive else None,
        "errors": [{"run_id": run["run_id"], "input": run["input"][:200], "error": run.get("error")}
                   for run in runs if run.get("status") == "error"],
    }


def format_summary(summary: dict) -> str:
    lines = [
        f"runs: {summary['runs']} ({summary['requests']} requests, {summary['resumes']} resumes)  status: {summary['status_counts']}",
        f"error rate: {summary['error_rate']}",
        f"latency p50 / p95: {summary['latency_p50_s']} s / {summary['latency_p95_s']} s",
        f"mean cost per run: {summary['mean_cost_usd']} USD (total {summary['total_cost_usd']} USD; "
        f"{summary['runs_with_incomplete_usage']} runs with incomplete usage)",
        "top 3 tools: " + ", ".join(f"{name} ({count})" for name, count in summary["top_tools"]),
        f"route distribution (intent): {summary['route_distribution']}",
        f"complexity distribution: {summary['complexity_distribution']}",
        f"slowest node (single run): {summary['slowest_node']}",
        f"slowest top-level node: {summary['slowest_top_level_node']}",
        f"most total time (leaf nodes): {summary['most_time_overall']}",
        f"most expensive request: {summary['most_expensive_run']}",
        f"errors: {summary['errors'] or 'none'}",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", nargs="?", default=str(DEFAULT_LOG))
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    args = parser.parse_args()
    summary = summarize(load_traces(args.path))
    print(json.dumps(summary, indent=2) if args.json else format_summary(summary))


if __name__ == "__main__":
    main()
