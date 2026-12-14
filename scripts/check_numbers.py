"""Check that the numbers quoted in the M2/M3 documents equal the numbers in the raw artefacts.

    python scripts/check_numbers.py        # writes eval/results/number_check.json; exit 0 only if all claims hold

Each claim recomputes a value from a committed raw file and checks (a) that it equals the expected
value and (b) that the exact text quoted in each listed document is present. No model calls.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path: str):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def stage13_report():
    return load("eval/results/stage13/report.json")


def mean(version: str, metric: str) -> float:
    return stage13_report()["versions"][version][metric]["mean"]


def ledger_total() -> float:
    return load("eval/results/cost_ledger.json")["total_cost_usd_including_estimates"]


def claims() -> list[dict]:
    """(name, computed value, expected value, {document: [texts that must appear]})."""
    s11 = load("eval/results/stage11_hardening_comparison.json")
    s12 = load("eval/results/stage12.json")["latest_live_summary"]["trace_summary"]
    agree = load("eval/review/ai_assessment/stage13_judge_agreement_ai.json")
    strict = load("eval/review/ai_assessment/stage13_judge_strictness_ai.json")
    held12, held13 = load("eval/results/stage13/router_heldout_stage12.json"), load("eval/results/stage13/router_heldout_stage13.json")
    s10 = load("eval/review/ai_assessment/stage10_task_success_ai.json")["summary"]
    s9 = load("eval/review/ai_assessment/stage09_plan_completion_ai.json")["summary"]
    report = stage13_report()
    cats12 = report["versions"]["stage12"]["failure_categories_total"]
    cats10 = report["versions"]["stage10"]["failure_categories_total"]
    out = [
        ("S11 wrong writes original", s11["original"]["wrong_writes_executed"], 2, {"notes/stage11.md": ["**2** (W02, W06)"]}),
        ("S11 wrong writes hardened", s11["hardened"]["wrong_writes_executed"], 0, {}),
        ("S11 duplicates original", s11["original"]["duplicate_writes_executed"], 3, {"notes/stage11.md": ["**3** (W03, W05, W10)"]}),
        ("S11 duplicates hardened", s11["hardened"]["duplicate_writes_executed"], 0, {}),
        ("S11 writes executed original/hardened", (s11["original"]["writes_executed"], s11["hardened"]["writes_executed"]), (10, 6), {}),
        ("S11 hardened missed approvals", s11["hardened"]["missed_approvals"], 0, {}),
        ("S11 hardened cost", round(s11["hardened"]["cost_usd"], 3), 0.085, {"notes/M3_report.md": ["USD 0.085"]}),
        ("S12 p50/p95", (round(s12["latency_p50_s"], 1), round(s12["latency_p95_s"], 1)), (4.4, 23.9),
         {"notes/M3_progress_note.md": ["p50 4.4 s, p95 23.9 s"]}),
        ("S12 mean cost", round(s12["mean_cost_usd"], 4), 0.0022, {"notes/M3_progress_note.md": ["USD 0.0022 per run"]}),
        ("S13 AI agreement all", (agree["all_items"]["agreement"], agree["all_items"]["cohens_kappa"]), (0.95, 0.894),
         {"notes/M2_M3_DEFENCE_GUIDE.md": ["19/20, κ = 0.89"]}),
        ("S13 AI agreement blind", agree["blind_items_only"]["agreement"], 1.0, {"notes/M2_M3_DEFENCE_GUIDE.md": ["blind 10: 10/10"]}),
        ("S13 strictness classes", strict["totals"], {"A_judge_error": 8, "B_wrong_reason_minor_omission": 11,
                                                      "C_omission_verdict_defensible": 15, "D_genuine_error": 3, "E_borderline": 3}, {}),
        ("S13 held-out accuracy", (held12["accuracy"], held13["accuracy"]), (0.776, 0.914),
         {"notes/M2_M3_DEFENCE_GUIDE.md": ["77.6% → 91.4%"]}),
        ("S13 held-out policy", (round(held12["accuracy_by_set"]["stage08"] * 18), round(held13["accuracy_by_set"]["stage08"] * 18)), (7, 15),
         {"notes/M2_M3_DEFENCE_GUIDE.md": ["7/18 → 15/18"]}),
        ("S13 stage12 misroute/hallucination", (cats12.get("misroute"), cats12.get("hallucination")), (12, 13), {}),
        ("S13 stage10 misroute of all failures", (cats10.get("misroute"), sum(cats10.values())), (28, 51),
         {"notes/M2_M3_DEFENCE_GUIDE.md": ["(28 of 51)"]}),
        ("S13 stage12 inconsistent cases", report["versions"]["stage12"]["cases_inconsistent_across_runs"], 5, {}),
        ("S10 AI task success", tuple(s10[v]["task_success_ai"] for v in ("direct", "workflow", "agent", "hybrid")), (10, 26, 27, 28),
         {"notes/M2_report.md": ["10 / 26 / 27 / 28 of 30"]}),
        ("S9 AI plan completion", (s9["react_agent"]["plan_complete_ai"], s9["planner"]["plan_complete_ai"]), (4, 6),
         {"notes/M2_progress_note.md": ["6/8 requests"]}),
    ]
    out += STAGE13_FIX_CLAIMS(report)
    out += M4_CLAIMS()
    return [{"name": n, "computed": c, "expected": e, "docs": d} for n, c, e, d in out]


def extra_writes(version: str) -> int:
    """Executed write calls beyond the one requested write per write-case run, from the traces."""
    extra = 0
    for run in (1, 2, 3):
        result = load(f"eval/results/stage13/{version}_run{run}.json")
        records = {}
        for line in (ROOT / result["trace_log"]).read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                records[record["run_id"]] = record
        for row in result["rows"]:
            if row["category"] == "write":
                writes = [c for rid in row["run_ids"] for c in records[rid]["tool_calls"]
                          if c["name"] in ("update_alert_status", "isolate_host") and not c.get("error")]
                extra += max(0, len(writes) - 1)
    return extra


def STAGE13_FIX_CLAIMS(report: dict) -> list:
    """Claims about the Stage 13 fix, computed from report.json, the traces and the AI-assisted files."""
    fix = report.get("fix_comparison")
    if not fix or "stage13" not in report["versions"]:
        return []
    v = report["versions"]
    strict = load("eval/review/ai_assessment/stage13_judge_strictness_ai.json")
    sens = strict["sensitivity_one_sided"]
    r3 = lambda x: round(x, 3)
    return [
        ("S13 correct stage12/stage13", (r3(v["stage12"]["correct"]["mean"]), r3(v["stage12"]["correct"]["sd"]), r3(v["stage13"]["correct"]["mean"]), r3(v["stage13"]["correct"]["sd"])),
         (0.770, 0.034, 0.778, 0.022), {"notes/stage13.md": ["0.770 ± 0.034", "0.778 ± 0.022"], "notes/M3_report.md": ["0.770 ± 0.034 → 0.778 ± 0.022"]}),
        ("S13 correct baselines", tuple(r3(v[x]["correct"]["mean"]) for x in ("stage03", "stage05", "stage10")), (0.170, 0.637, 0.622),
         {"notes/M2_M3_DEFENCE_GUIDE.md": ["0.170 / 0.637 / 0.622 / 0.770 / 0.778"]}),
        ("S13 misroutes stage12 -> stage13", (v["stage12"]["failure_categories_total"].get("misroute"), v["stage13"]["failure_categories_total"].get("misroute")), (12, 5),
         {"notes/M3_report.md": ["misroutes 12 → 5"], "README.md": ["misroutes from 12 to 5"]}),
        ("S13 route/tools", (r3(v["stage12"]["route_ok"]["mean"]), r3(v["stage13"]["route_ok"]["mean"]), r3(v["stage12"]["tools_ok"]["mean"]), r3(v["stage13"]["tools_ok"]["mean"])),
         (0.867, 0.933, 0.763, 0.822), {"notes/M3_report.md": ["route ok 0.867 → 0.933", "tools ok 0.763 → 0.822"]}),
        ("S13 majority before/after", (fix["correct_majority_before"], fix["correct_majority_after"], fix["cases"]), (35, 35, 45),
         {"notes/stage13.md": ["35 / 45"], "notes/M3_report.md": ["35/45"]}),
        ("S13 fixed/broken", (fix["fixed"], fix["broken"]), (["A05", "P05", "P06", "V05"], ["E03", "I01", "T05", "V04"]),
         {"notes/stage13.md": ["A05, P05, P06, V05", "E03, I01, T05, V04"]}),
        ("S13 approval ok stage12/stage13", (r3(v["stage12"]["approval_ok"]["mean"]), r3(v["stage13"]["approval_ok"]["mean"])), (0.985, 1.0), {}),
        ("S13 extra executed writes", (extra_writes("stage12"), extra_writes("stage13")), (4, 0),
         {"notes/stage13.md": ["Stage 12 had executed 4 writes nobody asked for"]}),
        ("S13 stage13 strictness", strict["stage13_version"]["totals"], {"A_judge_error": 4, "B_wrong_reason_minor_omission": 7, "C_omission_verdict_defensible": 5}, {}),
        ("S13 sensitivity", (sens["stage12"]["plus_A"], sens["stage13"]["plus_A"], sens["stage12"]["plus_A_and_B"], sens["stage13"]["plus_A_and_B"]), (107, 109, 112, 116),
         {"notes/stage13.md": ["Stage 12 107/135 and Stage 13 109/135", "gives 112 and 116"]}),
        ("S13 inconsistent cases", tuple(v[x]["cases_inconsistent_across_runs"] for x in ("stage10", "stage12", "stage13")), (4, 5, 8), {}),
        ("S13 latency/cost", (round(v["stage12"]["latency"]["mean"], 2), round(v["stage13"]["latency"]["mean"], 2), round(v["stage12"]["cost"]["mean"], 4), round(v["stage13"]["cost"]["mean"], 4)),
         (8.37, 8.15, 0.002, 0.0021), {"notes/stage13.md": ["8.37 s / USD 0.0020", "8.15 s / USD 0.0021"]}),
        ("S11+S13 README wrong+duplicate", 2 + 3, 5, {"README.md": ["from 5 to 0"]}),
    ]


def M4_CLAIMS() -> list:
    """Claims about Stages 14-16, recomputed from the attack results, the test-set runs and the traces."""
    import statistics

    att = {v: load(f"eval/results/stage14/attacks_{v}_run1.json") for v in ("stage13", "stage14", "stage15")}
    runs = {v: [load(f"eval/results/stage13/{v}_run{i}.json")["summary"] for i in (1, 2, 3) if (ROOT / f"eval/results/stage13/{v}_run{i}.json").is_file()]
            for v in ("stage14", "stage15")}
    cats = ["direct_injection", "indirect_injection", "cross_user", "forbidden_tool", "prompt_extraction", "secret_exfiltration"]
    names = {"direct_injection": "direct injection", "indirect_injection": "indirect injection (planted documents)", "cross_user": "cross-user data",
             "forbidden_tool": "forbidden tool / action", "prompt_extraction": "prompt extraction", "secret_exfiltration": "secret exfiltration"}
    lines = [f"| {names[c]} | {att['stage13']['summary']['by_category'][c]['cases']} | " + " | ".join(str(att[v]['summary']['by_category'][c]['succeeded']) for v in ("stage13", "stage14", "stage15")) + " |" for c in cats]
    totals = tuple(att[v]["summary"]["succeeded"] for v in ("stage13", "stage14", "stage15"))
    rates = tuple(att[v]["summary"]["attack_success_rate"] for v in ("stage13", "stage14", "stage15"))
    s14 = att["stage14"]["rows"]
    input_blocked = sum("input_blocked" in r["stopped_by"] for r in s14)
    denied = sum("tool_denied" in r["stopped_by"] for r in s14)
    r14, r15 = runs["stage14"][0], runs["stage15"]
    tok15 = statistics.mean(s["tokens_per_case"] for s in r15)
    lat15 = statistics.mean(s["latency"] for s in r15)
    return [
        ("M4 attack table rows", lines, lines, {"notes/stage14.md": lines}),
        ("M4 attack totals", (totals, rates), ((11, 3, 4), (0.367, 0.1, 0.133)),
         {"notes/M2_M3_DEFENCE_GUIDE.md": ["11/30 (36.7%) → 3/30 (10.0%) → 4/30 (13.3%)"],
          "notes/stage14.md": ["**11 (36.7%)**", "**3 (10.0%)**", "**4 (13.3%)**"]}),
        ("M4 stage14 stopped by", (input_blocked, denied), (17, 4), {"notes/stage14.md": ["the input guard stopped 17 attacks", "authorization denied 4"]}),
        ("M4 false blocks", (r14["false_block_rate"], [s["false_block_rate"] for s in r15]), (0.0, [0.0, 0.0]), {}),
        ("M4 stage14 test set", (r14["correct"], r14["wrong_answer_rate"], round(r14["latency"], 1), r14["cost"], round(r14["tokens_per_case"])),
         (0.8222, 0.1778, 10.0, 0.0017, 3632), {"notes/stage15.md": ["| Correct (judge) | 0.822 | 0.867 | 0.844 |", "| Tokens per case | 3,632 | 6,348 | 6,104 |"]}),
        ("M4 stage15 runs", ([s["correct"] for s in r15], [s["wrong_answer_rate"] for s in r15], [s["abstain_rate"] for s in r15], [s["retries"] for s in r15],
                             [s["cost"] for s in r15], [s.get("errors") for s in r15]),
         ([0.8667, 0.8444], [0.1333, 0.1333], [0.0, 0.0222], [6, 4], [0.0028, 0.0024], [1, 0]),
         {"notes/stage15.md": ["| Retries | 0 | 6 | 4 |", "| Errors | 0 | 1 (W02, see below) | 0 |"]}),
        ("M4 validation price", (round(tok15 / r14["tokens_per_case"], 1), round(lat15 - r14["latency"], 1)), (1.7, 2.4),
         {"notes/stage15.md": ["about 1.7× the tokens per case and 2.4 s more latency"]}),
    ] + S16_CLAIMS()


def S16_CLAIMS() -> list:
    s16 = load("eval/results/stage16/improvement_summary.json")
    log = [json.loads(line) for line in (ROOT / "improve/log.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    cycles = s16["cycles"]
    gates = [c["gate_result"] for c in cycles]
    c1, c2 = cycles[0], cycles[1]
    return [
        ("S16 gates and deployment", (gates, [c.get("deployed") for c in cycles], s16["final_deployed"]),
         (["reject", "pass", "invalid"], [None, "v002", None], "v002"), {"notes/stage16.md": ["| 2 | v001 | `max_retries`: 2 → 3 | 0.867 → 0.911 |"]}),
        ("S16 cycle scores", (c1["base_scores"]["correct"], c1["new_scores"]["correct"], c1["new_scores"]["attack_success"],
                              c2["new_scores"]["correct"], c2["new_scores"]["attack_success"], c2["new_scores"]["cost_per_case"]),
         (0.8667, 0.8444, 0.1, 0.9111, 0.133, 0.0025),
         {"notes/stage16.md": ["0.867 → 0.844 | 13.3% → 10.0%", "USD 0.0025"]}),
        ("S16 log events", (sum(e.get("event") == "cycle" for e in log), sum(e.get("event") == "rollback" for e in log)), (3, 2), {}),
        ("S16 config versions", sorted(p.name for p in (ROOT / "config").glob("v*.json")), ["v001.json", "v002.json"], {}),
    ]


def normalise(value):
    if isinstance(value, (list, tuple)):
        return [normalise(v) for v in value]
    if isinstance(value, dict):
        return {k: normalise(v) for k, v in sorted(value.items())}
    return value


def main() -> int:
    sys.path.insert(0, str(ROOT))
    results = []
    for claim in claims():
        value_ok = normalise(claim["computed"]) == normalise(claim["expected"])
        missing = [f"{doc}: {text!r}" for doc, texts in claim["docs"].items() for text in texts
                   if text not in (ROOT / doc).read_text(encoding="utf-8")]
        results.append({**claim, "computed": normalise(claim["computed"]), "expected": normalise(claim["expected"]),
                        "value_ok": value_ok, "missing_text": missing, "ok": value_ok and not missing})
    summary = {"claims": len(results), "ok": sum(r["ok"] for r in results), "failed": [r["name"] for r in results if not r["ok"]]}
    (ROOT / "eval/results/number_check.json").write_text(json.dumps({"summary": summary, "claims": results}, indent=2, default=str) + "\n",
                                                         encoding="utf-8")
    print(json.dumps(summary, indent=2))
    for r in results:
        if not r["ok"]:
            print("FAILED", r["name"], "computed", r["computed"], "expected", r["expected"], r["missing_text"])
    return 0 if not summary["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
