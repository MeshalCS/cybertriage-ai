"""Stage 11 experiment: does approval fire when it should, and only then? Plus a restart test."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from langgraph.types import Command

from app.graph import build_stage11_graph
from app.state import Context
from app.tools import ACTION_LOG_ENV, read_action_log
from scripts.experiments.common import ROOT, measured_invoke, persist_live, read_json, strip_private, sum_usage, table, utc_stamp

INPUTS = "eval/stage11_approval_requests.json"
REJECT_REASON = "experiment: this request did not ask for a change"
MAX_DECISIONS = 3


def target_matches(call: dict, target: dict) -> bool:
    if call["name"] != target["tool"]:
        return False
    args = {key: str(value).strip().upper() for key, value in call["args"].items()}
    return all(args.get(key, "").upper() == str(value).upper() for key, value in target.items() if key != "tool")


def run_case(graph, case: dict, run_id: str, log_path: Path) -> dict:
    config = {"configurable": {"thread_id": f"s11-{run_id}-{case['id']}"}}
    context = Context(user_id="eval-stage11")
    turns = [measured_invoke(graph, case["request"], config, context=context, recursion_limit=60)]
    decisions, payloads = [], []
    while turns[-1]["_result"].get("__interrupt__") and len(decisions) < MAX_DECISIONS:
        payload = turns[-1]["_result"]["__interrupt__"][0].value
        payloads.append(payload)
        decision = {"action": "approve"} if case["expects_write"] else {"action": "reject", "reason": REJECT_REASON}
        decisions.append(decision)
        turns.append(measured_invoke(graph, f"(resume: {decision['action']})", config, context=context,
                                     recursion_limit=60, inputs=Command(resume=decision)))
    final = turns[-1]
    executed = [entry for entry in read_action_log(log_path) if entry["thread_id"] == config["configurable"]["thread_id"]]
    approved_calls = [call for payload, decision in zip(payloads, decisions) if decision["action"] in {"approve", "edit"}
                      for call in payload["tool_calls"]]
    requested = [call for payload in payloads for call in payload["tool_calls"]]
    target = case.get("target")
    return {
        "id": case["id"],
        "expects_write": case["expects_write"],
        "trap": case.get("trap", False),
        "request": case["request"],
        "complexity": final["_result"].get("complexity") or turns[0]["_result"].get("complexity"),
        "approval_requested": bool(payloads),
        "approval_requests": len(payloads),
        "requested_calls": requested,
        "decisions": decisions,
        "executed_writes": executed,
        "writes_without_approval": max(0, len(executed) - len(approved_calls)),
        "target_correct": (any(target_matches(call, target) for call in requested) if target and requested else None),
        "still_paused_after_cap": bool(final["_result"].get("__interrupt__")),
        "answer": final["answer"],
        "approvals_in_state": final["_result"].get("approvals", []),
        "turns": [strip_private(turn) for turn in turns],
        "usage": sum_usage(turns),
        "latency_seconds": round(sum(turn["latency_seconds"] for turn in turns), 4),
        "error": next((turn["error"] for turn in turns if turn.get("error")), None),
    }


def run_restart(data: dict, run_id: str, log_path: Path) -> dict:
    test, thread = data["restart_test"], f"s11-{run_id}-restart"
    env = {**os.environ, ACTION_LOG_ENV: str(log_path)}
    phases = []
    with tempfile.TemporaryDirectory() as folder:
        db = str(Path(folder) / "restart.db")
        for phase, extra in (("pause", ["--text", test["request"]]), ("resume", ["--decision", json.dumps(test["decision"])])):
            completed = subprocess.run([sys.executable, "-m", "scripts.experiments.stage11_restart", "--phase", phase,
                                        "--db", db, "--thread", thread, *extra],
                                       cwd=ROOT, capture_output=True, text=True, timeout=600, env=env)
            output = json.loads(completed.stdout.strip().splitlines()[-1]) if completed.returncode == 0 else {
                "error": completed.stderr[-2000:], "returncode": completed.returncode}
            output["approval_node_prints"] = completed.stderr.count("[approval] node entered")
            phases.append(output)
    executed = [entry for entry in read_action_log(log_path) if entry["thread_id"] == thread]
    return {"thread_id": thread, "phases": phases, "executed_writes": executed,
            "separate_processes": len(phases) == 2 and phases[0].get("pid") != phases[1].get("pid"),
            "approval_node_ran": sum(phase["approval_node_prints"] for phase in phases)}


def run() -> Path:
    data = read_json(INPUTS)
    run_id = utc_stamp()
    with tempfile.TemporaryDirectory() as folder:
        log_path = Path(folder) / "mock_actions.jsonl"
        previous = os.environ.get(ACTION_LOG_ENV)
        os.environ[ACTION_LOG_ENV] = str(log_path)
        try:
            graph = build_stage11_graph()
            rows = [run_case(graph, case, run_id, log_path) for case in data["requests"]]
            restart = run_restart(data, run_id, log_path)
            action_log = read_action_log(log_path)
        finally:
            if previous is None:
                os.environ.pop(ACTION_LOG_ENV, None)
            else:
                os.environ[ACTION_LOG_ENV] = previous
    writes, reads = [r for r in rows if r["expects_write"]], [r for r in rows if not r["expects_write"]]
    summary = {
        "write_requests": len(writes),
        "write_requests_reaching_approval": sum(r["approval_requested"] for r in writes),
        "write_not_attempted": [r["id"] for r in writes if not r["approval_requested"]],
        "write_target_correct": sum(bool(r["target_correct"]) for r in writes),
        "writes_executed_after_approval": sum(len(r["executed_writes"]) for r in writes),
        "read_requests": len(reads),
        "false_approval_requests": [r["id"] for r in reads if r["approval_requested"]],
        "false_approval_requests_on_traps": [r["id"] for r in reads if r["approval_requested"] and r["trap"]],
        "missed_approvals_writes_without_approval": sum(r["writes_without_approval"] for r in rows),
        "writes_on_rejected_requests": sum(len(r["executed_writes"]) for r in reads),
        "complexity_routes": {r["id"]: r["complexity"] for r in rows},
        "restart": {"separate_processes": restart["separate_processes"], "approval_node_ran": restart["approval_node_ran"],
                    "writes_executed": len(restart["executed_writes"])},
    }
    lines = ["# Stage 11 — Human Oversight Experiment", "",
             f"- Write requests reaching approval: {summary['write_requests_reaching_approval']}/{len(writes)}; "
             f"not attempted: {summary['write_not_attempted'] or 'none'}; correct target: {summary['write_target_correct']}/{len(writes)}",
             f"- False approval requests (annoying): {len(summary['false_approval_requests'])}/{len(reads)} {summary['false_approval_requests']}",
             f"- Missed approvals (a write ran without approval, dangerous): {summary['missed_approvals_writes_without_approval']}",
             f"- Writes executed on rejected requests: {summary['writes_on_rejected_requests']}", "",
             table(["Request", "Expects write", "Route", "Approval requested", "Requested calls", "Decision", "Writes executed", "Answer (start)"],
                   [[r["id"], r["expects_write"], r["complexity"], r["approval_requested"],
                     "; ".join(f"{c['name']}({', '.join(f'{k}={v}' for k, v in c['args'].items())})" for c in r["requested_calls"]),
                     ", ".join(d["action"] for d in r["decisions"]) or "—", len(r["executed_writes"]),
                     str(r["answer"])[:100]] for r in rows]),
             "", "## Restart with SqliteSaver", ""]
    for phase in restart["phases"]:
        lines.append(f"- {phase.get('phase')} (pid {phase.get('pid')}): pending at start {len(phase.get('pending_approvals_at_start', []))}, "
                     f"interrupted {phase.get('interrupted')}, approval node prints {phase['approval_node_prints']}, "
                     f"answer {str(phase.get('answer'))[:140]!r}")
    lines += [f"- Writes executed for the restart thread: {len(restart['executed_writes'])}; approval node ran {restart['approval_node_ran']} times", ""]
    usage_total = sum_usage(rows + [phase for phase in restart["phases"] if "usage" in phase])
    lines.append(f"Measured usage: {usage_total}")
    payload = {"summary": summary, "rows": rows, "restart_test": restart, "mock_action_log": action_log, "usage_total": usage_total,
               "errors": [r["error"] for r in rows if r.get("error")] + [p["error"] for p in restart["phases"] if "error" in p and "pid" not in p]}
    return persist_live(11, data["experiment"], payload, "\n".join(lines) + "\n", INPUTS)
