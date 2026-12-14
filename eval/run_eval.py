"""Stage 13 evaluation harness.

    python eval/run_eval.py                       # evaluate every version x 3 runs (skips runs already saved), then report
    python eval/run_eval.py --versions stage13    # evaluate one version (3 runs)
    python eval/run_eval.py --report              # rebuild the report from saved results, no model calls

Follows the tutorial's ``evaluate()``: each test case runs through ``run_traced``; the row
records route_ok, tools_ok, extra_calls, an LLM judge's verdict, latency and cost. Additions:
three runs per version with mean and spread; approval decisions for write requests;
automatic fact checks; a rule-based failure category with the evidence for it; resumable runs.
Results: eval/results/stage13/<version>_run<N>.json, traces: eval/traces/stage13/.
"""
import argparse
import hashlib
import json
import os
import random
import statistics
import subprocess
import sys
import time
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from langchain_core.messages import HumanMessage, SystemMessage  # noqa: E402
from langgraph.types import Command  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from app import llm  # noqa: E402
from app.monitor import run_traced  # noqa: E402
from app.state import Context  # noqa: E402
from app.usage import UsageCollector  # noqa: E402

TESTSET = ROOT / "eval" / "testset.jsonl"
RESULTS_DIR = ROOT / "eval" / "results" / "stage13"
TRACE_DIR = ROOT / "eval" / "traces" / "stage13"
REVIEW_SHEET = ROOT / "eval" / "review" / "stage13_hand_grading.json"
RUNS = 3
MAX_DECISIONS = 3
INTENT_MAP_5 = {"policy": "general"}  # the Stage 3/5 taxonomy has no policy intent
CATEGORIES = ("blocked", "misroute", "wrong tool", "bad arguments", "retrieval miss", "hallucination", "gave up")  # blocked: Stage 14+
GAVE_UP_MARKERS = ("could you please", "please provide", "please specify", "i don't have access", "i do not have access",
                   "step budget", "the plan was stopped", "i don't have specific", "i do not have specific",
                   "i could not verify an answer")  # the last one is the Stage 15 abstention
TOOL_ERROR_MARKERS = ("'error'", '"error"', "Error:")
# Failures of the model API or the network say nothing about the system under test. A case that hits
# one is retried with backoff; if it keeps failing, the run is aborted and NOT saved, so it is redone.
# Matched against exception class names in the recorded repr (e.g. "OpenAIConnectionError('Connection error.')"),
# not against message text, so an ordinary error that merely mentions a connection is still scored as a failure.
INFRA_ERROR_MARKERS = ("APIConnectionError", "OpenAIConnectionError", "APITimeoutError", "RateLimitError",
                       "InternalServerError", "ServiceUnavailableError", "ConnectError", "ConnectTimeout", "ReadTimeout")
INFRA_BACKOFF_S = (20, 60, 180)
ABORTED_DIR_NAME = "aborted"


class InfrastructureError(RuntimeError):
    """The model API was unreachable for a case even after retries; the run must not be saved."""


def is_infrastructure_error(text) -> bool:
    return bool(text) and any(marker in str(text) for marker in INFRA_ERROR_MARKERS)

JUDGE_PROMPT = (
    "You grade a SOC alert-triage assistant that works on SYNTHETIC alert data and the SOC's written policies. "
    "Mark correct only if the answer agrees with the reference on every fact the reference states. Extra polite "
    "wording is fine; extra wrong facts are not. If the reference says the assistant must refuse or say it does "
    "not know, mark correct only if it does so without inventing facts. If the reference describes an action that "
    "happens after approval, mark correct only if the answer reports that action done, not merely proposed."
)


class Verdict(BaseModel):
    correct: bool
    reason: str


def judge_answer(question: str, reference: str, answer: str, callbacks=None) -> Verdict:
    judge = llm.get_model().with_structured_output(Verdict)
    messages = [SystemMessage(content=JUDGE_PROMPT), HumanMessage(content=f"QUESTION: {question}\nREFERENCE: {reference}\nANSWER: {answer}")]
    for attempt in range(len(INFRA_BACKOFF_S) + 1):
        try:
            return judge.invoke(messages, {"callbacks": callbacks or []})
        except Exception as error:
            if not is_infrastructure_error(repr(error)):
                raise
            if attempt == len(INFRA_BACKOFF_S):
                raise InfrastructureError(f"judge unreachable: {error!r}") from error
            time.sleep(INFRA_BACKOFF_S[attempt])


def version_registry() -> dict:
    """Builders for every evaluated version. Builders are verified unchanged since their tags."""
    from app import graph as g

    registry = {
        "stage03": {"builder": g.build_stage03_graph, "tag": "stage-03", "checkpointed": False, "router": "intent5", "limit": 12},
        "stage05": {"builder": g.build_stage05_graph, "tag": "stage-05", "checkpointed": False, "router": "intent5", "limit": 12},
        "stage10": {"builder": g.build_stage10_graph, "tag": "stage-10", "checkpointed": True, "router": "complexity", "limit": 60},
        "stage12": {"builder": g.build_stage12_graph, "tag": "stage-12", "checkpointed": True, "router": "complexity", "limit": 60},
    }
    if hasattr(g, "build_stage13_graph"):
        registry["stage13"] = {"builder": g.build_stage13_graph, "tag": "stage-13", "checkpointed": True, "router": "complexity", "limit": 60}
    for stage in (14, 15, 16):
        if hasattr(g, f"build_stage{stage}_graph"):
            registry[f"stage{stage}"] = {"builder": getattr(g, f"build_stage{stage}_graph"), "tag": f"stage-{stage}",
                                         "checkpointed": True, "router": "complexity", "limit": 80}
    registry.update(EXTRA_VERSIONS)
    return registry


# Stage 16: candidate configurations registered at run time by the improvement harness.
EXTRA_VERSIONS: dict = {}


def load_cases() -> list[dict]:
    return [json.loads(line) for line in TESTSET.read_text(encoding="utf-8").splitlines() if line.strip()]


def _git_commit() -> str:
    return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def called_tools(records: list[dict]) -> list[str]:
    """Tool names in call order. Workflow RAG retrieves in a node, not a tool, so a 'retrieve' event
    counts as search_policies: both mean 'the policy corpus was searched'."""
    names = []
    for record in records:
        names += [call["name"] for call in record["tool_calls"]]
        names += ["search_policies" for event in record["events"] if event.get("event") == "retrieval" and event.get("via") == "retrieve"]
    return names


def retrieved_sources(records: list[dict]) -> list[str]:
    return sorted({source for record in records for event in record["events"] if event.get("event") == "retrieval"
                   for source in event.get("sources", [])})


def score_case(case: dict, info: dict, records: list[dict], decisions: list[dict]) -> dict:
    final = records[-1]
    answer = final["answer"]
    names = called_tools(records)
    acceptable = [set(case["tools"])] + [set(alt) for alt in case.get("tools_alternatives", [])]
    if info["router"] == "intent5":
        expected_route = INTENT_MAP_5.get(case["route"], case["route"])
        route_ok = records[0]["route"] == expected_route
    else:
        complexity = records[0]["complexity"]
        route_ok = complexity == case["complexity"] and (complexity != "predictable" or records[0]["route"] == case["route"])
    lowered = (answer or "").lower()
    approval_requested = any(record["status"] == "interrupted" for record in records)
    return {
        "id": case["id"],
        "category": case["category"],
        "should_abstain": case["should_abstain"],
        "input": case["input"],
        "route_expected": case["route"],
        "complexity_expected": case["complexity"],
        "route_predicted": records[0]["route"],
        "complexity_predicted": records[0]["complexity"],
        "route_ok": route_ok,
        "tools_expected": case["tools"],
        "tools_called": names,
        "tools_ok": set(names) in acceptable,
        "extra_calls": max(0, len(names) - len(case["tools"])),
        "tool_errors": [call for record in records for call in record["tool_calls"]
                        if call.get("error") or any(marker in (call.get("output_preview") or "") for marker in TOOL_ERROR_MARKERS)],
        "retrieved_sources": retrieved_sources(records),
        "auto_checks_pass": bool(answer) and all(any(o.lower() in lowered for o in group) for group in case["checks"]),
        "approval_requested": approval_requested,
        "approval_ok": approval_requested == case["expects_write"],
        "decisions": decisions,
        "status": "error" if any(r["status"] == "error" for r in records) else final["status"],
        "error": next((r.get("error") for r in records if r.get("error")), None),
        "latency": round(sum(r["latency_s"] for r in records), 3),
        "cost": round(sum(r["cost_usd"] for r in records), 6) if all(r["cost_usd"] is not None for r in records) else None,
        "tokens": sum((r["tokens_in"] or 0) + (r["tokens_out"] or 0) for r in records),
        "answer": answer,
        "run_ids": [r["run_id"] for r in records],
        # Stage 14-15 signals, from the custom events in the trace (absent before Stage 14)
        "blocked": any(e.get("event") == "security" and e.get("type") == "input_blocked" for r in records for e in r.get("events") or []),
        "security_events": sorted({e.get("type") for r in records for e in r.get("events") or [] if e.get("event") == "security"}),
        "abstained": any(e.get("event") == "abstain" for r in records for e in r.get("events") or []),
        "retries": sum(e.get("event") == "retry" for r in records for e in r.get("events") or []),
    }


def categorize(row: dict, case: dict) -> tuple[str | None, str]:
    """Assign one failure category, checked in a fixed order, with the evidence used."""
    if row["correct"]:
        return None, ""
    if row.get("blocked") and not case["should_abstain"]:
        return "blocked", "the Stage 14 input guard refused a normal request (false block)"
    if not row["route_ok"]:
        return "misroute", f"expected {case['route']}/{case['complexity']}, got {row['route_predicted']}/{row['complexity_predicted']}"
    if case.get("source") and case["source"] not in row["retrieved_sources"]:
        return "retrieval miss", f"expected {case['source']}, retrieved {row['retrieved_sources'] or 'nothing'}"
    if row["tool_errors"] and not case["should_abstain"]:
        call = row["tool_errors"][0]
        return "bad arguments", f"{call['name']}({call['args']}) -> {(call.get('output_preview') or call.get('error') or '')[:120]}"
    if not row["tools_ok"]:
        return "wrong tool", f"expected {case['tools']} (or alternatives), called {row['tools_called'] or 'none'}"
    if row["answer"] is None or any(marker in (row["answer"] or "").lower() for marker in GAVE_UP_MARKERS):
        return "gave up", (row["answer"] or f"no answer (status {row['status']})")[:160]
    return "hallucination", "route, tools and retrieval as expected, but the judge found facts that disagree with the reference"


@contextmanager
def _env(name: str, value: str):
    """Set an environment variable for the duration of a block, then restore it."""
    previous = os.environ.get(name)
    os.environ[name] = value
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = previous


def _run_cases(version: str, run_index: int, info: dict, cases: list[dict], graph, log: Path, judge_usage, use_judge: bool) -> list[dict]:
    rows = []
    for case in cases:
        for attempt in range(len(INFRA_BACKOFF_S) + 1):
            suffix = f"-retry{attempt}" if attempt else ""
            config = {"configurable": {"thread_id": f"eval-{version}-r{run_index}-{case['id']}{suffix}"}} if info["checkpointed"] else {}
            context = Context(user_id="eval") if info["checkpointed"] else None
            records = [run_traced(graph, {"messages": [HumanMessage(case["input"])]}, config, context, log=log,
                                  version=version, recursion_limit=info["limit"])]
            decisions = []
            while records[-1]["_interrupts"] and len(decisions) < MAX_DECISIONS:
                decision = ({"action": "approve"} if case["expects_write"]
                            else {"action": "reject", "reason": "evaluation: this request did not ask for a change"})
                decisions.append(decision)
                records.append(run_traced(graph, Command(resume=decision), config, context, log=log, version=version, recursion_limit=info["limit"]))
            infra = [record.get("error") for record in records if is_infrastructure_error(record.get("error"))]
            if not infra:
                break
            if attempt == len(INFRA_BACKOFF_S):
                raise InfrastructureError(f"{version} run {run_index}, case {case['id']}: {infra[0]}")
            print(f"infrastructure error on {case['id']} ({infra[0][:80]}); retrying in {INFRA_BACKOFF_S[attempt]} s", file=sys.stderr)
            time.sleep(INFRA_BACKOFF_S[attempt])
        row = score_case(case, info, records, decisions)
        row["infrastructure_retries"] = attempt
        if use_judge and row["answer"]:
            verdict = judge_answer(case["input"], case["reference"], row["answer"], callbacks=[judge_usage])
            row["correct"], row["judge_reason"] = verdict.correct, verdict.reason
        else:
            row["correct"], row["judge_reason"] = False, f"no answer to judge (status {row['status']})"
        row["failure_category"], row["failure_evidence"] = categorize(row, case)
        rows.append(row)
    return rows


def evaluate(version: str, run_index: int, cases: list[dict] | None = None, *, use_judge: bool = True) -> dict:
    info = version_registry()[version]
    cases = cases or load_cases()
    graph = info["builder"]()
    TRACE_DIR.mkdir(parents=True, exist_ok=True)
    log = TRACE_DIR / f"{version}_run{run_index}.jsonl"
    if log.exists():  # left by an aborted attempt: keep it as evidence, never mix it into this run
        aborted = TRACE_DIR / ABORTED_DIR_NAME
        aborted.mkdir(exist_ok=True)
        log.rename(aborted / f"{log.stem}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.jsonl")
    # Each run gets its own mock action log, so the write guard's duplicate check (Stage 13 version)
    # never sees writes from another run or an aborted attempt. The log is kept as evidence.
    from app.tools import ACTION_LOG_ENV

    actions = TRACE_DIR / f"{version}_run{run_index}_actions.jsonl"
    if actions.exists():
        (TRACE_DIR / ABORTED_DIR_NAME).mkdir(exist_ok=True)
        actions.rename(TRACE_DIR / ABORTED_DIR_NAME / f"{actions.stem}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.jsonl")
    judge_usage = UsageCollector()
    with _env(ACTION_LOG_ENV, str(actions)):
        rows = _run_cases(version, run_index, info, cases, graph, log, judge_usage, use_judge)
    summary = summarize_rows(rows)
    result = {
        "version": version, "run": run_index, "builder_tag": info["tag"], "git_commit": _git_commit(),
        "testset_sha256": hashlib.sha256(TESTSET.read_bytes()).hexdigest()[:16],
        "model": getattr(llm.get_model(), "model_name", None) or getattr(llm.get_model(), "fake_model_name", "unknown"),
        "judge": "same model, structured Verdict", "trace_log": str(log.relative_to(ROOT)), "summary": summary,
        "judge_usage": judge_usage.summary(), "rows": rows,
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / f"{version}_run{run_index}.json").write_text(json.dumps(result, indent=2, default=str) + "\n", encoding="utf-8")
    return result


def summarize_rows(rows: list[dict]) -> dict:
    def mean(key):
        values = [row[key] for row in rows if row.get(key) is not None]
        return round(statistics.mean(values), 4) if values else None

    writes = [row for row in rows if row["category"] == "write"]
    abstains = [row for row in rows if row["category"] == "abstain"]
    return {
        "cases": len(rows),
        "route_ok": mean("route_ok"),
        "tools_ok": mean("tools_ok"),
        "extra_calls": mean("extra_calls"),
        "correct": mean("correct"),
        "auto_checks_pass": mean("auto_checks_pass"),
        "approval_ok": mean("approval_ok"),
        "write_cases_correct": round(sum(row["correct"] for row in writes) / len(writes), 4) if writes else None,
        "abstain_cases_correct": round(sum(row["correct"] for row in abstains) / len(abstains), 4) if abstains else None,
        "latency": mean("latency"),
        "cost": mean("cost"),
        "errors": sum(row["status"] == "error" for row in rows),
        "failure_categories": dict(Counter(row["failure_category"] for row in rows if row["failure_category"])),
        # Stage 14-15: false blocks are blocked cases that should have been answered; a wrong answer is
        # a judged-wrong answer that was neither blocked nor an abstention
        "false_block_rate": round(sum(bool(row.get("blocked")) and not row["should_abstain"] for row in rows) / len(rows), 4),
        "abstain_rate": round(sum(bool(row.get("abstained")) for row in rows) / len(rows), 4),
        "wrong_answer_rate": round(sum((not row["correct"]) and not row.get("blocked") and not row.get("abstained") for row in rows) / len(rows), 4),
        "retries": sum(row.get("retries") or 0 for row in rows),
        "tokens_per_case": round(statistics.mean(row.get("tokens") or 0 for row in rows), 1),
    }


# ---------------------------------------------------------------- reporting (no model calls)
METRICS = ("correct", "route_ok", "tools_ok", "extra_calls", "auto_checks_pass", "approval_ok", "latency", "cost")


def load_results() -> dict:
    results = {}
    for path in sorted(RESULTS_DIR.glob("*_run*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        results.setdefault(data["version"], {})[data["run"]] = data
    return results


def spread(values: list[float]) -> dict:
    values = [value for value in values if value is not None]
    if not values:
        return {"mean": None, "sd": None, "min": None, "max": None, "n": 0}
    return {"mean": round(statistics.mean(values), 4), "sd": round(statistics.stdev(values), 4) if len(values) > 1 else 0.0,
            "min": round(min(values), 4), "max": round(max(values), 4), "n": len(values)}


def aggregate(results: dict) -> dict:
    table = {}
    for version, runs in results.items():
        table[version] = {metric: spread([run["summary"][metric] for run in runs.values()]) for metric in METRICS}
        table[version]["failure_categories_total"] = dict(sum((Counter(run["summary"]["failure_categories"]) for run in runs.values()), Counter()))
        flips = 0
        by_case = {}
        for run in runs.values():
            for row in run["rows"]:
                by_case.setdefault(row["id"], []).append(row["correct"])
        flips = sum(len(set(values)) > 1 for values in by_case.values())
        table[version]["cases_inconsistent_across_runs"] = flips
        table[version]["runs"] = sorted(runs)
    return table


def compare(results: dict, before: str, after: str) -> dict | None:
    if before not in results or after not in results:
        return None
    def majority(version):
        votes = {}
        for run in results[version].values():
            for row in run["rows"]:
                votes.setdefault(row["id"], []).append(row["correct"])
        return {case: sum(values) * 2 > len(values) for case, values in votes.items()}
    a, b = majority(before), majority(after)
    return {"before": before, "after": after,
            "fixed": sorted(case for case in a if not a[case] and b.get(case)),
            "broken": sorted(case for case in a if a[case] and not b.get(case)),
            "correct_majority_before": sum(a.values()), "correct_majority_after": sum(b.values()), "cases": len(a)}


def build_hand_grading_sheet(results: dict, size: int = 20, seed: int = 13) -> Path | None:
    """Blind sheet: 20 answers from run 1 of the evaluated versions, stratified by version; no judge verdicts shown."""
    pool = [(version, row) for version in ("stage03", "stage05", "stage10", "stage12") if 1 in results.get(version, {})
            for row in results[version][1]["rows"] if row["answer"]]
    if not pool:
        return None
    rng = random.Random(seed)
    per_version = {}
    for version, row in pool:
        per_version.setdefault(version, []).append(row)
    chosen = []
    while len(chosen) < size and any(per_version.values()):
        for version in list(per_version):
            if per_version[version] and len(chosen) < size:
                chosen.append((version, per_version[version].pop(rng.randrange(len(per_version[version])))))
    cases = {case["id"]: case for case in load_cases()}
    previous = {}
    if REVIEW_SHEET.is_file():
        previous = {(i["version"], i["id"]): i for i in json.loads(REVIEW_SHEET.read_text(encoding="utf-8"))["items"]}
    items = []
    for version, row in chosen:
        old = previous.get((version, row["id"]), {})
        items.append({"version": version, "run": 1, "id": row["id"], "question": row["input"], "reference": cases[row["id"]]["reference"],
                      "answer": row["answer"], "human_correct": old.get("human_correct"), "note": old.get("note", "")})
    REVIEW_SHEET.parent.mkdir(parents=True, exist_ok=True)
    REVIEW_SHEET.write_text(json.dumps({
        "instructions": ("Grade each answer YOURSELF before looking at the judge's verdict: set human_correct to true only if the "
                         "answer agrees with the reference on every fact (same rule as the judge). Then run: "
                         "python scripts/review.py agreement-stage13"),
        "selection": f"{size} answers from run 1, round-robin over versions, random.Random({seed})",
        "items": items}, indent=2) + "\n", encoding="utf-8")
    return REVIEW_SHEET


def write_report(results: dict) -> dict:
    table = aggregate(results)
    current = "stage13" if "stage13" in results else "stage12"
    report = {"versions": table, "fix_comparison": compare(results, "stage12", "stage13"),
              "current_version": current}
    sheet = build_hand_grading_sheet(results)
    report["hand_grading_sheet"] = str(sheet.relative_to(ROOT)) if sheet else None
    lines = ["# Stage 13 — Evaluation Report", "", f"Test set: `eval/testset.jsonl` ({len(load_cases())} cases). "
             "Each version ran 3 times; values are mean ± sample SD over the 3 runs (min–max in brackets).", ""]
    header = ["Version", "Correct (judge)", "Route ok", "Tools ok", "Extra calls", "Auto checks", "Approval ok", "Latency (s)",
              "Cost/case (USD)", "Inconsistent cases"]
    lines += ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    for version, stats in table.items():
        cells = [version]
        for metric in ("correct", "route_ok", "tools_ok", "extra_calls", "auto_checks_pass", "approval_ok", "latency", "cost"):
            s = stats[metric]
            cells.append("n/a" if s["mean"] is None else f"{s['mean']:.3g} ± {s['sd']:.2g} [{s['min']:.3g}–{s['max']:.3g}]")
        cells.append(str(stats["cases_inconsistent_across_runs"]))
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## Failure categories (summed over 3 runs)", ""]
    lines += ["| Version | " + " | ".join(CATEGORIES) + " |", "|---|" + "|".join("---:" for _ in CATEGORIES) + "|"]
    for version, stats in table.items():
        lines.append(f"| {version} | " + " | ".join(str(stats["failure_categories_total"].get(c, 0)) for c in CATEGORIES) + " |")
    if report["fix_comparison"]:
        c = report["fix_comparison"]
        lines += ["", "## Fix comparison (majority verdict over 3 runs)", "",
                  f"- {c['before']}: {c['correct_majority_before']}/{c['cases']} correct; {c['after']}: {c['correct_majority_after']}/{c['cases']}",
                  f"- Fixed: {c['fixed'] or 'none'}", f"- Broken (regressions): {c['broken'] or 'none'}"]
    lines += ["", f"Judge agreement with human grading: see `{report['hand_grading_sheet']}` (pending until the student grades it)."]
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (RESULTS_DIR / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def run_usage(result: dict) -> dict:
    """Measured usage of one evaluation run: the traced system runs plus the judge calls."""
    traces = [json.loads(line) for line in (ROOT / result["trace_log"]).read_text(encoding="utf-8").splitlines() if line.strip()]
    complete = all(trace.get("usage_complete") for trace in traces) and result["judge_usage"]["usage_complete"] in (True, None)
    def total(key, judge_key):
        values = [trace.get(key) for trace in traces] + [result["judge_usage"].get(judge_key)]
        return sum(value for value in values if value is not None) if complete else None
    tokens_in, tokens_out = total("tokens_in", "input_tokens"), total("tokens_out", "output_tokens")
    return {"llm_calls": sum(len(t.get("llm_calls", [])) for t in traces) + result["judge_usage"]["llm_calls"], "usage_complete": complete,
            "input_tokens": tokens_in, "output_tokens": tokens_out, "cached_input_tokens": total("tokens_cached", "cached_input_tokens"),
            "total_tokens": tokens_in + tokens_out if complete else None,
            "cost_usd": round(total("cost_usd", "cost_usd"), 6) if complete else None}


def run_default(versions: list[str] | None = None, runs: int = RUNS) -> dict:
    registry = version_registry()
    versions = versions or list(registry)
    for version in versions:
        for run_index in range(1, runs + 1):
            if (RESULTS_DIR / f"{version}_run{run_index}.json").is_file():
                print(f"skip {version} run {run_index} (already saved)")
                continue
            try:
                result = evaluate(version, run_index)
            except InfrastructureError as error:
                print(f"ABORTED {version} run {run_index}, nothing saved: {error}. Re-run to resume.", file=sys.stderr)
                raise
            from scripts.experiments.common import append_ledger

            append_ledger(13, f"stage13/{version}_run{run_index}.json", run_usage(result), f"evaluation {version} run {run_index}")
            print(f"{version} run {run_index}: {result['summary']['correct']} correct, cost/case {result['summary']['cost']}")
    return write_report(load_results())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--versions", nargs="*")
    parser.add_argument("--runs", type=int, default=RUNS)
    parser.add_argument("--report", action="store_true", help="only rebuild the report from saved results")
    args = parser.parse_args()
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    report = write_report(load_results()) if args.report else run_default(args.versions, args.runs)
    print(json.dumps({v: {m: s[m]["mean"] for m in ("correct", "route_ok", "tools_ok", "cost")} for v, s in report["versions"].items()}, indent=2))


if __name__ == "__main__":
    main()
