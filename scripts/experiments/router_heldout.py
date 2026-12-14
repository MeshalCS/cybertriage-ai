"""Check a complexity router on requests that were NOT used to design it (Stage 13 fix validation).

    python -m scripts.experiments.router_heldout stage12 stage13

Held-out sets, all labelled before Stage 13:
  * eval/stage10_requests.json: 30 requests labelled simple / predictable / complex (Stage 10);
  * eval/stage08_policy_questions.json: 15 policy questions + 3 unanswerable policy probes -> predictable;
  * eval/stage11_approval_requests.json: the 10 write requests -> complex (a change request).
Only the router runs (one structured call per request). Results:
eval/results/stage13/router_heldout_<version>.json.
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from langchain_core.messages import HumanMessage  # noqa: E402

from scripts.experiments.common import RESULTS_DIR, UsageCollector, append_ledger, read_json, utc_now  # noqa: E402

LEVELS = ("simple", "predictable", "complex")


def heldout_cases() -> list[dict]:
    cases = [{"set": "stage10", "id": r["id"], "input": r["request"], "expected": r["class"]}
             for r in read_json("eval/stage10_requests.json")["requests"]]
    policy = read_json("eval/stage08_policy_questions.json")
    cases += [{"set": "stage08", "id": q["id"], "input": q["question"], "expected": "predictable"}
              for q in policy["questions"] + policy["no_answer_probes"]]
    cases += [{"set": "stage11", "id": r["id"], "input": r["request"], "expected": "complex"}
              for r in read_json("eval/stage11_approval_requests.json")["requests"] if r["expects_write"]]
    return cases


def routers() -> dict:
    from app import nodes

    available = {"stage12": lambda: nodes.make_complexity_classifier(nodes.OVERSIGHT_COMPLEXITY_DESCRIPTIONS)}
    if hasattr(nodes, "make_guarded_complexity_classifier"):
        available["stage13"] = nodes.make_guarded_complexity_classifier
    return available


def evaluate_router(version: str) -> dict:
    classify = routers()[version]()
    collector = UsageCollector()
    rows = []
    from langchain_core.runnables import RunnableLambda

    for case in heldout_cases():
        # RunnableLambda gives the node a run context, so the usage callback sees its model call.
        predicted = RunnableLambda(classify).invoke({"messages": [HumanMessage(case["input"])]}, {"callbacks": [collector]})["complexity"]
        rows.append({**case, "predicted": predicted, "ok": predicted == case["expected"],
                     "direction": None if predicted == case["expected"] else
                     ("too simple" if LEVELS.index(predicted) < LEVELS.index(case["expected"]) else "too complex")})
    by_set = {name: round(sum(r["ok"] for r in rows if r["set"] == name) / sum(r["set"] == name for r in rows), 3)
              for name in ("stage10", "stage08", "stage11")}
    result = {"version": version, "timestamp_utc": utc_now(), "cases": len(rows),
              "accuracy": round(sum(r["ok"] for r in rows) / len(rows), 3), "accuracy_by_set": by_set,
              "misroutes": dict(Counter(r["direction"] for r in rows if r["direction"])),
              "confusion": {e: dict(Counter(r["predicted"] for r in rows if r["expected"] == e)) for e in LEVELS},
              "usage": collector.summary(), "rows": rows}
    (RESULTS_DIR / "stage13").mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "stage13" / f"router_heldout_{version}.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    append_ledger(13, f"stage13/router_heldout_{version}.json", result["usage"], f"held-out router check {version}")
    return result


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    for version in sys.argv[1:] or ["stage12"]:
        result = evaluate_router(version)
        print(version, {k: result[k] for k in ("accuracy", "accuracy_by_set", "misroutes", "confusion")})


if __name__ == "__main__":
    main()
