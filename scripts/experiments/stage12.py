"""Stage 12 experiment: run the 30 Stage 10 requests through the traced hybrid, then analyse the log only."""
import json
from pathlib import Path

from langchain_core.messages import HumanMessage
from langgraph.types import Command

from app.graph import build_stage12_graph
from app.monitor import run_traced
from app.state import Context
from eval.summary import format_summary, load_traces, summarize
from scripts.experiments.common import ROOT, persist_live, read_json, utc_stamp

INPUTS = "eval/stage10_requests.json"
TRACE_DIR = ROOT / "eval" / "traces"
REJECT = {"action": "reject", "reason": "experiment: read-only request"}


def check_groups(answer: str | None, groups: list[list[str]]) -> bool:
    lowered = (answer or "").lower()
    return all(any(option.lower() in lowered for option in group) for group in groups)


def usage_from_traces(runs: list[dict]) -> dict:
    complete = all(run.get("usage_complete") for run in runs)
    def total(key):
        values = [run.get(key) for run in runs]
        return sum(values) if complete and all(value is not None for value in values) else None
    tokens_in, tokens_out = total("tokens_in"), total("tokens_out")
    return {"llm_calls": sum(len(run.get("llm_calls", [])) for run in runs), "usage_complete": complete,
            "input_tokens": tokens_in, "output_tokens": tokens_out, "cached_input_tokens": total("tokens_cached"),
            "total_tokens": tokens_in + tokens_out if tokens_in is not None and tokens_out is not None else None,
            "cost_usd": round(total("cost_usd"), 6) if total("cost_usd") is not None else None}


def trace_excerpt(run: dict) -> dict:
    """The fields used to explain a run from its trace, without re-running it."""
    return {key: run.get(key) for key in ("run_id", "input", "status", "error", "complexity", "route", "nodes", "tool_calls",
                                           "events", "llm_calls", "node_timings", "latency_s", "tokens_in", "tokens_out",
                                           "cost_usd", "answer")}


def run() -> Path:
    data = read_json(INPUTS)
    stamp = utc_stamp()
    TRACE_DIR.mkdir(parents=True, exist_ok=True)
    log = TRACE_DIR / f"stage12_hybrid_{stamp}.jsonl"
    graph = build_stage12_graph()
    request_runs = []
    for case in data["requests"]:
        config = {"configurable": {"thread_id": f"s12-{stamp}-{case['id']}"}}
        context = Context(user_id="eval-stage12")
        record = run_traced(graph, {"messages": [HumanMessage(case["request"])]}, config, context, log=log,
                            version="stage-12", recursion_limit=60)
        resumes = 0
        while record["_interrupts"] and resumes < 3:  # read-only requests: any approval request is rejected
            record = run_traced(graph, Command(resume=REJECT), config, context, log=log, version="stage-12", recursion_limit=60)
            resumes += 1
        request_runs.append({"id": case["id"], "class": case["class"], "first_run_id": None, "final_run_id": record["run_id"],
                             "resumes": resumes, "auto_task_success": check_groups(record["answer"], case["checks"])})
    traces = load_traces(log)
    by_input = {}
    for trace in traces:
        if not trace["resume"]:
            by_input[trace["input"]] = trace["run_id"]
    for row, case in zip(request_runs, data["requests"]):
        row["first_run_id"] = by_input.get(case["request"])
    summary = summarize(traces)
    failures = [row for row in request_runs if not row["auto_task_success"]]
    by_id = {trace["run_id"]: trace for trace in traces}
    failure_traces = [{"request_id": row["id"], "class": row["class"], "trace": trace_excerpt(by_id[row["final_run_id"]])} for row in failures]
    analysis = {
        "slowest_node": summary["slowest_node"],
        "slowest_node_trace": trace_excerpt(by_id[summary["slowest_node"]["run_id"]]) if summary["slowest_node"] else None,
        "most_expensive": summary["most_expensive_run"],
        "most_expensive_trace": trace_excerpt(by_id[summary["most_expensive_run"]["run_id"]]) if summary["most_expensive_run"] else None,
        "auto_check_failures": [{"request_id": row["id"], "class": row["class"], "run_id": row["final_run_id"]} for row in failures],
        "failure_traces": failure_traces,
    }
    text = format_summary(summary)
    (ROOT / "eval" / "results" / f"stage12_summary_{stamp}.txt").write_text(
        f"$ python eval/summary.py {log.relative_to(ROOT)}\n{text}\n", encoding="utf-8")
    lines = ["# Stage 12 — Monitoring Experiment", "", f"Trace log: `{log.relative_to(ROOT)}` ({len(traces)} runs)", "",
             "## `eval/summary.py` output", "", "```", text, "```", "",
             f"Automatic task-success failures (Stage 10 checks applied to the traced answers): "
             f"{[(f['request_id'], f['class']) for f in analysis['auto_check_failures']] or 'none'}", ""]
    usage_total = usage_from_traces(traces)
    lines.append(f"Measured usage (from the traces): {usage_total}")
    payload = {"summary": {"trace_summary": summary, "auto_task_success": sum(r["auto_task_success"] for r in request_runs),
                           "requests": len(request_runs)},
               "trace_log": str(log.relative_to(ROOT)), "requests": request_runs, "analysis": analysis,
               "usage_total": usage_total, "errors": summary["errors"]}
    return persist_live(12, "stage12-traces-of-the-30-stage10-requests", payload, "\n".join(lines) + "\n", INPUTS)
