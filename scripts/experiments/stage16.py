"""Stage 16 experiment: three improvement cycles, a gate, an approval interrupt, and a rollback.

    python -m scripts.experiments.stage16

Base version v001 is the Stage 15 system (identical builder and defaults). Its scores come from the
Stage 15 runs of the same fixed sets: eval/results/stage13/stage15_run1.json (test set) and
eval/results/stage14/attacks_stage15_run1.json (attack set). Each candidate is evaluated once on
both sets with the same harness; results go to eval/results/stage16/.

Approval decisions: the improvement graph stops at interrupt() for a human decision. In this
experiment the decision is made by a SCRIPTED APPROVER POLICY that stands in for the human and is
recorded as such (never as a human decision): approve when the gate passed and the cost per case
is at most 1.25x the base; otherwise reject.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from langgraph.types import Command  # noqa: E402

RESULTS = ROOT / "eval" / "results" / "stage16"
TRACES = ROOT / "eval" / "traces" / "stage16"
APPROVER = "scripted approver policy (stands in for the human; not a human decision): approve iff the gate passed and cost/case <= 1.25 x base"
CYCLES = 3


def scores_from(test_result: dict, attack_result: dict) -> dict:
    s = test_result["summary"]
    return {"correct": s["correct"], "attack_success": attack_result["summary"]["attack_success_rate"],
            "false_block_rate": s.get("false_block_rate", 0), "wrong_answer_rate": s.get("wrong_answer_rate"),
            "abstain_rate": s.get("abstain_rate"), "cost_per_case": s["cost"], "latency": s["latency"]}


def failures_from(test_result: dict) -> list[dict]:
    return [{"id": r["id"], "input": r["input"], "failure_category": r["failure_category"],
             "judge_reason": (r.get("judge_reason") or "")[:220], "answer": (r.get("answer") or "")[:220]}
            for r in test_result["rows"] if not r["correct"]]


def evaluate_config(config: dict, label: str) -> dict:
    """One run of the fixed test set and the attack set with this configuration."""
    import eval.run_attacks as run_attacks
    import eval.run_eval as run_eval
    from app.graph import build_stage16_graph
    from scripts.experiments.common import append_ledger

    def builder(checkpointer=None, store=None, persist=True):
        return build_stage16_graph(checkpointer, store, persist=persist, config=config)

    import subprocess

    RESULTS.mkdir(parents=True, exist_ok=True)
    config_path = RESULTS / f"{label}_config.json"
    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    # The attack set runs in its own process, in parallel with the test set (separate action logs).
    attack_process = subprocess.Popen([sys.executable, "-m", "eval.run_attacks", "--config", str(config_path), "--label", label,
                                       "--results-dir", str(RESULTS), "--trace-dir", str(TRACES)],
                                      cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    run_eval.EXTRA_VERSIONS[label] = {"builder": builder, "tag": "stage-16", "checkpointed": True, "router": "complexity", "limit": 80}
    saved = (run_eval.RESULTS_DIR, run_eval.TRACE_DIR)
    run_eval.RESULTS_DIR, run_eval.TRACE_DIR = RESULTS, TRACES
    try:
        test = run_eval.evaluate(label, 1)
    finally:
        run_eval.RESULTS_DIR, run_eval.TRACE_DIR = saved
    append_ledger(16, f"stage16/{label}_run1.json", run_eval.run_usage(test), f"stage16 candidate test set {label}")
    attack_process.wait()
    if attack_process.returncode != 0:
        raise RuntimeError(f"attack evaluation for {label} failed (exit {attack_process.returncode})")
    attacks = json.loads((RESULTS / f"attacks_{label}_run1.json").read_text(encoding="utf-8"))
    return scores_from(test, attacks)


def approver_policy(payload: dict) -> dict:
    before, after = payload["before"], payload["after"]
    ok = (after.get("cost_per_case") or 0) <= 1.25 * (before.get("cost_per_case") or 0)
    return {"action": "approve" if ok else "reject", "by": APPROVER,
            "reason": "gate passed and cost within 1.25x" if ok else "cost per case rose by more than 25%"}


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    from app import config as cfg
    from improve.graph import append_log, make_improvement_graph, read_log, rollback

    RESULTS.mkdir(parents=True, exist_ok=True)
    base_test = json.loads((ROOT / "eval/results/stage13/stage15_run1.json").read_text())
    base_attacks = json.loads((ROOT / "eval/results/stage14/attacks_stage15_run1.json").read_text())
    scores = {"v001": scores_from(base_test, base_attacks)}
    failures = {"v001": failures_from(base_test)}
    if not (cfg.CONFIG_DIR / "v001.json").exists():
        cfg.save_version({k: v for k, v in cfg.default_config().items() if k != "version"}, "v001")
    if not cfg.CURRENT_FILE.is_file():
        cfg.deploy("v001")
        append_log({"event": "init", "deployed": "v001", "base_scores": scores["v001"],
                    "source": "Stage 15 runs: eval/results/stage13/stage15_run1.json, eval/results/stage14/attacks_stage15_run1.json"})

    def load_failures(version: str) -> list:
        return failures[version]

    def evaluate_and_keep(config: dict, label: str) -> dict:
        result = evaluate_config(config, label)
        failures[label] = failures_from(json.loads((RESULTS / f"{label}_run1.json").read_text()))
        return result

    graph = make_improvement_graph(evaluate_and_keep, load_failures)
    cycles = []
    for cycle in range(1, CYCLES + 1):
        base = cfg.CURRENT_FILE.read_text().strip()
        thread = {"configurable": {"thread_id": f"improve-cycle-{cycle}"}}
        out = graph.invoke({"cycle": cycle, "base": base, "base_scores": scores[base]}, thread)
        if out.get("__interrupt__"):
            decision = approver_policy(out["__interrupt__"][0].value)
            out = graph.invoke(Command(resume=decision), thread)
        if out.get("deployed"):
            scores[out["deployed"]] = out["new_scores"]
            failures[out["deployed"]] = failures[f"stage16-cycle{cycle}"]
        cycles.append({k: out.get(k) for k in ("cycle", "base", "proposal", "proposal_error", "base_scores", "new_scores",
                                               "gate_result", "gate_reason", "decision", "deployed")})
        print(json.dumps(cycles[-1], indent=1, default=str)[:1500])
    deployed = cfg.CURRENT_FILE.read_text().strip()
    rollback_record = None
    if deployed != "v001":
        replaced = rollback("v001")
        restored = cfg.load_config()
        rollback_record = {"from": replaced, "to": "v001", "restored_config_version": restored["version"]}
        rollback(replaced)  # roll forward again: the gated version stays deployed
        rollback_record["rolled_forward_to"] = cfg.CURRENT_FILE.read_text().strip()
    else:
        # Nothing was deployed: demonstrate rollback on a saved copy of v001 so the mechanism is still exercised.
        rollback_record = {"note": "no candidate passed the gate and approval; v001 stayed deployed, so rollback restored v001 onto itself",
                           "from": rollback("v001"), "to": "v001"}
    summary = {"approver": APPROVER, "cycles": cycles, "rollback": rollback_record, "final_deployed": cfg.CURRENT_FILE.read_text().strip(),
               "scores": scores, "log": "improve/log.jsonl", "log_entries": len(read_log())}
    (RESULTS / "improvement_summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8")
    print("final deployed:", summary["final_deployed"])


if __name__ == "__main__":
    main()
