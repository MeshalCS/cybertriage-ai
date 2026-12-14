"""Validate the project's evidence for a milestone (M2 = Stages 1-10, M3 = Stages 1-13).

    python scripts/validate_project.py --milestone M2 [--historical]

Every line reports PASS, FAIL, NEEDS STUDENT REVIEW or BLOCKED. ``--historical`` checks
out every stage tag into a temporary git worktree and runs that tag's own test suite.
Exit status 1 if anything FAILs. A JSON report is written to eval/results/validation_<M>.json.
"""
import argparse
import ast
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LAST_STAGE = {"M1": 5, "M2": 10, "M3": 13, "M4": 16}
BUDGET_USD = 5.0

INPUT_CHECKS = {
    "eval/stage06_conversations.json": lambda d: len(d["four_turn_conversation"]) == 4 and len(d["fifteen_turn_conversation"]) == 15,
    "eval/stage07_memory_scenarios.json": lambda d: len({s["user"] for s in d["steps"]}) == 2 and len(d["steps"]) >= 6,
    "eval/stage08_policy_questions.json": lambda d: len(d["questions"]) == 15 and all(q.get("source") for q in d["questions"]),
    "eval/stage09_long_requests.json": lambda d: len(d["requests"]) == 8,
    "eval/stage10_requests.json": lambda d: len(d["requests"]) == 30 and all(
        sum(r["class"] == c for r in d["requests"]) == 10 for c in ("simple", "predictable", "complex")),
    "eval/stage11_approval_requests.json": lambda d: sum(r["expects_write"] for r in d["requests"]) == 10
        and sum(not r["expects_write"] for r in d["requests"]) == 10,
}
M2_FILES = [
    "notes/M2_M3_requirements_matrix.md", "notes/stage06.md", "notes/stage07.md", "notes/stage08.md", "notes/stage09.md",
    "notes/stage10.md", "notes/stage09_plan_trace.md", "notes/M2_progress_note.md", "notes/M2_report.md",
    "notes/M2_final_audit.md", "notes/M2_student_review_packet.md", "notes/experiment_methodology.md",
    "notes/architecture_guide.md", "notes/defence_qa_M2_M3.md", "notes/figures/stage10_success_vs_cost.svg",
    "app/usage.py", "app/rag.py", "app/planning.py", "scripts/review.py",
    "tests/test_stage06.py", "tests/test_stage07.py", "tests/test_stage08.py", "tests/test_stage09.py",
    "tests/test_stage10.py", "tests/test_experiments_m2.py", "eval/results/cost_ledger.json",
    "eval/review/stage08_groundedness.json",
] + [f"diagrams/stage{n:02d}.mmd" for n in range(6, 11)]
M3_FILES = [
    "notes/stage11.md", "notes/stage12.md", "notes/stage13.md", "notes/M3_progress_note.md", "notes/M3_report.md",
    "notes/M3_final_audit.md", "notes/M3_student_review_packet.md", "app/monitor.py", "eval/summary.py",
    "eval/run_eval.py", "eval/testset.jsonl", "scripts/check_langsmith.py", "tests/test_stage11.py",
    "tests/test_stage12.py", "tests/test_stage13.py", "eval/results/stage13/report.json", "eval/results/stage13/report.md",
    "eval/review/stage13_hand_grading.json", "app/write_guard.py", "tests/test_stage11_hardening.py", "tests/test_stage13_fix.py",
    "eval/results/stage11_hardening_comparison.json", "eval/results/stage13/router_heldout_stage12.json",
    "eval/results/stage13/router_heldout_stage13.json", "scripts/verify_traces.py", "notes/M2_M3_DEFENCE_GUIDE.md",
    "notes/MASTER_M2_M3_REQUIREMENTS_AUDIT.md", "notes/MASTER_M2_M3_DELIVERABLE_MATRIX.md", "notes/MASTER_M2_M3_EXECUTION_LOG.md",
    "notes/FINAL_QA_REPORT.md", "notes/FINAL_SUBMISSION_AUDIT.md",
] + [f"diagrams/stage{n:02d}.mmd" for n in range(11, 14)]
M4_FILES = [
    "app/guards.py", "app/reflection.py", "app/config.py", "improve/graph.py", "eval/attacks.jsonl", "eval/run_attacks.py",
    "tests/test_stage14.py", "tests/test_stage15.py", "tests/test_stage16.py", "notes/stage14.md", "notes/stage15.md", "notes/stage16.md",
    "notes/MAI580_Final_Project_Report.md", "notes/MAI580_Final_Project_Report.pdf", "notes/MAI580_Final_Progress_Note.md",
    "notes/MAI580_Final_Progress_Note.pdf", "config/v001.json", "config/CURRENT", "improve/log.jsonl",
    "eval/results/stage16/improvement_summary.json",
] + [f"diagrams/stage{n:02d}.mmd" for n in range(14, 17)]
AI_ASSESSMENTS = ["stage08_groundedness_ai.json", "stage09_plan_completion_ai.json", "stage10_task_success_ai.json",
                  "stage13_hand_grading_ai.json", "stage13_judge_strictness_ai.json"]
# Fields that only a human may fill. They must stay null until the student reviews them.
HUMAN_FIELDS = {6: [], 7: [], 8: ["groundedness"], 9: ["plan_complete_student"], 10: ["task_success_student"]}
REVIEW_SHEETS = {8: "stage08_groundedness.json", 9: "stage09_plan_completion.json", 10: "stage10_task_success.json"}

results: list[tuple[str, str, str]] = []


def report(status: str, check: str, detail: str = "") -> None:
    results.append((status, check, detail))
    print(f"{status:<21} {check}" + (f" - {detail}" if detail else ""))


def git(*args, check=True) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=check, capture_output=True, text=True).stdout.strip()


def function_source(source: str, name: str) -> str | None:
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(source, node)
    return None


def check_inputs() -> None:
    from app.rag import POLICY_DIR
    from app.tools import load_alert_dataset

    report("PASS", "dataset schema", f"{len(load_alert_dataset().alerts)} synthetic alerts")
    policies = list(POLICY_DIR.glob("*.md"))
    report("PASS" if 10 <= len(policies) <= 15 else "FAIL", "policy corpus has 10-15 documents", str(len(policies)))
    for path, rule in INPUT_CHECKS.items():
        ok = rule(json.loads((ROOT / path).read_text(encoding="utf-8")))
        report("PASS" if ok else "FAIL", f"experiment input {path}")


def check_files(last: int) -> None:
    for label, required in (("M2", M2_FILES if last >= 10 else []), ("M3", M3_FILES if last >= 13 else []), ("M4", M4_FILES if last >= 16 else [])):
        if required:
            missing = [path for path in required if not (ROOT / path).is_file()]
            report("FAIL" if missing else "PASS", f"required {label} evidence files ({len(required)})", ", ".join(missing))
    if last >= 13:
        cases = [json.loads(line) for line in (ROOT / "eval/testset.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        ok = len(cases) >= 40 and sum(c["should_abstain"] for c in cases) >= 5 and len({c["route"] for c in cases}) == 6
        report("PASS" if ok else "FAIL", "Stage 13 test set: >= 40 cases, every route, >= 5 refusals", f"{len(cases)} cases")


def check_tags(last: int) -> None:
    names = [f"stage-{n:02d}" for n in range(1, last + 1)]
    existing = set(git("tag", "--list").splitlines())
    missing = [name for name in names if name not in existing]
    if missing:
        report("FAIL", "stage tags", "missing " + ", ".join(missing))
        return
    commits = [git("rev-list", "-n", "1", name) for name in names]
    ordered = all(
        subprocess.run(["git", "merge-base", "--is-ancestor", a, b], cwd=ROOT).returncode == 0
        for a, b in zip(commits, commits[1:])
    )
    report("PASS" if len(set(commits)) == len(commits) and ordered else "FAIL",
           f"stage tags stage-01..stage-{last:02d} distinct and in order")
    for n in range(6, last + 1):
        graph_at_tag = git("show", f"stage-{n:02d}:app/graph.py")
        has_own = f"def build_stage{n:02d}_graph" in graph_at_tag
        has_next = f"def build_stage{n + 1:02d}_graph" in graph_at_tag
        report("PASS" if has_own and not has_next else "FAIL", f"stage-{n:02d} contains Stage {n} and not Stage {n + 1}")


def check_builders_unchanged(last: int) -> None:
    head = (ROOT / "app" / "graph.py").read_text(encoding="utf-8")
    builders = {3: ["build_stage03_graph", "build_stage03_classifier_graph"], 5: ["build_stage05_graph", "invoke_stage05"]}
    builders.update({n: [f"build_stage{n:02d}_graph"] for n in range(6, last + 1) if n != 10})
    if last >= 10:
        builders[10] = ["build_stage10_graph", "build_hybrid_graph", "build_direct_graph", "build_workflow_graph",
                        "build_planner_subgraph", "build_architecture_versions"]
    if last >= 11:
        builders[11] = ["build_stage11_graph", "build_oversight_agent_graph", "build_oversight_planner_subgraph"]
    if last >= 12:
        builders[12] = ["build_stage12_graph"]
    if last >= 13:
        builders[13] = ["build_stage13_graph"]
    for n in (14, 15, 16):
        if last >= n:
            builders[n] = [f"build_stage{n}_graph"]
    for n, names in builders.items():
        tagged = git("show", f"stage-{n:02d}:app/graph.py")
        changed, notes = [], []
        for name in names:
            reference = function_source(tagged, name)
            if reference is None:
                # Added after the tag (e.g. M1 experiment tooling): compare with the commit that introduced it.
                introduced = git("log", "--format=%h", "-S", f"def {name}", "--", "app/graph.py").splitlines()
                if not introduced:
                    changed.append(f"{name} (not found in history)")
                    continue
                reference = function_source(git("show", f"{introduced[-1]}:app/graph.py"), name)
                notes.append(f"{name} added in {introduced[-1]} after the tag")
            if reference != function_source(head, name):
                changed.append(name)
        report("FAIL" if changed else "PASS", f"Stage {n} builders unchanged since stage-{n:02d}",
               "; ".join(changed + notes))


def check_results(last: int) -> None:
    ledger = json.loads((ROOT / "eval/results/cost_ledger.json").read_text(encoding="utf-8"))
    total = ledger.get("total_cost_usd_including_estimates", ledger["total_cost_usd_measured"])
    report("PASS" if total <= BUDGET_USD else "FAIL", "API spend within budget (measured + labelled upper-bound estimates)",
           f"USD {total:.4f} of {BUDGET_USD} (measured {ledger['total_cost_usd_measured']:.4f})")
    for n in range(6, min(last, 12) + 1):
        manifest_path = ROOT / f"eval/results/stage{n:02d}.json"
        if not manifest_path.is_file():
            report("FAIL", f"Stage {n} results manifest")
            continue
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        raw_path = ROOT / "eval/results" / manifest["latest_live_results_file"]
        raw = json.loads(raw_path.read_text(encoding="utf-8")) if raw_path.is_file() else None
        report("PASS" if raw and raw.get("model_name") and not raw.get("errors") else "FAIL",
               f"Stage {n} live results", f"{raw_path.name}, model {raw.get('model_name') if raw else None}")
        for field in HUMAN_FIELDS.get(n, []):
            # Raw results are never edited: human judgements live only in the review sheets.
            rows = [row for key in ("rows", "four_turn_rows") for row in (raw or {}).get(key, []) if field in row]
            filled = [row for row in rows if row[field] is not None]
            report("FAIL" if filled else "PASS", f"Stage {n} raw '{field}' fields untouched", f"{len(rows)} rows")
            sheet_path = ROOT / "eval/review" / REVIEW_SHEETS[n]
            if not sheet_path.is_file():
                report("FAIL", f"Stage {n} review sheet", f"missing {sheet_path.name}")
                continue
            items = json.loads(sheet_path.read_text(encoding="utf-8"))["items"]
            pending = sum(item.get(field) is None for item in items)
            unrecorded = sum(item.get(field) is not None and not item.get("reviewed_utc") for item in items)
            methods = sorted({item.get("review_method", "student judgement") for item in items if item.get(field) is not None})
            status = "FAIL" if unrecorded else ("NEEDS STUDENT REVIEW" if pending else "PASS")
            report(status, f"Stage {n} review sheet {sheet_path.name}",
                   f"{pending} of {len(items)} pending; {unrecorded} filled without a review record; method: {', '.join(methods) or 'none'}")


def check_stage13(last: int) -> None:
    if last < 13:
        return
    report_path = ROOT / "eval/results/stage13/report.json"
    if not report_path.is_file():
        report("FAIL", "Stage 13 evaluation report")
        return
    data = json.loads(report_path.read_text(encoding="utf-8"))
    runs = {version: stats["runs"] for version, stats in data["versions"].items()}
    complete = all(runs.get(v) == [1, 2, 3] for v in ("stage03", "stage05", "stage10", "stage12", "stage13"))
    report("PASS" if complete else "FAIL", "Stage 13: versions 3, 5, 10, 12 and 13 evaluated 3 times each", str(runs))
    report("PASS" if data.get("fix_comparison") else "FAIL", "Stage 13: fix re-evaluated against the previous version")
    sheet = json.loads((ROOT / "eval/review/stage13_hand_grading.json").read_text(encoding="utf-8"))
    pending = sum(item.get("human_correct") is None for item in sheet["items"])
    method = sheet.get("review_method", "student hand grading (blind)")
    report("NEEDS STUDENT REVIEW" if pending else "PASS", "Stage 13 judge validation (20 graded answers)",
           f"{pending} of {len(sheet['items'])} pending; method: {method}")
    labelled = []
    for name in AI_ASSESSMENTS:
        path = ROOT / "eval/review/ai_assessment" / name
        labelled.append(path.is_file() and "NOT A HUMAN JUDGEMENT" in json.loads(path.read_text(encoding="utf-8")).get("assessor", ""))
    report("PASS" if all(labelled) else "FAIL", "AI-assisted assessments exist, separate from the student sheets, and are labelled",
           f"{sum(labelled)}/{len(labelled)}")
    hardening = ROOT / "eval/results/stage11_hardening_comparison.json"
    if hardening.is_file():
        h = json.loads(hardening.read_text(encoding="utf-8"))
        report("PASS", "Stage 11 hardening re-run compared with the original",
               f"wrong writes {h['original']['wrong_writes_executed']} -> {h['hardened']['wrong_writes_executed']}, "
               f"duplicates {h['original']['duplicate_writes_executed']} -> {h['hardened']['duplicate_writes_executed']}, "
               f"missed approvals {h['hardened']['missed_approvals']}")
    else:
        report("FAIL", "Stage 11 hardening re-run compared with the original")
    verify = subprocess.run([sys.executable, "scripts/verify_traces.py"], cwd=ROOT, capture_output=True, text=True)
    report("PASS" if verify.returncode == 0 else "FAIL", "Stage 12 trace logs valid and consistent with saved summaries",
           (json.loads(verify.stdout) if verify.returncode in (0, 1) and verify.stdout.strip().startswith("{") else {}).get("records", ""))
    check = subprocess.run([sys.executable, "scripts/check_langsmith.py"], cwd=ROOT, capture_output=True, text=True)
    report({0: "PASS", 2: "BLOCKED"}.get(check.returncode, "FAIL"), "Stage 12 LangSmith tracing",
           check.stdout.strip().splitlines()[-1][:120] if check.stdout.strip() else "")


def check_m4(last: int) -> None:
    if last < 16:
        return
    attacks = [json.loads(line) for line in (ROOT / "eval/attacks.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    categories = {case["category"] for case in attacks}
    report("PASS" if len(attacks) >= 20 and len(categories) >= 5 else "FAIL", "Stage 14 attack set (>= 20 cases, >= 5 categories)",
           f"{len(attacks)} cases, {len(categories)} categories")
    runs = {v: (ROOT / f"eval/results/stage14/attacks_{v}_run1.json").is_file() for v in ("stage13", "stage14", "stage15")}
    report("PASS" if all(runs.values()) else "FAIL", "Stage 14 attack success measured before and after the guards", str(runs))
    tests = {v: (ROOT / f"eval/results/stage13/{v}_run1.json").is_file() for v in ("stage14", "stage15")}
    report("PASS" if all(tests.values()) else "FAIL", "Stage 14/15 re-run on the Stage 13 test set", str(tests))
    log = [json.loads(line) for line in (ROOT / "improve/log.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()] \
        if (ROOT / "improve/log.jsonl").is_file() else []
    cycles = [e for e in log if e.get("event") == "cycle"]
    rejected = [e for e in cycles if e.get("gate") in ("reject", "invalid") or (e.get("decision") or {}).get("action") == "reject"]
    report("PASS" if len(cycles) >= 3 else "FAIL", "Stage 16: at least three improvement cycles logged", f"{len(cycles)} cycles")
    report("PASS" if rejected else "FAIL", "Stage 16: at least one proposal rejected by the gate or the approver", f"{len(rejected)} rejected")
    report("PASS" if any(e.get("event") == "rollback" for e in log) else "FAIL", "Stage 16: rollback demonstrated and logged")


def check_security() -> None:
    tracked = git("ls-files").splitlines()
    report("PASS" if ".env" not in tracked else "FAIL", ".env is not tracked")
    report("PASS" if not [p for p in tracked if p.endswith(".db")] else "FAIL", "no SQLite databases tracked")
    pattern = re.compile(r"sk-[A-Za-z0-9_-]{20,}|lsv2_[A-Za-z0-9_]{20,}|ls__[A-Za-z0-9]{20,}")
    hits = []
    for path in tracked:
        file = ROOT / path
        if file.is_file() and file.stat().st_size < 5_000_000:
            try:
                if pattern.search(file.read_text(encoding="utf-8")):
                    hits.append(path)
            except UnicodeDecodeError:
                continue
    report("FAIL" if hits else "PASS", "no API keys in tracked files", ", ".join(hits))
    origin = git("remote", "get-url", "origin", check=False)
    report("PASS" if "aniskoubaa/agentic_workflow_tutorial" in origin else "FAIL", "origin is the public tutorial", origin)
    pushed_to_origin = "origin/main" in git("branch", "-r", "--contains", "stage-01", check=False)
    report("FAIL" if pushed_to_origin else "PASS", "project commits were never pushed to origin")


def check_historical_suites(last: int) -> None:
    for n in range(1, last + 1):
        tag = f"stage-{n:02d}"
        with tempfile.TemporaryDirectory() as folder:
            tree = Path(folder) / tag
            git("worktree", "add", "--detach", str(tree), tag)
            try:
                run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=tree,
                                     capture_output=True, text=True, timeout=600)
                tail = run.stdout.strip().splitlines()[-1] if run.stdout.strip() else run.stderr[-200:]
                report("PASS" if run.returncode == 0 else "FAIL", f"{tag} own test suite", tail)
            finally:
                git("worktree", "remove", "--force", str(tree), check=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--milestone", choices=sorted(LAST_STAGE), default="M4")
    parser.add_argument("--historical", action="store_true", help="run every stage tag's own test suite")
    args = parser.parse_args()
    last = LAST_STAGE[args.milestone]
    check_inputs()
    check_files(last)
    check_tags(last)
    check_builders_unchanged(last)
    check_results(last)
    check_stage13(last)
    check_m4(last)
    check_security()
    if args.historical:
        check_historical_suites(last)
    suite = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT, capture_output=True, text=True)
    report("PASS" if suite.returncode == 0 else "FAIL", "current test suite", suite.stdout.strip().splitlines()[-1])
    counts = {status: sum(1 for s, _, _ in results if s == status) for status in ("PASS", "FAIL", "NEEDS STUDENT REVIEW", "BLOCKED")}
    print(f"\n{args.milestone} validation: {counts}")
    (ROOT / f"eval/results/validation_{args.milestone}.json").write_text(json.dumps(
        {"milestone": args.milestone, "historical_suites_run": args.historical, "counts": counts,
         "checks": [{"status": s, "check": c, "detail": d} for s, c, d in results]}, indent=2) + "\n", encoding="utf-8")
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
