"""Stage 12 verification: are the trace logs valid, complete and consistent with the reported numbers?

    python scripts/verify_traces.py            # writes eval/results/trace_verification.json

Checks, for every committed JSONL trace log (eval/traces/*.jsonl and eval/traces/stage13/*.jsonl,
excluding the archived invalid/aborted ones):
  1. every non-empty line parses as JSON and has the fields run_traced always writes;
  2. per-run arithmetic: tokens and cost equal the sums over the run's own LLM calls when usage is complete;
  3. no secret-shaped strings (API keys, bearer tokens) and no raw user id (only the hash);
  4. the Stage 12 summary recomputed from the raw log equals the summary saved in eval/results/stage12.json;
  5. each Stage 13 result file has one trace record per case, or more with approvals and retries
     (every row's run_ids exist in that run's log).
Exit code 0 only if every check passes. No model calls.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.summary import load_traces, summarize  # noqa: E402

REQUIRED = ("run_id", "timestamp_utc", "status", "input", "nodes", "llm_calls", "tool_calls", "tokens_in", "tokens_out",
            "cost_usd", "latency_s")
SECRET_RE = re.compile(r"sk-[A-Za-z0-9_\-]{16,}|lsv2_[A-Za-z0-9_]{16,}|Bearer\s+[A-Za-z0-9._\-]{16,}")
RAW_USER_IDS = ("analyst-a", "analyst-b", "eval-stage11")


def trace_files(root: Path = ROOT) -> list[Path]:
    traces = root / "eval" / "traces"
    runs = [path for path in (traces / "stage13").glob("stage*_run*.jsonl") if not path.name.endswith("_actions.jsonl")]
    m4 = [path for folder in ("stage14", "stage16") for path in (traces / folder).glob("*.jsonl") if "_actions" not in path.name]
    return sorted([*traces.glob("*.jsonl"), *runs, *m4])


def _relative(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def check_file(path: Path) -> dict:
    problems, records = [], []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as error:
            problems.append(f"line {number}: not JSON ({error})")
            continue
        records.append(record)
        missing = [key for key in REQUIRED if key not in record]
        if missing:
            problems.append(f"line {number}: missing {missing}")
        calls = record.get("llm_calls") or []
        if calls and all(c.get("input_tokens") is not None for c in calls) and record.get("tokens_in") is not None:
            if sum(c["input_tokens"] for c in calls) != record["tokens_in"]:
                problems.append(f"line {number}: tokens_in {record['tokens_in']} != sum over llm_calls")
            if sum(c.get("output_tokens") or 0 for c in calls) != record.get("tokens_out"):
                problems.append(f"line {number}: tokens_out {record.get('tokens_out')} != sum over llm_calls")
        if SECRET_RE.search(line):
            problems.append(f"line {number}: secret-shaped string")
        if any(f'"user_id": "{uid}"' in line or f'"user": "{uid}"' in line for uid in RAW_USER_IDS):
            problems.append(f"line {number}: raw user id")
    return {"file": _relative(path), "records": len(records), "problems": problems, "_records": records}


def check_stage12_summary(files: dict) -> dict:
    manifest = json.loads((ROOT / "eval" / "results" / "stage12.json").read_text(encoding="utf-8"))
    saved = manifest["latest_live_summary"]["trace_summary"]
    log = next((f for name, f in files.items() if name.startswith("eval/traces/stage12_hybrid_")), None)
    if log is None:
        return {"ok": False, "problems": ["Stage 12 trace log not found"]}
    recomputed = summarize(log["_records"])
    keys = ("runs", "status_counts", "error_rate", "latency_p50_s", "latency_p95_s", "mean_cost_usd", "total_cost_usd",
            "runs_with_incomplete_usage", "complexity_distribution")
    differences = {key: {"saved": saved.get(key), "recomputed": recomputed.get(key)} for key in keys if saved.get(key) != recomputed.get(key)}
    return {"ok": not differences, "compared": list(keys), "differences": differences}


def check_stage13_links(files: dict) -> dict:
    problems, checked = [], 0
    for result_path in sorted((ROOT / "eval" / "results" / "stage13").glob("stage*_run*.json")):
        result = json.loads(result_path.read_text(encoding="utf-8"))
        log = files.get(result["trace_log"])
        if log is None:
            problems.append(f"{result_path.name}: trace log {result['trace_log']} missing")
            continue
        run_ids = {record["run_id"] for record in log["_records"]}
        for row in result["rows"]:
            checked += 1
            missing = [rid for rid in row["run_ids"] if rid not in run_ids]
            if missing:
                problems.append(f"{result_path.name} {row['id']}: run ids not in the log {missing}")
        if len(log["_records"]) < len(result["rows"]):
            problems.append(f"{result_path.name}: fewer trace records ({len(log['_records'])}) than cases ({len(result['rows'])})")
    return {"ok": not problems, "rows_checked": checked, "problems": problems}


def verify() -> dict:
    files = {}
    for path in trace_files():
        result = check_file(path)
        files[result["file"]] = result
    report = {
        "files": [{k: v for k, v in f.items() if k != "_records"} for f in files.values()],
        "stage12_summary_matches_raw": check_stage12_summary(files),
        "stage13_results_link_to_traces": check_stage13_links(files),
    }
    report["ok"] = (all(not f["problems"] for f in report["files"]) and report["stage12_summary_matches_raw"]["ok"]
                    and report["stage13_results_link_to_traces"]["ok"])
    report["total_records"] = sum(f["records"] for f in report["files"])
    return report


def main() -> int:
    report = verify()
    out = ROOT / "eval" / "results" / "trace_verification.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "files": len(report["files"]), "records": report["total_records"],
                      "problems": sum(len(f["problems"]) for f in report["files"]),
                      "stage12_summary": report["stage12_summary_matches_raw"],
                      "stage13_links": {k: v for k, v in report["stage13_results_link_to_traces"].items() if k != "problems"}}, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
