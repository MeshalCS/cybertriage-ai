"""Run live experiments and preserve raw, timestamped outputs for review."""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.errors import GraphRecursionError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.graph import (
    build_graph,
    build_prebuilt_agent,
    build_stage02_graph,
    build_stage03_graph,
    build_stage04_graph,
    build_stage05_graph,
    invoke_stage05,
)
from app.nodes import ORIGINAL_INTENT_DESCRIPTIONS, REVISED_INTENT_DESCRIPTIONS

RESULTS_DIR = ROOT / "eval" / "results"
RECURSION_LIMIT = 12


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(relative_path: str) -> dict:
    return json.loads((ROOT / relative_path).read_text(encoding="utf-8"))


def read_jsonl(relative_path: str) -> list[dict]:
    return [
        json.loads(line)
        for line in (ROOT / relative_path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def output_details(result: dict) -> dict:
    messages = result.get("messages", [])
    answer = messages[-1].content if messages else None
    calls = [
        {"name": call["name"], "args": call["args"]}
        for message in messages
        for call in getattr(message, "tool_calls", [])
    ]
    usages = list(result.get("model_usage", []))
    usages.extend(
        dict(message.usage_metadata)
        for message in messages
        if isinstance(message, AIMessage) and message.usage_metadata
    )
    has_structured_router = "intent" in result
    ai_messages = [message for message in messages if isinstance(message, AIMessage)]
    expected_usage_records = len(ai_messages) + len(result.get("model_usage", []))
    complete = (
        not has_structured_router
        and expected_usage_records > 0
        and len(usages) == expected_usage_records
    )
    if has_structured_router:
        usage_status = "partial; structured classifier usage metadata is not exposed"
    elif complete:
        usage_status = "complete"
    elif usages:
        usage_status = "partial; usage metadata was missing for one or more model calls"
    else:
        usage_status = "unavailable; model returned no usage metadata"
    total_tokens = (
        sum(item["total_tokens"] for item in usages)
        if complete and all("total_tokens" in item for item in usages)
        else None
    )
    return {
        "answer": answer,
        "intent": result.get("intent"),
        "tool_calls": calls,
        "token_usage": {
            "status": usage_status,
            "per_call": usages,
            "total_tokens": total_tokens,
        },
        "error": result.get("error"),
    }


def invoke_case(graph, stage: int, text: str, version: str) -> dict:
    started = time.perf_counter()
    error = None
    result = {}
    try:
        inputs = {"messages": [HumanMessage(content=text)]}
        if stage == 5 and version == "stage-05":
            result = invoke_stage05(inputs, recursion_limit=RECURSION_LIMIT)
        else:
            result = graph.invoke(inputs, {"recursion_limit": RECURSION_LIMIT})
    except GraphRecursionError as exception:
        error = {"type": type(exception).__name__, "message": str(exception)}
    except Exception as exception:
        error = {"type": type(exception).__name__, "message": str(exception)}
    elapsed = round(time.perf_counter() - started, 6)
    details = output_details(result)
    details["latency_seconds"] = elapsed
    details["error"] = error or details["error"]
    details["timestamp_utc"] = utc_now()
    return details


def persist(stage: int, experiment_id: str, cases: list[dict], summary: dict | None = None) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = RESULTS_DIR / f"stage{stage:02d}_live_{stamp}.json"
    payload = {
        "stage": f"stage-{stage:02d}",
        "experiment_id": experiment_id,
        "timestamp_utc": utc_now(),
        "model_name": os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        "summary": summary or {},
        "results": cases,
        "student_review_required": True,
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def run_stage01() -> Path:
    data = read_json("eval/stage01_questions.json")
    graph = build_graph()
    rows = []
    for case in data["questions"]:
        actual = invoke_case(graph, 1, case["question"], "stage-01")
        rows.append({
            **case,
            "actual_response": actual["answer"],
            "token_usage": actual["token_usage"],
            "latency_seconds": actual["latency_seconds"],
            "tool_calls": actual["tool_calls"],
            "correctness": None,
            "unsupported_claims": None,
            "error": actual["error"],
            "student_review_required": True,
        })
    memory = data["separate_run_memory_test"]
    first = invoke_case(graph, 1, memory["first_request"], "stage-01")
    second = invoke_case(graph, 1, memory["second_request_in_a_fresh_invoke"], "stage-01")
    rows.append({
        "id": "S1-MEMORY",
        "first_actual_response": first["answer"],
        "second_actual_response": second["answer"],
        "first_latency_seconds": first["latency_seconds"],
        "second_latency_seconds": second["latency_seconds"],
        "observation": None,
        "student_review_required": True,
    })
    return persist(1, data["experiment"], rows)


def run_stage02() -> Path:
    data = read_json("eval/stage02_questions.json")
    rows = []
    for version, builder in (("stage-01", build_graph), ("stage-02", build_stage02_graph)):
        graph = builder()
        for case in data["questions"]:
            actual = invoke_case(graph, 2 if version == "stage-02" else 1, case["question"], version)
            rows.append({
                "version": version,
                **case,
                "actual_response": actual["answer"],
                "token_usage": actual["token_usage"],
                "latency_seconds": actual["latency_seconds"],
                "tool_calls": actual["tool_calls"],
                "quality_score": None,
                "error": actual["error"],
                "student_review_required": True,
            })
    return persist(2, data["experiment"], rows)


def run_stage03() -> Path:
    cases = read_jsonl("eval/routing.jsonl")
    if any(case.get("label_status") != "confirmed" for case in cases):
        raise ValueError(
            "Review the 20 draft labels in eval/routing.jsonl and change each "
            "label_status to 'confirmed' before scoring routing accuracy."
        )
    labels = ("alert_explanation", "severity_analysis", "alert_statistics", "investigation", "general")
    rows = []
    summaries = {}
    for version, descriptions in (
        ("original", ORIGINAL_INTENT_DESCRIPTIONS),
        ("revised", REVISED_INTENT_DESCRIPTIONS),
    ):
        graph = build_stage03_graph(descriptions=descriptions)
        confusion = {actual: {predicted: 0 for predicted in labels} for actual in labels}
        predictions = []
        for case in cases:
            actual = invoke_case(graph, 3, case["input"], version)
            predicted = actual["intent"]
            if predicted in confusion[case["expected_intent"]]:
                confusion[case["expected_intent"]][predicted] += 1
            predictions.append({"case_id": case["case_id"], "predicted": predicted})
            rows.append({
                "version": version,
                **case,
                "predicted_intent": predicted,
                "correct": predicted == case["expected_intent"],
                "latency_seconds": actual["latency_seconds"],
                "token_usage": actual["token_usage"],
                "error": actual["error"],
            })
        correct = sum(row["correct"] for row in rows if row["version"] == version)
        summaries[version] = {
            "accuracy": correct / len(cases),
            "correct": correct,
            "total": len(cases),
            "confusion_matrix": confusion,
            "predictions": predictions,
        }
    path = persist(3, "intent-routing-original-vs-revised-descriptions", rows, summaries)
    return path


def run_stage04() -> Path:
    data = read_json("eval/stage04_requests.json")
    graph = build_stage04_graph()
    rows = []
    for case in data["requests"]:
        actual = invoke_case(graph, 4, case["request"], "stage-04")
        rows.append({
            **case,
            "actual_response": actual["answer"],
            "tool_calls": actual["tool_calls"],
            "latency_seconds": actual["latency_seconds"],
            "token_usage": actual["token_usage"],
            "task_success": None,
            "error": actual["error"],
            "student_review_required": True,
        })
    return persist(4, data["experiment"], rows)


def run_stage05() -> Path:
    data = read_json("eval/stage05_requests.json")
    versions = (
        ("stage-04", build_stage04_graph),
        ("stage-05", build_stage05_graph),
        ("prebuilt-create-agent", build_prebuilt_agent),
    )
    rows = []
    for version, builder in versions:
        graph = builder()
        for case in data["requests"]:
            actual = invoke_case(graph, 5, case["request"], version)
            rows.append({
                "version": version,
                **case,
                "actual_response": actual["answer"],
                "tool_calls": actual["tool_calls"],
                "latency_seconds": actual["latency_seconds"],
                "token_usage": actual["token_usage"],
                "task_success": None,
                "error": actual["error"],
                "student_review_required": True,
            })
    return persist(5, data["experiment"], rows)


RUNNERS = {1: run_stage01, 2: run_stage02, 3: run_stage03, 4: run_stage04, 5: run_stage05}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, type=int, choices=RUNNERS)
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit(
            "BLOCKED: set OPENAI_API_KEY in .env before running live experiments. "
            "No model responses or scores were generated."
        )
    try:
        output_path = RUNNERS[args.stage]()
    except Exception as error:
        raise SystemExit(f"Experiment failed: {type(error).__name__}: {error}") from error
    print(f"Raw results written to {output_path.relative_to(ROOT)}")
    print("Review answers and subjective scores before reporting them.")


if __name__ == "__main__":
    main()
