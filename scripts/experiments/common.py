"""Shared helpers for the Stage 6+ live experiments.

Every runner stores raw rows (inputs, outputs, tool calls, per-call token usage,
latency, errors) in eval/results/stageNN_live_<UTC>.json, a Markdown summary next to
it, a manifest eval/results/stageNN.json, and appends the measured API cost to
eval/results/cost_ledger.json. Nothing is estimated: if usage metadata is missing the
total is recorded as None.
"""
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage

from app.graph import invoke_with_budget
from app.usage import UsageCollector

ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = ROOT / "eval" / "results"
LEDGER_PATH = RESULTS_DIR / "cost_ledger.json"
RECURSION_LIMIT = 12


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def read_json(relative_path: str) -> dict:
    return json.loads((ROOT / relative_path).read_text(encoding="utf-8"))


def model_name() -> str:
    return os.getenv("OPENAI_MODEL", "gpt-4.1-mini")


def thread_messages(graph, config: dict) -> list:
    if getattr(graph, "checkpointer", None) and (config.get("configurable") or {}).get("thread_id"):
        return list(graph.get_state(config).values.get("messages", []))
    return []


def measured_invoke(graph, text: str, config: dict | None = None, *, context=None, recursion_limit=RECURSION_LIMIT, inputs=None):
    """Invoke one turn and return what happened, measured with callbacks."""
    config = dict(config or {})
    before = len(thread_messages(graph, config))
    collector = UsageCollector()
    run_config = {**config, "callbacks": [*config.get("callbacks", []), collector]}
    started = time.perf_counter()
    result, error = {}, None
    try:
        result = invoke_with_budget(
            graph,
            inputs if inputs is not None else {"messages": [HumanMessage(content=text)]},
            run_config,
            context=context,
            recursion_limit=recursion_limit,
        )
    except Exception as exception:  # recorded, never hidden
        error = {"type": type(exception).__name__, "message": str(exception)}
    latency = round(time.perf_counter() - started, 4)
    messages = list(result.get("messages", []))
    new_messages = messages[before:] if before else messages
    answer = messages[-1].content if messages and isinstance(messages[-1], AIMessage) else None
    return {
        "input": text,
        "answer": answer,
        "intent": result.get("intent"),
        "tool_calls": [
            {"name": call["name"], "args": call["args"]}
            for message in new_messages
            for call in getattr(message, "tool_calls", [])
        ],
        # Every tool execution seen by callbacks, including inside nested graphs (Stage 9 executor).
        "tool_calls_all": [
            {"name": call["name"], "args": call["args"], "node": call["node"], "error": call["error"]}
            for call in collector.tool_calls
        ],
        "new_messages": len(new_messages),
        "thread_messages_after": len(messages) if before or getattr(graph, "checkpointer", None) else None,
        "usage": collector.summary(),
        "llm_calls": collector.calls,
        "latency_seconds": latency,
        "error": error or ({"type": "recursion_limit"} if result.get("error") == "recursion_limit" else None),
        "result_error_flag": result.get("error"),
        "timestamp_utc": utc_now(),
        "_result": result,
    }


def strip_private(row: dict) -> dict:
    return {key: value for key, value in row.items() if not key.startswith("_")}


def fact_checks(text: str | None, checks: dict[str, list[str]]) -> dict[str, bool]:
    """Case-insensitive substring checks; each fact lists acceptable alternatives."""
    lowered = (text or "").lower()
    return {fact: any(option.lower() in lowered for option in options) for fact, options in checks.items()}


def cited_sources(text: str | None) -> list[str]:
    return sorted(set(re.findall(r"\[([A-Za-z0-9_\-]+\.md)\]", text or "")))


def sum_usage(rows: list[dict]) -> dict:
    """Total measured usage over rows that carry a 'usage' summary."""
    usages = [row["usage"] for row in rows if row.get("usage")]
    complete = bool(usages) and all(usage["usage_complete"] for usage in usages)
    total = {"llm_calls": sum(usage["llm_calls"] for usage in usages), "usage_complete": complete}
    for key in ("input_tokens", "output_tokens", "cached_input_tokens", "total_tokens", "cost_usd"):
        values = [usage[key] for usage in usages]
        total[key] = round(sum(values), 6) if complete and all(value is not None for value in values) else None
    return total


def append_ledger(stage: int, results_file: str, usage: dict, note: str = "") -> None:
    """Add one run's measured usage. A file lock makes it safe for experiments running in parallel."""
    import fcntl

    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LEDGER_PATH.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _append_ledger_locked(stage, results_file, usage, note)


def _append_ledger_locked(stage: int, results_file: str, usage: dict, note: str) -> None:
    ledger = json.loads(LEDGER_PATH.read_text(encoding="utf-8")) if LEDGER_PATH.is_file() else {
        "description": "Measured API usage of M2/M3 live experiments (from usage_metadata; not estimated).",
        "entries": [],
    }
    ledger["entries"].append(
        {"stage": f"stage-{stage:02d}", "results_file": results_file, "timestamp_utc": utc_now(), "note": note, **usage}
    )
    # Measured costs and labelled estimates are kept apart; the budget is checked on their sum.
    costs = [(entry.get("cost_usd"), bool(entry.get("estimated_upper_bound"))) for entry in ledger["entries"]]
    measured = round(sum(cost for cost, estimate in costs if cost is not None and not estimate), 6)
    estimated = round(sum(cost for cost, estimate in costs if cost is not None and estimate), 6)
    ledger["total_cost_usd_measured"] = measured
    ledger["total_cost_usd_estimated_upper_bound_added"] = estimated
    ledger["total_cost_usd_including_estimates"] = round(measured + estimated, 6)
    ledger["entries_without_cost"] = sum(cost is None for cost, _ in costs)
    LEDGER_PATH.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")


def persist_live(stage: int, experiment_id: str, payload: dict, markdown: str, inputs_file: str, *, name: str | None = None) -> Path:
    """``name`` (default stageNN) names the result file and manifest, so a variant never replaces a stage's own evidence."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = utc_stamp()
    name = name or f"stage{stage:02d}"
    path = RESULTS_DIR / f"{name}_live_{stamp}.json"
    timestamp = utc_now()
    document = {
        "stage": f"stage-{stage:02d}",
        "experiment_id": experiment_id,
        "timestamp_utc": timestamp,
        "model_name": model_name(),
        "inputs_file": inputs_file,
        **payload,
        "student_review_required": True,
    }
    path.write_text(json.dumps(document, indent=2, default=str) + "\n", encoding="utf-8")
    path.with_suffix(".md").write_text(markdown, encoding="utf-8")
    has_errors = json.dumps(payload.get("errors", [])) != "[]"
    manifest = {
        "stage": f"stage-{stage:02d}",
        "experiment_id": experiment_id,
        "run_status": "COMPLETED_WITH_ERRORS" if has_errors else "COMPLETED_NEEDS_STUDENT_REVIEW",
        "model_name": model_name(),
        "timestamp_utc": timestamp,
        "inputs_file": inputs_file,
        "latest_live_results_file": path.name,
        "latest_live_summary": payload.get("summary", {}),
    }
    (RESULTS_DIR / f"{name}.json").write_text(json.dumps(manifest, indent=2, default=str) + "\n", encoding="utf-8")
    append_ledger(stage, path.name, payload.get("usage_total", {}), experiment_id)
    return path


def table(headers: list[str], rows: list[list]) -> str:
    def cell(value):
        if value is None:
            return "n/a"
        if isinstance(value, float):
            return f"{value:.4g}"
        return str(value).replace("|", "\\|").replace("\n", " ")

    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(cell(value) for value in row) + " |" for row in rows]
    return "\n".join(lines)
