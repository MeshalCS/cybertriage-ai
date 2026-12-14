"""Run every M1-M3 quality gate and write a machine-readable summary (no model calls).

    python scripts/final_qa.py            # writes eval/results/final_qa_summary.json

Gates: the deterministic pytest suite (with a JUnit XML report), the M1 validator, the M3 project
validator with every stage tag's own suite (--historical), the Stage 12 trace verification, the
document-number check, a secret scan of tracked and to-be-committed files, and a scan of the notes
for leftover placeholders and banned claims.
"""
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "eval" / "results"
SECRET_RE = re.compile(r"sk-[A-Za-z0-9_-]{20,}|lsv2_[A-Za-z0-9_]{20,}|ls__[A-Za-z0-9]{20,}")
BANNED = ("100% complete", "guaranteed full marks", "full marks assured")


def run(args: list[str]) -> tuple[int, str]:
    completed = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    return completed.returncode, completed.stdout + completed.stderr


def pytest_gate() -> dict:
    xml = RESULTS / "pytest_junit.xml"
    code, output = run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={xml}"])
    suite = ET.parse(xml).getroot()
    suite = suite if suite.tag == "testsuite" else suite.find("testsuite")
    counts = {k: int(suite.get(k, 0)) for k in ("tests", "failures", "errors", "skipped")}
    counts["passed"] = counts["tests"] - counts["failures"] - counts["errors"] - counts["skipped"]
    return {"ok": code == 0, "exit": code, **counts, "tail": output.strip().splitlines()[-1]}


def validator_gate(args: list[str], name: str) -> dict:
    code, output = run([sys.executable, *args])
    lines = [line for line in output.splitlines() if line[:4] in ("PASS", "FAIL", "NEED", "BLOC", "READ", "REQU")]
    statuses = {}
    for line in lines:
        statuses[line.split()[0]] = statuses.get(line.split()[0], 0) + 1
    return {"ok": code == 0 and not any(line.startswith("FAIL") for line in lines), "exit": code, "name": name,
            "status_counts": statuses, "non_pass": [line[:160] for line in lines if not line.startswith(("PASS", "READY"))]}


def secret_gate() -> dict:
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    new = subprocess.run(["git", "ls-files", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    hits = []
    for path in sorted(set(tracked + new)):
        file = ROOT / path
        if path == ".env" or not file.is_file() or file.stat().st_size > 5_000_000:
            continue
        try:
            if SECRET_RE.search(file.read_text(encoding="utf-8")):
                hits.append(path)
        except UnicodeDecodeError:
            continue
    ignored = subprocess.run(["git", "check-ignore", ".env"], cwd=ROOT, capture_output=True, text=True).returncode == 0
    return {"ok": not hits and ignored and ".env" not in tracked, "files_scanned": len(set(tracked + new)), "hits": hits,
            "env_ignored": ignored, "env_tracked": ".env" in tracked}


def notes_gate() -> dict:
    problems = []
    for path in sorted((ROOT / "notes").glob("*.md")) + [ROOT / "README.md"]:
        text = path.read_text(encoding="utf-8")
        for marker in ("<!-- S13", "<!-- STAGE13", "TODO", "TBD", "{{"):
            if marker in text:
                problems.append(f"{path.relative_to(ROOT)}: placeholder {marker!r}")
        for phrase in BANNED:
            for match in re.finditer(re.escape(phrase), text, re.I):
                context = text[max(0, match.start() - 60):match.start()].lower()
                if "never" not in context and "do not" not in context and "not use" not in context:
                    problems.append(f"{path.relative_to(ROOT)}: banned claim {phrase!r}")
    return {"ok": not problems, "problems": problems}


def main() -> int:
    gates = {
        "pytest": pytest_gate(),
        "validate_m1": validator_gate(["scripts/validate_m1.py"], "M1 validator"),
        "validate_project_M4_historical": validator_gate(["scripts/validate_project.py", "--milestone", "M4", "--historical"], "M4 validator"),
        "verify_traces": {"ok": run([sys.executable, "scripts/verify_traces.py"])[0] == 0},
        "check_numbers": {"ok": run([sys.executable, "scripts/check_numbers.py"])[0] == 0,
                          **json.loads((RESULTS / "number_check.json").read_text(encoding="utf-8"))["summary"]},
        "secret_scan": secret_gate(),
        "notes_scan": notes_gate(),
    }
    summary = {"timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "git_head": subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
               "all_ok": all(g["ok"] for g in gates.values()), "gates": gates}
    (RESULTS / "final_qa_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({name: gate["ok"] for name, gate in gates.items()} | {"all_ok": summary["all_ok"]}, indent=2))
    return 0 if summary["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
