"""Student review helpers: summarise human judgements once they are filled in.

The AI never fills these fields. Each command only reads what the student entered and
reports how many items are still pending.

    python scripts/review.py summarize-stage08
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW_DIR = ROOT / "eval" / "review"


def summarize_stage08() -> dict:
    sheet = json.loads((REVIEW_DIR / "stage08_groundedness.json").read_text(encoding="utf-8"))
    by_version = defaultdict(lambda: {"grounded": 0, "not_grounded": 0, "pending": 0})
    for item in sheet["items"]:
        value = item.get("groundedness")
        key = "pending" if value is None else ("grounded" if value is True else "not_grounded")
        by_version[item["version"]][key] += 1
    summary = {}
    for version, counts in by_version.items():
        judged = counts["grounded"] + counts["not_grounded"]
        summary[version] = {**counts, "groundedness_rate": round(counts["grounded"] / judged, 3) if judged and not counts["pending"] else None}
    output = {"source_sheet": "eval/review/stage08_groundedness.json", "results_file": sheet.get("results_file"), "summary": summary,
              "status": "COMPLETE" if all(v["pending"] == 0 for v in by_version.values()) else "PENDING STUDENT REVIEW"}
    (REVIEW_DIR / "stage08_groundedness_summary.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    return output


COMMANDS = {"summarize-stage08": summarize_stage08}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=sorted(COMMANDS))
    result = COMMANDS[parser.parse_args().command]()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
