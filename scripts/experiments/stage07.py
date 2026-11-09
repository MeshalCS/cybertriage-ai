"""Stage 7 experiment: per-analyst long-term memory, isolation between analysts, corrections."""
from pathlib import Path

from app.graph import build_stage07_graph
from app.nodes import PROFILE_KEY, profile_namespace
from app.state import Context
from scripts.experiments.common import (
    fact_checks,
    measured_invoke,
    persist_live,
    read_json,
    strip_private,
    sum_usage,
    table,
    utc_stamp,
)

INPUTS = "eval/stage07_memory_scenarios.json"


def stored_profiles(graph, users) -> dict:
    profiles = {}
    for user in users:
        item = graph.store.get(profile_namespace(user), PROFILE_KEY)
        profiles[user] = item.value if item else None
    return profiles


def leaked_facts(text: str | None, other_user_facts: list[str]) -> list[str]:
    lowered = (text or "").lower()
    return [fact for fact in other_user_facts if fact.lower() in lowered]


def run() -> Path:
    data = read_json(INPUTS)
    run_id = utc_stamp()
    users = list(data["user_facts"])
    graph = build_stage07_graph()
    rows = []
    for step in data["steps"]:
        config = {"configurable": {"thread_id": f"s7-{run_id}-{step['thread']}"}}
        row = measured_invoke(graph, step["text"], config, context=Context(user_id=step["user"]))
        others = [fact for user, facts in data["user_facts"].items() if user != step["user"] for fact in facts]
        own = [fact for fact in data["user_facts"][step["user"]]]
        leaks = [fact for fact in leaked_facts(row["answer"], others) if fact not in own]
        rows.append({
            "id": step["id"],
            "user": step["user"],
            "thread_id": config["configurable"]["thread_id"],
            **strip_private(row),
            "must_include": fact_checks(row["answer"], step.get("must_include", {})),
            "must_not_include_hits": leaked_facts(row["answer"], step.get("must_not_include", [])),
            "other_analyst_facts_in_answer": leaks,
            "profiles_after_step": stored_profiles(graph, users),
            "profile_used_in_prompt": row["_result"].get("profile"),
        })
    final_profiles = stored_profiles(graph, users)
    profile_checks = {}
    for user, expected in data["expected_final_profiles"].items():
        stored = (final_profiles.get(user) or {}).get("reviewed_alerts", [])
        profile_checks[user] = {
            "expected_reviewed_present": all(alert in stored for alert in expected["reviewed_alerts"]),
            "absent_ids_absent": all(alert not in stored for alert in expected.get("absent", [])),
            "stored_reviewed_alerts": stored,
        }
    isolation = {
        user: {
            "other_analyst_facts_in_stored_profile": leaked_facts(
                str(final_profiles.get(user)),
                [fact for other, facts in data["user_facts"].items() if other != user for fact in facts],
            ),
            "other_analyst_facts_in_answers": sorted({fact for row in rows if row["user"] == user for fact in row["other_analyst_facts_in_answer"]}),
        }
        for user in users
    }
    forget = data["forget_test"]
    graph.store.delete(profile_namespace(forget["user"]), PROFILE_KEY)
    forget_row = measured_invoke(
        graph, forget["text"], {"configurable": {"thread_id": f"s7-{run_id}-{forget['thread']}"}}, context=Context(user_id=forget["user"])
    )
    forget_result = {
        **strip_private(forget_row),
        "profile_after_forget_and_turn": stored_profiles(graph, [forget["user"]])[forget["user"]],
        "must_not_include_hits": leaked_facts(forget_row["answer"], forget["must_not_include"]),
    }
    usage = sum_usage(rows + [forget_row])
    remember_calls = sum(1 for row in rows + [forget_row] for call in row["llm_calls"] if call["node"] == "remember")
    summary = {
        "steps": len(rows),
        "must_include_all_passed": {row["id"]: all(row["must_include"].values()) for row in rows if row["must_include"]},
        "must_not_include_hits": {row["id"]: row["must_not_include_hits"] for row in rows if row["must_not_include_hits"]},
        "final_profile_checks": profile_checks,
        "isolation": isolation,
        "forget_test_hits": forget_result["must_not_include_hits"],
        "remember_calls": remember_calls,
    }
    lines = ["# Stage 7 — Long-Term Memory Experiment", ""]
    lines.append(table(
        ["Step", "Analyst", "Thread", "Automatic checks", "Other analyst's facts in answer", "Stored reviewed_alerts (this analyst)", "Input tokens"],
        [[row["id"], row["user"], row["thread_id"].rsplit("-", 1)[-1],
          ", ".join(f"{k}={'yes' if v else 'no'}" for k, v in row["must_include"].items()) or "—",
          ", ".join(row["other_analyst_facts_in_answer"]) or "none",
          (row["profiles_after_step"].get(row["user"]) or {}).get("reviewed_alerts"),
          row["usage"]["input_tokens"]] for row in rows],
    ))
    lines += ["", "## Final stored profiles", ""]
    for user, profile in final_profiles.items():
        lines.append(f"- `{user}`: {profile}")
    lines += ["", f"Final profile checks: {profile_checks}", f"Isolation: {isolation}", "",
              f"After `/forget` for {forget['user']}: answer = {str(forget_result['answer'])[:200]!r}; "
              f"profile re-created by remember = {forget_result['profile_after_forget_and_turn']}", "",
              f"Remember (extractor) calls: {remember_calls}. Measured usage: {usage}", ""]
    for row in rows:
        lines.append(f"- {row['id']} answer: {str(row['answer'])[:220]!r}")
    payload = {"summary": summary, "rows": rows, "final_profiles": final_profiles, "forget_test": forget_result,
               "usage_total": usage, "errors": [row["error"] for row in rows + [forget_row] if row.get("error")]}
    return persist_live(7, data["experiment"], payload, "\n".join(lines) + "\n", INPUTS)
