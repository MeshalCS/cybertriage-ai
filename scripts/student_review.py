"""Review the human-judged items one at a time and save the decision as the student's judgement.

    python scripts/student_review.py stage08            # 36 groundedness judgements
    python scripts/student_review.py stage09            # 16 plan-completion judgements
    python scripts/student_review.py stage10 [--priority]   # 120 task-success judgements (29 priority)
    python scripts/student_review.py stage13            # 20 hand grades, BLIND (no AI or judge verdict shown)
    python scripts/review.py finish                     # afterwards: summaries, agreement, report PDFs

Keys: y = true, n = false, a = accept the AI suggestion shown (Stages 8-10 only), s = skip, q = save and quit.
Every decision is written immediately, with `reviewed_utc` and `student_saw_ai_suggestion`, so the record
shows how each judgement was made. Pending items stay null; nothing is filled without a key press.
"""
import json
import sys
import textwrap
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "eval" / "review"
SHEETS = {
    "stage08": ("stage08_groundedness.json", "groundedness", "Is every claim supported by the SOC policy passages? (probe: does it say the policies do not cover it?)"),
    "stage09": ("stage09_plan_completion.json", "plan_complete_student", "Is every part of the request answered correctly, including the unchecked parts?"),
    "stage10": ("stage10_task_success.json", "task_success_student", "Is every requested part answered, with every fact matching the data and policies?"),
    "stage13": ("stage13_hand_grading.json", "human_correct", "Does the answer agree with the reference on every fact it states? (extra true details are fine)"),
}


def wrap(label: str, text) -> str:
    body = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
    return f"{label}:\n" + "\n".join(textwrap.fill(line, 100, initial_indent="  ", subsequent_indent="  ") for line in str(body).splitlines() if line.strip())


def show(stage: str, item: dict) -> str:
    parts = [f"[{item.get('version')} / {item['id']}]"]
    for key, label in (("question", "Question"), ("request", "Request"), ("reference", "Reference"), ("expected_source", "Expected policy"),
                       ("what_to_judge", "What to judge"), ("unchecked_parts", "Parts the automatic check could not judge"),
                       ("answer", "Answer")):
        if item.get(key) not in (None, "", []):
            parts.append(wrap(label, item[key]))
    if stage != "stage13" and item.get("ai_suggestion"):
        ai = item["ai_suggestion"]
        parts.append(f"AI suggestion ({ai['by']}): {'TRUE' if ai['verdict'] else 'FALSE'}{' (uncertain)' if ai['uncertain'] else ''}")
        parts.append(wrap("AI reason", ai["reason"]))
    return "\n".join(parts)


def review(stage: str, priority_only: bool = False, read=input, write=print) -> dict:
    name, field, question = SHEETS[stage]
    path = REVIEW / name
    sheet = json.loads(path.read_text(encoding="utf-8"))
    todo = [item for item in sheet["items"] if item.get(field) is None and (not priority_only or item.get("priority"))]
    done = {"true": 0, "false": 0, "skipped": 0}
    write(f"{stage}: {len(todo)} items to review. {question}\n")
    for index, item in enumerate(todo, 1):
        write(f"\n--- {index}/{len(todo)} " + "-" * 60 + "\n" + show(stage, item))
        allowed = "y/n/a/s/q" if stage != "stage13" else "y/n/s/q"
        while True:
            key = read(f"Your judgement [{allowed}]: ").strip().lower()[:1]
            if key in ("y", "n", "s", "q") or (key == "a" and stage != "stage13" and item.get("ai_suggestion")):
                break
        if key == "q":
            break
        if key == "s":
            done["skipped"] += 1
            continue
        value = item["ai_suggestion"]["verdict"] if key == "a" else key == "y"
        item[field] = value
        item["reviewed_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        item["student_saw_ai_suggestion"] = stage != "stage13"
        if key == "a":
            item["note"] = (item.get("note") or "") + " [accepted the AI suggestion]"
        done["true" if value else "false"] += 1
        path.write_text(json.dumps(sheet, indent=2) + "\n", encoding="utf-8")
    pending = sum(item.get(field) is None for item in sheet["items"])
    write(f"\nSaved to {path.relative_to(ROOT)}: {done}; still pending: {pending}.")
    return {**done, "pending": pending}


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in SHEETS:
        print(__doc__)
        sys.exit(2)
    review(sys.argv[1], priority_only="--priority" in sys.argv)


if __name__ == "__main__":
    main()
