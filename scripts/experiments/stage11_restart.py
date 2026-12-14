"""One process of the Stage 11 restart test.

--phase pause : send a write request, stop at the approval interrupt, exit (the "crash").
--phase resume: a new process opens the same SQLite file and thread, finds the pending
                approval, resumes it with the decision and finishes.
The approval node prints to stderr each time it runs; the caller counts those lines.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from langchain_core.messages import HumanMessage  # noqa: E402
from langgraph.types import Command  # noqa: E402

from app.graph import build_stage11_graph, build_stage11_hardened_graph  # noqa: E402
from app.state import Context  # noqa: E402
from run import open_persistence  # noqa: E402
from scripts.experiments.common import measured_invoke, strip_private  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["pause", "resume"], required=True)
    parser.add_argument("--db", required=True)
    parser.add_argument("--thread", required=True)
    parser.add_argument("--text", default="")
    parser.add_argument("--decision", default='{"action": "approve"}')
    parser.add_argument("--hardened", action="store_true", help="use the Stage 11 graph with the write guard")
    args = parser.parse_args()
    config = {"configurable": {"thread_id": args.thread}}
    context = Context(user_id="eval-stage11")
    with open_persistence(args.db, in_memory=False) as (saver, store):
        graph = (build_stage11_hardened_graph if args.hardened else build_stage11_graph)(checkpointer=saver, store=store)
        pending_before = [item.value for item in graph.get_state(config).interrupts]
        if args.phase == "pause":
            row = measured_invoke(graph, args.text, config, context=context, recursion_limit=60)
        else:
            row = measured_invoke(graph, "(resume)", config, context=context, recursion_limit=60,
                                  inputs=Command(resume=json.loads(args.decision)))
        state = graph.get_state(config)
        output = {
            "phase": args.phase,
            "pid": os.getpid(),
            "pending_approvals_at_start": pending_before,
            "interrupted": bool(row["_result"].get("__interrupt__")),
            "interrupt_payload": [item.value for item in row["_result"].get("__interrupt__", [])],
            "pending_approvals_at_end": [item.value for item in state.interrupts],
            "approvals": state.values.get("approvals", []),
            **strip_private(row),
        }
    print(json.dumps(output, default=str))


if __name__ == "__main__":
    main()
