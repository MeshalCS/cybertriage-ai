"""Validate offline M1 artifacts and run the deterministic test suite."""
import json
import os
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.tools import load_alert_dataset

REQUIRED_TAGS = {f"stage-{number:02d}" for number in range(1, 6)}
REQUIRED_FILES = [
    "README.md",
    "run.py",
    "requirements.txt",
    ".env.example",
    "data/alerts.json",
    "notes/requirements_audit.md",
    "notes/stage01.md",
    "notes/stage02.md",
    "notes/stage03.md",
    "notes/stage04.md",
    "notes/stage05.md",
    "notes/M1_report.md",
    "notes/ai_usage_disclosure.md",
    "notes/M1_final_audit.md",
    "notes/demo_guide.md",
    "diagrams/stage01.mmd",
    "diagrams/stage02.mmd",
    "diagrams/stage03.mmd",
    "diagrams/stage04.mmd",
    "diagrams/stage05.mmd",
    "diagrams/stage05_prebuilt.mmd",
    "eval/results/stage01.json",
    "eval/results/stage02.json",
    "eval/results/stage03.json",
    "eval/results/stage04.json",
    "eval/results/stage05.json",
    "scripts/run_experiments.py",
    "scripts/validate_m1.py",
]


def main() -> int:
    load_dotenv(ROOT / ".env")
    failures = []

    dataset = load_alert_dataset()
    print(f"PASS dataset schema: {len(dataset.alerts)} synthetic records")

    routing_cases = [
        json.loads(line)
        for line in (ROOT / "eval/routing.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    intents = {case["expected_intent"] for case in routing_cases}
    if len(routing_cases) != 20 or len(intents) != 5:
        failures.append("routing dataset must have 20 cases covering five intents")
    else:
        print("PASS routing set: 20 cases cover five intents")
    if any(case.get("label_status") != "confirmed" for case in routing_cases):
        print("NEEDS STUDENT REVIEW: routing labels are still draft_student_review")

    missing = [path for path in REQUIRED_FILES if not (ROOT / path).is_file()]
    if missing:
        failures.append("missing required files: " + ", ".join(missing))
    else:
        print(f"PASS evidence files: {len(REQUIRED_FILES)} required files present")

    tag_names = [f"stage-{number:02d}" for number in range(1, 6)]
    tags = set(
        subprocess.run(
            ["git", "tag", "--list"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.splitlines()
    )
    missing_tags = REQUIRED_TAGS - tags
    if missing_tags:
        failures.append("missing milestone tags: " + ", ".join(sorted(missing_tags)))
    else:
        tag_commits = [
            subprocess.run(
                ["git", "rev-parse", tag], cwd=ROOT, check=True, capture_output=True, text=True
            ).stdout.strip()
            for tag in tag_names
        ]
        ordered = all(
            subprocess.run(
                ["git", "merge-base", "--is-ancestor", earlier, later], cwd=ROOT
            ).returncode == 0
            for earlier, later in zip(tag_commits, tag_commits[1:])
        )
        if len(set(tag_commits)) != len(tag_commits) or not ordered:
            failures.append("stage tags must identify distinct commits in chronological order")
        else:
            print("PASS stage history: five distinct stage tags are in chronological order")

        stage01_graph = subprocess.run(
            ["git", "show", "stage-01:app/graph.py"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        stage04_graph = subprocess.run(
            ["git", "show", "stage-04:app/graph.py"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        stage05_graph = subprocess.run(
            ["git", "show", "stage-05:app/graph.py"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        if (
            "build_stage02_graph" in stage01_graph
            or 'builder.add_edge("tools", "agent")' in stage04_graph
            or 'builder.add_edge("tools", "agent")' not in stage05_graph
        ):
            failures.append("historical tags do not preserve the expected Stage 1/4/5 architectures")
        else:
            print("PASS historical architecture: Stage 1 baseline, Stage 4 one-round, Stage 5 loop")

    if os.getenv("OPENAI_API_KEY"):
        print("READY live model credentials are configured; run scripts/run_experiments.py per stage")
    else:
        print("BLOCKED live experiments: OPENAI_API_KEY is not configured")

    remote = subprocess.run(
        ["git", "remote", "get-url", "origin"], cwd=ROOT, capture_output=True, text=True
    )
    if remote.returncode == 0 and "agentic_workflow_tutorial.git" in remote.stdout:
        print("NEEDS MANUAL ACTION: origin is the public starter; create/choose a private submission repository and add the instructor")

    test_result = subprocess.run([sys.executable, "-m", "pytest", "-v"], cwd=ROOT)
    if test_result.returncode:
        failures.append(f"pytest exited with status {test_result.returncode}")
    else:
        print("PASS deterministic pytest suite")

    if failures:
        for failure in failures:
            print("FAIL", failure)
        return 1
    print("Offline M1 validation completed; live experiments and student review remain separate gates.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
