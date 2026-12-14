"""Check whether LangSmith tracing (Stage 12) is configured, without printing any secret.

LangSmith needs no code change: LangChain/LangGraph send every run to LangSmith when
LANGSMITH_TRACING=true and LANGSMITH_API_KEY are set in .env. This script reports the
configuration and, if a key is present, checks it by listing one project.

To enable (student action, free developer account):
  1. Sign in at https://smith.langchain.com and create an API key (Settings -> API Keys).
  2. In .env set LANGSMITH_TRACING=true and LANGSMITH_API_KEY=<the key> (never commit .env).
  3. Run `python scripts/check_langsmith.py --verify`. It sends one traced request (about USD 0.003), confirms
     through the LangSmith API that the run exists in the project, writes eval/results/langsmith_verification.json,
     and prints the run's URL. Open that URL in the LangSmith UI: that is the tutorial's "find one run" step.
"""
import json
from datetime import datetime, timezone
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    load_dotenv(ROOT / ".env")
    tracing = os.getenv("LANGSMITH_TRACING", "").strip().lower() == "true"
    key = os.getenv("LANGSMITH_API_KEY", "").strip()
    project = os.getenv("LANGSMITH_PROJECT", "mai580-agent")
    print(f"LANGSMITH_TRACING = {'true' if tracing else 'false'}")
    print(f"LANGSMITH_API_KEY = {'set (' + str(len(key)) + ' characters)' if key else 'EMPTY'}")
    print(f"LANGSMITH_PROJECT = {project}")
    if not key:
        print("BLOCKED: no LangSmith API key. JSONL tracing (app/monitor.py) works without it. "
              "See this script's docstring for the three steps to enable LangSmith.")
        return 2
    try:
        from langsmith import Client

        projects = list(Client().list_projects(limit=1))
        print(f"PASS: the API key works ({len(projects)} project(s) visible).")
    except Exception as error:  # report the failure type only; never the key
        print(f"FAIL: LangSmith rejected the request: {type(error).__name__}")
        return 1
    if not tracing:
        print("NOTE: set LANGSMITH_TRACING=true to send runs.")
        return 2
    print("READY: runs will be sent to LangSmith. Find them under the project above.")
    return verify(project) if "--verify" in sys.argv else 0


def verify(project: str) -> int:
    """Send one traced request and confirm through the LangSmith API that the run arrived."""
    import uuid

    from langchain_core.messages import HumanMessage
    from langchain_core.tracers.langchain import wait_for_all_tracers
    from langsmith import Client

    sys.path.insert(0, str(ROOT))
    from app.graph import build_stage16_graph
    from app.state import Context

    tag = f"stage12-verification-{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": tag}, "run_name": "stage12-langsmith-verification", "tags": [tag]}
    out = build_stage16_graph().invoke({"messages": [HumanMessage("Explain ALT-001.")]}, config, context=Context("analyst-a"))
    wait_for_all_tracers()
    client = Client()
    runs = []
    for _ in range(10):  # ingestion is asynchronous; wait up to about 30 s
        runs = list(client.list_runs(project_name=project, filter=f'has(tags, "{tag}")', is_root=True, limit=1))
        if runs:
            break
        import time

        time.sleep(3)
    if not runs:
        print("FAIL: the traced run did not appear in LangSmith within 30 s.")
        return 1
    run = runs[0]
    url = client.get_run_url(run=run, project_name=project)
    record = {"verified_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "project": project,
              "run_id": str(run.id), "run_name": run.name, "tag": tag, "status": run.status, "url": url,
              "answer_start": str(out["messages"][-1].content)[:200],
              "note": "Run found through the LangSmith API. The UI check is the student opening this URL."}
    (ROOT / "eval/results/langsmith_verification.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: run {run.id} is in LangSmith project '{project}'. Open it: {url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
