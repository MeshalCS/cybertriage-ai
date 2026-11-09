"""Stage 13 experiment: the evaluation harness over the Stage 3, 5, 10 and current versions (resumable)."""
import json
from pathlib import Path

from scripts.experiments.common import RESULTS_DIR, model_name, utc_now


def run() -> Path:
    import eval.run_eval as run_eval

    report = run_eval.run_default()
    manifest = {
        "stage": "stage-13",
        "experiment_id": "stage13-evaluation-harness",
        "run_status": "COMPLETED_NEEDS_STUDENT_REVIEW",
        "model_name": model_name(),
        "timestamp_utc": utc_now(),
        "inputs_file": "eval/testset.jsonl",
        "latest_live_results_file": "stage13/report.json",
        "result_files": sorted(str(p.relative_to(RESULTS_DIR)) for p in (RESULTS_DIR / "stage13").glob("*_run*.json")),
        "latest_live_summary": {version: {metric: stats[metric]["mean"] for metric in ("correct", "route_ok", "tools_ok", "latency", "cost")}
                                for version, stats in report["versions"].items()},
        "note": "Costs are added to cost_ledger.json once per evaluation run by eval/run_eval.py.",
    }
    (RESULTS_DIR / "stage13.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return RESULTS_DIR / "stage13" / "report.md"
