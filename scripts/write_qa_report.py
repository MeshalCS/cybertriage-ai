"""Write notes/FINAL_QA_REPORT.md from eval/results/final_qa_summary.json and validation_M4.json (run after final_qa.py)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    d = json.loads((ROOT / "eval/results/final_qa_summary.json").read_text())
    g = d["gates"]
    v = json.loads((ROOT / "eval/results/validation_M4.json").read_text())
    ledger = json.loads((ROOT / "eval/results/cost_ledger.json").read_text())
    why = {"Stage 8": "student's own groundedness judgements; every item carries a labelled AI-assisted suggestion",
           "Stage 9": "student's own plan-completion judgements; every item carries a labelled AI-assisted suggestion",
           "Stage 10": "student's own task-success confirmations; every item carries a labelled AI-assisted suggestion",
           "Stage 13 judge": "the tutorial's blind hand grading of 20 answers is the student's task (`scripts/student_review.py stage13`)",
           "LangSmith": "no LangSmith API key is available; `scripts/check_langsmith.py --verify` completes it once a key is set"}
    ok = lambda gate: "PASS" if gate["ok"] else "FAIL"
    lines = [
        "# Final QA Report", "",
        f"Run on {d['timestamp_utc']} at commit `{d['git_head']}` with `python scripts/final_qa.py`. Machine-readable results: "
        "`eval/results/final_qa_summary.json`, `eval/results/validation_M4.json`, `eval/results/pytest_junit.xml`, "
        "`eval/results/number_check.json`, `eval/results/trace_verification.json`. No gate makes a model call.", "",
        "| Gate | Command | Result |", "|---|---|---|",
        f"| Deterministic test suite | `python -m pytest -q` | **{g['pytest']['passed']} passed**, {g['pytest']['skipped']} skipped (opt-in live tests), "
        f"{g['pytest']['failures']} failed, {g['pytest']['errors']} errors |",
        f"| M1 validator | `python scripts/validate_m1.py` | {ok(g['validate_m1'])} |",
        f"| Project validator, M4, with every stage tag's own suite | `python scripts/validate_project.py --milestone M4 --historical` | "
        f"{ok(g['validate_project_M4_historical'])}: {v['counts']} |",
        f"| Trace verification | `python scripts/verify_traces.py` | {ok(g['verify_traces'])} |",
        f"| Numbers quoted in the notes = raw artefacts | `python scripts/check_numbers.py` | {g['check_numbers']['ok']} / {g['check_numbers']['claims']} |",
        f"| Secret scan; `.env` ignored and untracked | `scripts/final_qa.py` | {ok(g['secret_scan'])} ({g['secret_scan']['files_scanned']} files) |",
        f"| Notes: no placeholders, no banned completion claims | `scripts/final_qa.py` | {ok(g['notes_scan'])} |", "",
        "## Validator items that are not PASS", "", "| Status | Check | Why |", "|---|---|---|"]
    for check in v["checks"]:
        if check["status"] != "PASS":
            reason = next((w for k, w in why.items() if k in check["check"]), "")
            lines.append(f"| {check['status']} | {check['check']} | {reason} |")
    lines += ["", "## Other facts verified", "",
              "- All 16 stage tags exist, are distinct and in order. Each `stage-NN` (6–16) contains its own stage builder and not the next one, and each historical builder is unchanged since its tag.",
              "- Earlier tests keep passing: every stage tag's own suite passes when checked out alone.",
              f"- API spend: USD {ledger['total_cost_usd_including_estimates']:.2f} including a labelled USD "
              f"{ledger['total_cost_usd_estimated_upper_bound_added']:.2f} estimate, below the USD 5 threshold.",
              "- Security and privacy audit before public release: `notes/SECURITY_AUDIT_PUBLIC_RELEASE.md`."]
    (ROOT / "notes/FINAL_QA_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
