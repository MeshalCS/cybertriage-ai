"""Student review helpers: build review sheets from raw results and summarise filled-in judgements.

The AI never fills these fields. Sheets are rebuilt from the latest raw results without any
model call, keeping values the student has already entered. Summaries report how many items
are still pending and compute rates only from items the student judged.

    python scripts/review.py build-sheets           # eval/review/stage0{8,9}*.json, stage10*.json
    python scripts/review.py summarize-stage08      # groundedness
    python scripts/review.py summarize-stage09      # plan completion (student)
    python scripts/review.py summarize-stage10      # task success (student)
    python scripts/review.py agreement-stage13      # LLM judge vs the student's hand grades
    python scripts/review.py agreement-stage13-ai   # LLM judge vs the AI-assisted grades (not a human check)
"""
import argparse
import json
import sys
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
            for field in (*value_fields, "note", "reviewed_utc", "student_saw_ai_suggestion"):
                if old.get(field) not in (None, ""):
                    item[field] = old[field]
    path.write_text(json.dumps({**header, "items": items}, indent=2) + "\n", encoding="utf-8")
    return path


AI_FILES = {8: ("stage08_groundedness_ai.json", "groundedness_ai"), 9: ("stage09_plan_completion_ai.json", "plan_complete_ai"),
            10: ("stage10_task_success_ai.json", "task_success_ai")}
AI_LABEL = "Claude Code (AI-assisted suggestion, not a human judgement)"


def ai_suggestions(stage: int) -> dict:
    """(version, id) -> the AI-assisted verdict for a review sheet item, from eval/review/ai_assessment/."""
    name, field = AI_FILES[stage]
    path = REVIEW_DIR / "ai_assessment" / name
    if not path.is_file():
        return {}
    return {(item["version"], item["id"]): {"verdict": item[field], "uncertain": bool(item.get("uncertain")),
                                            "reason": item.get("reason", ""), "by": AI_LABEL}
            for item in json.loads(path.read_text(encoding="utf-8"))["items"]}


def _attach(stage: int, items: list[dict]) -> list[dict]:
    suggestions = ai_suggestions(stage)
    for item in items:
        if (item["version"], item["id"]) in suggestions:
            item["ai_suggestion"] = suggestions[(item["version"], item["id"])]
    return items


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
    return _merge(REVIEW_DIR / "stage08_groundedness.json", _attach(8, items), ("version", "id"), ("groundedness",), {
        "instructions": "Set groundedness to true or false for each item (open data/policies/<file> to check), or run "
                        "python scripts/student_review.py stage08. Each item carries an ai_suggestion (AI-assisted, not a "
                        "human judgement). Then run: python scripts/review.py summarize-stage08",
        "results_file": f"eval/results/{name}"})


def build_stage09_sheet() -> Path:
    name, raw = latest_raw(9)
    items = [{"version": row["version"], "id": row["id"], "request": row["input"], "answer": row["answer"],
              "auto_parts": row["parts"], "auto_plan_complete": row["plan_complete"],
              "unchecked_parts": row["unchecked_parts"], "plan_complete_student": None, "note": ""} for row in raw["rows"]]
    return _merge(REVIEW_DIR / "stage09_plan_completion.json", _attach(9, items), ("version", "id"), ("plan_complete_student",), {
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
    return _merge(REVIEW_DIR / "stage10_task_success.json", _attach(10, items), ("version", "id"), ("task_success_student",), {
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
    ai = defaultdict(lambda: {"true": 0, "false": 0, "uncertain": 0})
    for item in sheet["items"]:
        suggestion = item.get("ai_suggestion")
        if suggestion:
            ai[item[group]]["true" if suggestion["verdict"] else "false"] += 1
            ai[item[group]]["uncertain"] += int(suggestion["uncertain"])
    output = {"sheet": f"eval/review/{sheet_name}", "field": field, "summary": summary,
              "ai_suggestions_not_human": dict(ai),
              "status": "COMPLETE" if pending == 0 else f"PENDING STUDENT REVIEW ({pending} items)"}
    (REVIEW_DIR / sheet_name.replace(".json", "_summary.json")).write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    return output


def _judge_row(version: str, run: int, case_id: str) -> dict:
    result = json.loads((RESULTS_DIR / "stage13" / f"{version}_run{run}.json").read_text(encoding="utf-8"))
    return next(row for row in result["rows"] if row["id"] == case_id)


def _agreement(pairs: list[tuple[bool, bool, str, str]], rater: str = "human") -> dict:
    """Raw agreement, Cohen's kappa and the 2x2 confusion table for (rater, judge, version, id) pairs."""
    n = len(pairs)
    if not n:
        return {"n": 0}
    agree = sum(h == j for h, j, _, _ in pairs)
    rater_yes, judge_yes = sum(h for h, _, _, _ in pairs) / n, sum(j for _, j, _, _ in pairs) / n
    expected = rater_yes * judge_yes + (1 - rater_yes) * (1 - judge_yes)
    return {
        "n": n,
        "agreement": round(agree / n, 3),
        "cohens_kappa": round((agree / n - expected) / (1 - expected), 3) if expected < 1 else None,
        "confusion": {f"{rater}_yes_judge_yes": sum(h and j for h, j, _, _ in pairs), f"{rater}_yes_judge_no": sum(h and not j for h, j, _, _ in pairs),
                      f"{rater}_no_judge_yes": sum((not h) and j for h, j, _, _ in pairs), f"{rater}_no_judge_no": sum((not h) and (not j) for h, j, _, _ in pairs)},
        "disagreements": [{"version": v, "id": i, rater: h, "judge": j} for h, j, v, i in pairs if h != j],
    }


def agreement_stage13() -> dict:
    """Judge vs human on the blind Stage 13 sheet: raw agreement and Cohen's kappa over graded items only."""
    sheet = json.loads((REVIEW_DIR / "stage13_hand_grading.json").read_text(encoding="utf-8"))
    pairs, pending = [], 0
    for item in sheet["items"]:
        if item.get("human_correct") is None:
            pending += 1
            continue
        judge = _judge_row(item["version"], item["run"], item["id"])["correct"]
        pairs.append((bool(item["human_correct"]), bool(judge), item["version"], item["id"]))
    output = {"sheet": "eval/review/stage13_hand_grading.json", "graded": len(pairs), "pending": pending}
    if pairs:
        result = _agreement(pairs)
        result.pop("n")
        output.update(result)
    output["method"] = sheet.get("review_method", "student hand grading (blind)")
    output["independent_of_ai"] = not any(item.get("student_saw_ai_suggestion") for item in sheet["items"])
    output["status"] = "COMPLETE" if pending == 0 and pairs else f"PENDING STUDENT REVIEW ({pending} of {len(sheet['items'])} items ungraded)"
    (REVIEW_DIR / "stage13_judge_agreement.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    return output


def agreement_stage13_ai() -> dict:
    """Judge vs the AI-assisted grades in eval/review/ai_assessment/ (NOT a human validation of the judge).

    Reports all 20 items, the blind subset only, and a strict-rubric sensitivity check in which
    answers that omit an un-asked reference fact count as wrong."""
    ai_dir = REVIEW_DIR / "ai_assessment"
    sheet = json.loads((ai_dir / "stage13_hand_grading_ai.json").read_text(encoding="utf-8"))
    rows = {(i["version"], i["id"]): _judge_row(i["version"], i["run"], i["id"]) for i in sheet["items"]}
    def pairs(items, strict=False):
        return [((i["ai_correct"] and not (strict and (i.get("rubric_note") or "").startswith("omission"))),
                 bool(rows[(i["version"], i["id"])]["correct"]), i["version"], i["id"]) for i in items]
    items = sheet["items"]
    output = {
        "label": "AI-ASSISTED agreement check: Claude Code grades vs the gpt-4.1-mini judge. Two algorithms agreeing is not a human validation of the judge.",
        "grades": "eval/review/ai_assessment/stage13_hand_grading_ai.json",
        "all_items": _agreement(pairs(items), "ai"),
        "blind_items_only": _agreement(pairs([i for i in items if i["blind_to_judge"]]), "ai"),
        "not_blind_items": _agreement(pairs([i for i in items if not i["blind_to_judge"]]), "ai"),
        "strict_omission_reading": _agreement(pairs(items, strict=True), "ai"),
        "disagreement_details": [
            {"position": i["position"], "version": i["version"], "id": i["id"], "ai_correct": i["ai_correct"], "uncertain": i["uncertain"],
             "blind": i["blind_to_judge"], "ai_reason": i["reason"], "judge_correct": rows[(i["version"], i["id"])]["correct"],
             "judge_reason": rows[(i["version"], i["id"])].get("judge_reason")}
            for i in items if i["ai_correct"] != bool(rows[(i["version"], i["id"])]["correct"])],
    }
    (ai_dir / "stage13_judge_agreement_ai.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    return output


def finish() -> dict:
    """After the student's review: summaries, judge agreement, and the report/progress-note PDFs rebuilt."""
    import subprocess

    out = {"stage08": _summarise("stage08_groundedness.json", "groundedness")["status"],
           "stage09": _summarise("stage09_plan_completion.json", "plan_complete_student")["status"],
           "stage10": _summarise("stage10_task_success.json", "task_success_student")["status"],
           "stage13": agreement_stage13()["status"]}
    agreement_stage13_ai()
    build = subprocess.run([sys.executable, "scripts/build_final_report.py"], cwd=ROOT, capture_output=True, text=True)
    pdf = subprocess.run([sys.executable, "scripts/build_pdf.py", "notes/MAI580_Final_Project_Report.md", "notes/MAI580_Final_Progress_Note.md"],
                         cwd=ROOT, capture_output=True, text=True)
    out["report"] = "rebuilt" if build.returncode == 0 else build.stderr[-300:]
    out["pdf"] = pdf.stdout.strip() if pdf.returncode == 0 else "PDF build failed: " + pdf.stderr[-300:]
    return out


def confirm_ai() -> dict:
    """Record the student's stated confirmation of every pending AI-assisted suggestion as their judgement.

    Used when the student has reviewed the suggestions outside the item-by-item tool and states that they agree
    with all of them. Each item records the method, so the record never looks like an independent grading.
    """
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    note = " [student confirmed the AI-assisted suggestion; bulk confirmation recorded on the student's statement]"
    out = {}
    for stage, (name, field) in {8: ("stage08_groundedness.json", "groundedness"), 9: ("stage09_plan_completion.json", "plan_complete_student"),
                                 10: ("stage10_task_success.json", "task_success_student")}.items():
        path = REVIEW_DIR / name
        sheet = json.loads(path.read_text(encoding="utf-8"))
        count = 0
        for item in sheet["items"]:
            if item.get(field) is None and item.get("ai_suggestion"):
                item[field] = item["ai_suggestion"]["verdict"]
                item.update(reviewed_utc=now, student_saw_ai_suggestion=True, review_method="confirmed AI suggestion")
                item["note"] = (item.get("note") or "") + note
                count += 1
        sheet["review_method"] = f"student confirmation of the AI-assisted suggestions ({now[:10]})"
        path.write_text(json.dumps(sheet, indent=2) + "\n", encoding="utf-8")
        out[name] = count
    path = REVIEW_DIR / "stage13_hand_grading.json"
    sheet = json.loads(path.read_text(encoding="utf-8"))
    ai = {(i["version"], i["id"]): i for i in json.loads((REVIEW_DIR / "ai_assessment" / "stage13_hand_grading_ai.json").read_text())["items"]}
    count = 0
    for item in sheet["items"]:
        if item.get("human_correct") is None:
            item["human_correct"] = ai[(item["version"], item["id"])]["ai_correct"]
            item.update(reviewed_utc=now, student_saw_ai_suggestion=True, review_method="confirmed AI-assisted grade (not blind)")
            item["note"] = (item.get("note") or "") + note
            count += 1
    sheet["review_method"] = f"student confirmation of the AI-assisted grades, not a blind independent grading ({now[:10]})"
    path.write_text(json.dumps(sheet, indent=2) + "\n", encoding="utf-8")
    out["stage13_hand_grading.json"] = count
    return out


COMMANDS = {
    "build-sheets": lambda: {"written": [str(p.relative_to(ROOT)) for p in (build_stage08_sheet(), build_stage09_sheet(), build_stage10_sheet())]},
    "summarize-stage08": lambda: _summarise("stage08_groundedness.json", "groundedness"),
    "summarize-stage09": lambda: _summarise("stage09_plan_completion.json", "plan_complete_student"),
    "summarize-stage10": lambda: _summarise("stage10_task_success.json", "task_success_student"),
    "agreement-stage13": agreement_stage13,
    "finish": lambda: finish(),
    "confirm-ai": confirm_ai,
    "agreement-stage13-ai": agreement_stage13_ai,
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=sorted(COMMANDS))
    print(json.dumps(COMMANDS[parser.parse_args().command](), indent=2))


if __name__ == "__main__":
    main()
