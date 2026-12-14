"""The student review tool, the labelled AI suggestions in the sheets, and the LangSmith checker (no API calls)."""
import json

import pytest

import scripts.review as review
import scripts.student_review as student_review


@pytest.fixture
def sheets(tmp_path, monkeypatch):
    """Copies of the real sheets in a temporary review folder."""
    folder = tmp_path / "review"
    (folder / "ai_assessment").mkdir(parents=True)
    fields = {"stage08_groundedness.json": "groundedness", "stage10_task_success.json": "task_success_student",
              "stage13_hand_grading.json": "human_correct"}
    for name, field in fields.items():  # start from an unreviewed copy of each sheet
        sheet = json.load(open(f"eval/review/{name}"))
        for item in sheet["items"]:
            item[field] = None
            for key in ("reviewed_utc", "student_saw_ai_suggestion", "review_method"):
                item.pop(key, None)
            item["note"] = ""
        (folder / name).write_text(json.dumps(sheet))
    monkeypatch.setattr(student_review, "REVIEW", folder)
    monkeypatch.setattr(student_review, "ROOT", tmp_path)
    return folder


def test_every_sheet_item_carries_a_labelled_ai_suggestion_and_every_value_has_a_review_record():
    for name, field in (("stage08_groundedness.json", "groundedness"), ("stage09_plan_completion.json", "plan_complete_student"),
                        ("stage10_task_success.json", "task_success_student")):
        items = json.load(open(f"eval/review/{name}"))["items"]
        assert all(item["ai_suggestion"]["by"] == review.AI_LABEL for item in items)
        assert "not a human judgement" in review.AI_LABEL
        reviewed = [item for item in items if item[field] is not None]
        assert all(item.get("reviewed_utc") and "review_method" in item for item in reviewed)  # never filled silently


def test_keys_record_the_students_decision_and_how_it_was_made(sheets):
    keys = iter(["y", "n", "a", "s", "q"])
    result = student_review.review("stage08", read=lambda prompt: next(keys), write=lambda *a: None)
    items = json.loads((sheets / "stage08_groundedness.json").read_text())["items"]
    first, second, third = items[0], items[1], items[2]
    assert first["groundedness"] is True and second["groundedness"] is False
    assert third["groundedness"] == third["ai_suggestion"]["verdict"] and "accepted the AI suggestion" in third["note"]
    assert all(i["student_saw_ai_suggestion"] for i in (first, second, third))
    assert items[3]["groundedness"] is None and items[4]["groundedness"] is None  # skipped, then quit
    assert result == {"true": 1 + int(third["groundedness"]), "false": 1 + int(not third["groundedness"]), "skipped": 1,
                      "pending": len(items) - 3}


def test_stage13_grading_is_blind(sheets):
    shown = []
    keys = iter(["a", "y", "q"])  # "a" is not accepted for Stage 13; the tool asks again
    student_review.review("stage13", read=lambda prompt: next(keys), write=shown.append)
    text = "\n".join(map(str, shown))
    assert "AI suggestion" not in text and "judge" not in text.lower().replace("judgement", "")
    item = json.loads((sheets / "stage13_hand_grading.json").read_text())["items"][0]
    assert item["human_correct"] is True and item["student_saw_ai_suggestion"] is False


def test_priority_mode_only_shows_priority_items(sheets):
    keys = iter(["q"])
    shown = []
    student_review.review("stage10", priority_only=True, read=lambda prompt: next(keys), write=shown.append)
    assert shown[0].startswith("stage10: 29 items")


def test_langsmith_checker_reports_blocked_without_a_key(monkeypatch, capsys):
    import scripts.check_langsmith as check

    monkeypatch.setattr(check, "load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    assert check.main() == 2
    assert "BLOCKED" in capsys.readouterr().out


def test_confirm_ai_records_the_method_and_never_overwrites(tmp_path, monkeypatch):
    folder = tmp_path / "review"
    (folder / "ai_assessment").mkdir(parents=True)
    for name in ("stage08_groundedness.json", "stage09_plan_completion.json", "stage10_task_success.json", "stage13_hand_grading.json"):
        sheet = json.load(open(f"eval/review/{name}"))
        for item in sheet["items"]:
            for key in ("groundedness", "plan_complete_student", "task_success_student", "human_correct"):
                if key in item:
                    item[key] = None
            for key in ("reviewed_utc", "student_saw_ai_suggestion", "review_method"):
                item.pop(key, None)
        sheet["items"][0][next(k for k in ("groundedness", "plan_complete_student", "task_success_student", "human_correct") if k in sheet["items"][0])] = True
        (folder / name).write_text(json.dumps(sheet))
    (folder / "ai_assessment" / "stage13_hand_grading_ai.json").write_text(open("eval/review/ai_assessment/stage13_hand_grading_ai.json").read())
    monkeypatch.setattr(review, "REVIEW_DIR", folder)
    out = review.confirm_ai()
    assert out == {"stage08_groundedness.json": 35, "stage09_plan_completion.json": 15, "stage10_task_success.json": 119, "stage13_hand_grading.json": 19}
    s13 = json.loads((folder / "stage13_hand_grading.json").read_text())
    assert "not a blind" in s13["review_method"] and "reviewed_utc" not in s13["items"][0]  # the student's own value is kept
