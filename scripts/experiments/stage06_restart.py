"""One process of the Stage 6 restart test: open the SQLite checkpoints, run one turn, exit.

Run twice with the same --db and --thread. The second process shares nothing in memory
with the first, so any recall must come from the SQLite file.
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from langgraph.checkpoint.sqlite import SqliteSaver  # noqa: E402

from app.graph import build_stage06_graph  # noqa: E402
from scripts.experiments.common import measured_invoke, strip_private  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--thread", required=True)
    parser.add_argument("--text", required=True)
    args = parser.parse_args()
    config = {"configurable": {"thread_id": args.thread}}
    with SqliteSaver.from_conn_string(args.db) as saver:
        graph = build_stage06_graph(checkpointer=saver)
        messages_before = len(graph.get_state(config).values.get("messages", []))
        row = measured_invoke(graph, args.text, config)
        history_length = len(list(graph.get_state_history(config)))
    print(json.dumps({
        "pid": os.getpid(),
        "messages_in_thread_before": messages_before,
        "checkpoints_after": history_length,
        **strip_private(row),
    }, default=str))


if __name__ == "__main__":
    main()
