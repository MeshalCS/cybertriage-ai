"""Check whether LangSmith tracing (Stage 12) is configured, without printing any secret.

LangSmith needs no code change: LangChain/LangGraph send every run to LangSmith when
LANGSMITH_TRACING=true and LANGSMITH_API_KEY are set in .env. This script reports the
configuration and, if a key is present, checks it by listing one project.

To enable (student action, free developer account):
  1. Sign in at https://smith.langchain.com and create an API key (Settings -> API Keys).
  2. In .env set LANGSMITH_TRACING=true and LANGSMITH_API_KEY=<the key> (never commit .env).
  3. Run one request, e.g. python run.py --stage 12 --in-memory --user analyst-a --question "Explain ALT-001",
     then open the project named by LANGSMITH_PROJECT (default mai580-agent) in the LangSmith UI.
"""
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
