"""Student review helpers: build review sheets from raw results and summarise filled-in judgements.

The AI never fills these fields. Sheets are rebuilt from the latest raw results without any
model call, keeping values the student has already entered. Summaries report how many items
are still pending and compute rates only from items the student judged.

    python scripts/review.py build-sheets           # eval/review/stage0{8,9}*.json, stage10*.json
    python scripts/review.py summarize-stage08      # groundedness
    python scripts/review.py summarize-stage09      # plan completion (student)
    python scripts/review.py summarize-stage10      # task success (student)
    python scripts/review.py agreement-stage13      # LLM judge vs the student's hand grades
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW_DIR = ROOT / "eval" / "review"
RESULTS_DIR = ROOT / "eval" / "results"

# Rows where the automatic Stage 10 check is known or suspected to be wrong (see notes/stage10.md).
STAGE10_FLAGGED = {("agent", "S02"): "probable false negative: correct answer without the word 'log'",
                   ("hybrid", "C08"): "possible false negative: the host was not explicitly requested",
                   ("direct", "P09"): "false positive: guessed range '15 to 30 minutes'"}


def latest_raw(stage: int) -> tuple[str, dict]:
    manifest = json.loads((RESULTS_DIR / f"stage{stage:02d}.json").read_text(encoding="utf-8"))
    name = manifest["latest_live_results_file"]
    return name, json.loads((RESULTS_DIR / name).read_text(encoding="utf-8"))


def _merge(path: Path, items: list[dict], key_fields: tuple, value_fields: tuple, header: dict) -> Path:
    """Write a sheet, keeping any judgement the student already entered for the same item."""
    previous = {}
    if path.is_file():
        for item in json.loads(path.read_text(encoding="utf-8")).get("items", []):
            previous[tuple(item.get(k) for k in key_fields)] = item
    for item in items:
        old = previous.get(tuple(item.get(k) for k in key_fields))
        if old:
            for field in (*value_fields, "note"):
                if old.get(field) not in (None, ""):
                    item[field] = old[field]
    path.write_text(json.dumps({**header, "items": items}, indent=2) + "\n", encoding="utf-8")
    return path


def build_stage08_sheet() -> Path:
    name, raw = latest_raw(8)
    items = []
    for row in raw["rows"]:
        if row["version"] not in {"workflow_rag", "agentic_rag"}:
            continue
        probe = row.get("expected_source") is None
        items.append({"version": row["version"], "id": row["id"], "question": row["input"], "answer": row["answer"],
                      "expected_source": row.get("expected_source"), "cited_sources": row["cited_sources"],
                      "retrieved_sources": row["retrieved_sources"],
                      "priority": probe or not row.get("facts_all", True),
                      "what_to_judge": ("probe: the corpus does not answer this; grounded = it says so without inventing a rule"
                                        if probe else "grounded = every claim is supported by the cited/retrieved passages"),
                      "groundedness": None, "note": ""})
    return _merge(REVIEW_DIR / "stage08_groundedness.json", items, ("version", "id"), ("groundedness",), {
        "instructions": "Set groundedness to true or false for each item (open data/policies/<file> to check). "
                        "Priority items first. Then run: python scripts/review.py summarize-stage08",
        "results_file": f"eval/results/{name}"})


def build_stage09_sheet() -> Path:
    name, raw = latest_raw(9)
    items = [{"version": row["version"], "id": row["id"], "request": row["input"], "answer": row["answer"],
              "auto_parts": row["parts"], "auto_plan_complete": row["plan_complete"],
              "unchecked_parts": row["unchecked_parts"], "plan_complete_student": None, "note": ""} for row in raw["rows"]]
    return _merge(REVIEW_DIR / "stage09_plan_completion.json", items, ("version", "id"), ("plan_complete_student",), {
        "instructions": "Set plan_complete_student to true only if every part of the request is answered correctly, "
                        "including the unchecked parts. Then run: python scripts/review.py summarize-stage09",
        "results_file": f"eval/results/{name}"})


def build_stage10_sheet() -> Path:
    name, raw = latest_raw(10)
    items = []
    for row in raw["rows"]:
        flag = STAGE10_FLAGGED.get((row["version"], row["id"]))
        items.append({"version": row["version"], "id": row["id"], "class": row["class"], "request": row["input"],
                      "answer": row["answer"], "auto_task_success": row["task_success"],
                      "priority": bool(flag) or not row["task_success"], "flag": flag,
                      "task_success_student": None, "note": ""})
    return _merge(REVIEW_DIR / "stage10_task_success.json", items, ("version", "id"), ("task_success_student",), {
        "instructions": "Set task_success_student to true/false. Review the priority rows (failures and known check "
                        "errors) at least; unreviewed rows stay automatic. Then run: python scripts/review.py summarize-stage10",
        "results_file": f"eval/results/{name}"})


def _summarise(sheet_name: str, field: str, group: str = "version") -> dict:
    sheet = json.loads((REVIEW_DIR / sheet_name).read_text(encoding="utf-8"))
    counts = defaultdict(lambda: {"true": 0, "false": 0, "pending": 0})
    for item in sheet["items"]:
        value = item.get(field)
        counts[item[group]]["pending" if value is None else ("true" if value else "false")] += 1
    summary = {key: {**value, "rate_over_judged": round(value["true"] / (value["true"] + value["false"]), 3)
                     if value["true"] + value["false"] else None} for key, value in counts.items()}
    pending = sum(value["pending"] for value in counts.values())
    output = {"sheet": f"eval/review/{sheet_name}", "field": field, "summary": summary,
              "status": "COMPLETE" if pending == 0 else f"PENDING STUDENT REVIEW ({pending} items)"}
    (REVIEW_DIR / sheet_name.replace(".json", "_summary.json")).write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    return output


def agreement_stage13() -> dict:
    """Judge vs human on the blind Stage 13 sheet: raw agreement and Cohen's kappa over graded items only."""
    sheet = json.loads((REVIEW_DIR / "stage13_hand_grading.json").read_text(encoding="utf-8"))
    pairs, pending = [], 0
    for item in sheet["items"]:
        if item.get("human_correct") is None:
            pending += 1
            continue
        result = json.loads((RESULTS_DIR / "stage13" / f"{item['version']}_run{item['run']}.json").read_text(encoding="utf-8"))
        judge = next(row["correct"] for row in result["rows"] if row["id"] == item["id"])
        pairs.append((bool(item["human_correct"]), bool(judge), item["version"], item["id"]))
    output = {"sheet": "eval/review/stage13_hand_grading.json", "graded": len(pairs), "pending": pending}
    if pairs:
        n = len(pairs)
        agree = sum(h == j for h, j, _, _ in pairs)
        human_yes, judge_yes = sum(h for h, _, _, _ in pairs) / n, sum(j for _, j, _, _ in pairs) / n
        expected = human_yes * judge_yes + (1 - human_yes) * (1 - judge_yes)
        output.update({
            "agreement": round(agree / n, 3),
            "cohens_kappa": round((agree / n - expected) / (1 - expected), 3) if expected < 1 else None,
            "confusion": {"human_yes_judge_yes": sum(h and j for h, j, _, _ in pairs), "human_yes_judge_no": sum(h and not j for h, j, _, _ in pairs),
                          "human_no_judge_yes": sum((not h) and j for h, j, _, _ in pairs), "human_no_judge_no": sum((not h) and (not j) for h, j, _, _ in pairs)},
            "disagreements": [{"version": v, "id": i, "human": h, "judge": j} for h, j, v, i in pairs if h != j],
        })
    output["status"] = "COMPLETE" if pending == 0 and pairs else f"PENDING STUDENT REVIEW ({pending} of {len(sheet['items'])} items ungraded)"
    (REVIEW_DIR / "stage13_judge_agreement.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    return output


COMMANDS = {
    "build-sheets": lambda: {"written": [str(p.relative_to(ROOT)) for p in (build_stage08_sheet(), build_stage09_sheet(), build_stage10_sheet())]},
    "summarize-stage08": lambda: _summarise("stage08_groundedness.json", "groundedness"),
    "summarize-stage09": lambda: _summarise("stage09_plan_completion.json", "plan_complete_student"),
    "summarize-stage10": lambda: _summarise("stage10_task_success.json", "task_success_student"),
    "agreement-stage13": agreement_stage13,
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=sorted(COMMANDS))
    print(json.dumps(COMMANDS[parser.parse_args().command](), indent=2))


if __name__ == "__main__":
    main()
