"""Stage 6 experiment: what a checkpointer remembers, and what trimming saves and loses."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from app.graph import build_stage06_graph
from run import format_state
from scripts.experiments.common import (
    ROOT,
    fact_checks,
    measured_invoke,
    persist_live,
    read_json,
    strip_private,
    sum_usage,
    table,
    utc_stamp,
)

INPUTS = "eval/stage06_conversations.json"


def _answer_calls(row: dict) -> list[dict]:
    """Model calls that see the conversation history (not the last-message classifier)."""
    return [call for call in row["llm_calls"] if call.get("node") in {"agent", "answer_general"}]


def run_four_turn_conditions(data: dict, run_id: str) -> tuple[list[dict], dict]:
    rows, snapshot = [], {}
    for condition in data["conditions"]:
        graph = build_stage06_graph(persist=(condition != "no_checkpointer"))
        for case in data["four_turn_conversation"]:
            if condition == "no_checkpointer":
                config = {}
            elif condition == "same_thread":
                config = {"configurable": {"thread_id": f"s6-{run_id}-same"}}
            else:
                config = {"configurable": {"thread_id": f"s6-{run_id}-new-t{case['turn']}"}}
            row = measured_invoke(graph, case["text"], config)
            checks = fact_checks(row["answer"], case["recall_checks"])
            rows.append({
                "part": "four_turn",
                "condition": condition,
                "turn": case["turn"],
                "thread_id": (config.get("configurable") or {}).get("thread_id"),
                **strip_private(row),
                "recall_checks": checks,
                "recalled_all": all(checks.values()) if checks else None,
                "history_messages_sent_to_answer_node": [call["messages_sent"] - 1 for call in _answer_calls(row)],
            })
            if condition == "same_thread" and case["turn"] == 3:
                values = graph.get_state(config).values
                snapshot = {
                    "after_turn": 3,
                    "thread_id": config["configurable"]["thread_id"],
                    "state_values_formatted": format_state(values, width=200),
                    "message_count": len(values.get("messages", [])),
                    "state_history_length": len(list(graph.get_state_history(config))),
                }
    return rows, snapshot


def run_trimming(data: dict, run_id: str) -> list[dict]:
    rows = []
    for label, max_messages in data["trimming_settings"].items():
        graph = build_stage06_graph(max_messages=max_messages)
        config = {"configurable": {"thread_id": f"s6-{run_id}-15-{label}"}}
        for turn, text in enumerate(data["fifteen_turn_conversation"], start=1):
            row = measured_invoke(graph, text, config)
            answer_calls = _answer_calls(row)
            checks = fact_checks(row["answer"], data["fifteen_turn_recall_checks"].get(str(turn), {}))
            rows.append({
                "part": "fifteen_turn",
                "setting": label,
                "max_messages": max_messages,
                "turn": turn,
                **strip_private(row),
                "answer_node_input_tokens": (
                    sum(call["input_tokens"] for call in answer_calls)
                    if answer_calls and all(call.get("input_tokens") is not None for call in answer_calls)
                    else None
                ),
                "answer_node_calls": len(answer_calls),
                "max_history_messages_sent": max((call["messages_sent"] - 1 for call in answer_calls), default=None),
                "recall_checks": checks,
            })
    return rows


def run_restart(data: dict, run_id: str) -> dict:
    test = data["restart_test"]
    thread_id = f"s6-{run_id}-restart"
    with tempfile.TemporaryDirectory() as folder:
        db = str(Path(folder) / "restart.db")
        phases = []
        for text in (test["first_process"], test["second_process"]):
            completed = subprocess.run(
                [sys.executable, "-m", "scripts.experiments.stage06_restart", "--db", db, "--thread", thread_id, "--text", text],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=300,
            )
            if completed.returncode != 0:
                phases.append({"error": completed.stderr[-2000:], "returncode": completed.returncode})
                break
            phases.append(json.loads(completed.stdout.strip().splitlines()[-1]))
    second = phases[-1] if len(phases) == 2 else {}
    return {
        "thread_id": thread_id,
        "phases": phases,
        "separate_processes": len(phases) == 2 and phases[0].get("pid") != phases[1].get("pid"),
        "recall_checks": fact_checks(second.get("answer"), test["recall_checks"]) if second else {},
    }


def _markdown(rows4, snapshot, rows15, restart, usage) -> str:
    lines = ["# Stage 6 — Short-Term Memory Experiment", ""]
    lines += ["## 4-turn conversation, three ways", ""]
    body = []
    for row in rows4:
        if row["recall_checks"]:
            body.append([row["condition"], row["turn"], ", ".join(f"{k}={'yes' if v else 'no'}" for k, v in row["recall_checks"].items()),
                         row["usage"]["input_tokens"], row["latency_seconds"]])
    lines += [table(["Condition", "Turn", "Automatic recall checks", "Input tokens (turn)", "Latency (s)"], body), ""]
    lines += [f"State after three turns on one thread: {snapshot.get('message_count')} messages, "
              f"`len(get_state_history(config))` = {snapshot.get('state_history_length')}.", ""]
    lines += ["## 15-turn conversation: input tokens per turn", ""]
    by_turn = {}
    for row in rows15:
        by_turn.setdefault(row["turn"], {})[row["setting"]] = row
    body = []
    for turn, settings in sorted(by_turn.items()):
        trimmed, untrimmed = settings.get("trimmed", {}), settings.get("untrimmed", {})
        body.append([turn, untrimmed.get("answer_node_input_tokens"), trimmed.get("answer_node_input_tokens"),
                     untrimmed.get("max_history_messages_sent"), trimmed.get("max_history_messages_sent")])
    lines += [table(["Turn", "Untrimmed: answer-node input tokens", "Trimmed (20 msgs): answer-node input tokens",
                     "Untrimmed: history msgs sent", "Trimmed: history msgs sent"], body), ""]
    for setting in ("untrimmed", "trimmed"):
        last = by_turn.get(15, {}).get(setting, {})
        lines.append(f"- Turn 15 recall ({setting}): {last.get('recall_checks')} — answer: {str(last.get('answer'))[:160]!r}")
    lines += ["", "## Restart with SqliteSaver (two separate processes)", ""]
    for index, phase in enumerate(restart["phases"], start=1):
        lines.append(f"- Process {index} (pid {phase.get('pid')}): messages in thread before = {phase.get('messages_in_thread_before')}; "
                     f"answer = {str(phase.get('answer'))[:200]!r}")
    lines += [f"- Separate processes: {restart['separate_processes']}; recall checks in process 2: {restart['recall_checks']}", ""]
    lines += [f"Measured usage for the whole experiment: {usage}", "",
              "Recall checks are automatic substring checks. Answers are in the raw JSON for review."]
    return "\n".join(lines) + "\n"


def run() -> Path:
    data = read_json(INPUTS)
    run_id = utc_stamp()
    rows4, snapshot = run_four_turn_conditions(data, run_id)
    rows15 = run_trimming(data, run_id)
    restart = run_restart(data, run_id)
    restart_rows = [phase for phase in restart["phases"] if "usage" in phase]
    usage = sum_usage(rows4 + rows15 + restart_rows)
    errors = [
        {"part": row["part"], "turn": row["turn"], "error": row["error"]}
        for row in rows4 + rows15 if row.get("error")
    ] + [phase for phase in restart["phases"] if "error" in phase and "pid" not in phase]
    summary = {
        "four_turn": {
            row["condition"] + f"_turn{row['turn']}": row["recall_checks"] for row in rows4 if row["recall_checks"]
        },
        "state_after_three_turns": {k: v for k, v in snapshot.items() if k != "state_values_formatted"},
        "fifteen_turn_answer_node_input_tokens": {
            setting: [row["answer_node_input_tokens"] for row in rows15 if row["setting"] == setting]
            for setting in data["trimming_settings"]
        },
        "restart_recall_checks": restart["recall_checks"],
    }
    payload = {
        "summary": summary,
        "four_turn_rows": rows4,
        "state_snapshot_after_three_turns": snapshot,
        "fifteen_turn_rows": rows15,
        "restart_test": restart,
        "usage_total": usage,
        "errors": errors,
    }
    return persist_live(6, data["experiment"], payload, _markdown(rows4, snapshot, rows15, restart, usage), INPUTS)
