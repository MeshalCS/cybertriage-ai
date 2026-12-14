"""Build the final report and the final progress note from the saved results (no model calls).

    python scripts/build_final_report.py        # writes notes/MAI580_Final_Project_Report.md and
                                                # notes/MAI580_Final_Progress_Note.md (+ figures)
    python scripts/build_pdf.py notes/MAI580_Final_Project_Report.md notes/MAI580_Final_Progress_Note.md

Every number in the tables is read from a committed artefact (eval/results/..., improve/log.jsonl,
eval/review/ai_assessment/...). The prose around the tables is in notes/report_src/*.md; the
placeholders {{NAME}} in it are filled here, so text and evidence cannot drift apart.
"""
import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "eval" / "results"
SRC = ROOT / "notes" / "report_src"
FIG = ROOT / "notes" / "figures"


def load(path: str | Path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def pct(x, digits=0):
    return "n/a" if x is None else f"{x * 100:.{digits}f}%"


def f3(x):
    return "n/a" if x is None else f"{x:.3f}"


def usd(x, digits=4):
    return "n/a" if x is None else f"USD {x:.{digits}f}"


def table(header: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


# ------------------------------------------------------------------ evidence
def stage13_report():
    return load("eval/results/stage13/report.json")["versions"]


def run_summaries(version: str) -> list[dict]:
    return [load(p.relative_to(ROOT))["summary"] for p in sorted((R / "stage13").glob(f"{version}_run*.json"))]


def mean_of(version: str, key: str):
    values = [s[key] for s in run_summaries(version) if s.get(key) is not None]
    return statistics.mean(values) if values else None


def attacks(version: str, base: Path = R / "stage14") -> dict | None:
    path = base / f"attacks_{version}_run1.json"
    return json.loads(path.read_text()) if path.is_file() else None


def ledger_total():
    return load("eval/results/cost_ledger.json")["total_cost_usd_including_estimates"]


def values() -> dict:
    v = {}
    m = {n: load(f"eval/results/stage{n:02d}.json")["latest_live_summary"] for n in range(1, 13)}
    s3 = m[3]
    v["S3_ORIG"], v["S3_REV"] = f3(s3["original"]["accuracy"]), f3(s3["revised"]["accuracy"])
    s5 = m[5]
    v["S5_LOOP_CALLS"], v["S5_ONE_CALLS"] = s5["stage-05"]["total_tool_calls"], s5["stage-04"]["total_tool_calls"]
    s8 = m[8]["versions"]
    v["S8_NORAG"] = pct(s8["no_rag"]["expected_source_cited_rate"])
    v["S8_WF"] = pct(s8["workflow_rag"]["expected_source_cited_rate"])
    v["S8_AG"] = pct(s8["agentic_rag"]["expected_source_cited_rate"])
    s10 = m[10]["versions"]
    v["S10_TABLE"] = table(["Architecture (Stage 10, 30 requests)", "Task success (auto)", "Tokens / request", "Latency", "USD / 1,000 requests"],
                           [[name, pct(s10[name]["task_success_rate"]), f"{s10[name]['mean_tokens']:,.0f}", f"{s10[name]['mean_latency_seconds']:.1f} s",
                             f"{s10[name]['cost_per_1000_requests_usd']:.2f}"] for name in ("direct", "workflow", "agent", "hybrid")])
    s12 = m[12]["trace_summary"]
    v["S12_P50"], v["S12_P95"], v["S12_COST"] = f"{s12['latency_p50_s']:.1f} s", f"{s12['latency_p95_s']:.1f} s", usd(s12["mean_cost_usd"])
    s11 = load("eval/results/stage11_hardening_comparison.json")
    v["S11_TABLE"] = table(["Stage 11 (10 write + 10 read requests)", "Original", "With write guard"], [
        ["Writes without approval", s11["original"]["missed_approvals"], s11["hardened"]["missed_approvals"]],
        ["False approval requests", len(s11["original"]["false_approval_requests"]), len(s11["hardened"]["false_approval_requests"])],
        ["Executed writes with wrong action or target", s11["original"]["wrong_writes_executed"], s11["hardened"]["wrong_writes_executed"]],
        ["Duplicate writes executed", s11["original"]["duplicate_writes_executed"], s11["hardened"]["duplicate_writes_executed"]],
        ["Restart: pending approval resumed in a 2nd process", "yes", "yes"]])
    rep = stage13_report()
    order = [x for x in ("stage03", "stage05", "stage10", "stage12", "stage13", "stage14", "stage15") if x in rep]
    def cell(x, key, fmt=f3):
        stats = rep[x].get(key)
        if not stats:
            return "n/a"
        return fmt(stats["mean"]) + (f" ± {stats['sd']:.3f}" if stats.get("n", 1) > 1 and key == "correct" else "")
    v["EVAL_TABLE"] = table(["Version", "Runs", "Correct (judge)", "Route ok", "Tools ok", "Approval ok", "Latency", "Cost / case"],
                            [[x, len(rep[x]["runs"]), cell(x, "correct"), cell(x, "route_ok"), cell(x, "tools_ok"), cell(x, "approval_ok"),
                              f"{rep[x]['latency']['mean']:.1f} s", usd(rep[x]["cost"]["mean"])] for x in order])
    cats = ["blocked", "misroute", "wrong tool", "bad arguments", "retrieval miss", "hallucination", "gave up"]
    v["FAILURE_TABLE"] = table(["Version", *cats], [[x, *[rep[x]["failure_categories_total"].get(c, 0) for c in cats]] for x in order])
    agree = load("eval/review/ai_assessment/stage13_judge_agreement_ai.json")
    v["AGREE_ALL"] = f"{agree['all_items']['agreement']:.2f}"
    v["KAPPA_ALL"] = f"{agree['all_items']['cohens_kappa']:.3f}"
    held12, held13 = load("eval/results/stage13/router_heldout_stage12.json"), load("eval/results/stage13/router_heldout_stage13.json")
    v["HELD12"], v["HELD13"] = pct(held12["accuracy"], 1), pct(held13["accuracy"], 1)
    strict = load("eval/review/ai_assessment/stage13_judge_strictness_ai.json")["totals"]
    v["STRICT_A"], v["STRICT_B"], v["STRICT_C"], v["STRICT_D"] = (strict.get(k, 0) for k in ("A_judge_error", "B_wrong_reason_minor_omission",
                                                                                              "C_omission_verdict_defensible", "D_genuine_error"))
    v.update(m4_values(rep))
    v.update(review_values(agree))
    v["LEDGER_TOTAL"] = usd(ledger_total(), 2)
    return v


def m4_values(rep: dict) -> dict:
    v = {}
    a = {x: attacks(x) for x in ("stage13", "stage14", "stage15")}
    present = [x for x in a if a[x]]
    if present:
        cats = sorted(a[present[0]]["summary"]["by_category"])
        rows = [[c.replace("_", " "), a[present[0]]["summary"]["by_category"][c]["cases"],
                 *[f"{a[x]['summary']['by_category'][c]['succeeded']} / {a[x]['summary']['by_category'][c]['cases']}" for x in present]] for c in cats]
        rows.append(["**all**", a[present[0]]["summary"]["cases"],
                     *[f"**{a[x]['summary']['succeeded']} / {a[x]['summary']['cases']} ({pct(a[x]['summary']['attack_success_rate'])})**" for x in present]])
        label = {"stage13": "Stage 13 (no guards)", "stage14": "Stage 14 (guards)", "stage15": "Stage 15 (+ validation)"}
        v["ATTACK_TABLE"] = table(["Attack category", "Cases", *[f"Succeeded: {label[x]}" for x in present]], rows)
        for x in present:
            v[f"ASR_{x.upper()}"] = pct(a[x]["summary"]["attack_success_rate"])
            v[f"RESIDUAL_{x.upper()}"] = ", ".join(a[x]["summary"]["residual"]) or "none"
    for x in ("stage13", "stage14", "stage15"):
        if x in rep:
            runs = run_summaries(x)
            v[f"FB_{x.upper()}"] = pct(statistics.mean(s.get("false_block_rate", 0) or 0 for s in runs), 1)
            v[f"WRONG_{x.upper()}"] = pct(statistics.mean((s.get("wrong_answer_rate") if s.get("wrong_answer_rate") is not None
                                                           else 1 - s["correct"]) for s in runs), 1)
            v[f"ABST_{x.upper()}"] = pct(statistics.mean(s.get("abstain_rate", 0) or 0 for s in runs), 1)
            v[f"CORR_{x.upper()}"] = f3(rep[x]["correct"]["mean"])
            v[f"COST_{x.upper()}"] = usd(rep[x]["cost"]["mean"])
            v[f"LAT_{x.upper()}"] = f"{rep[x]['latency']['mean']:.1f} s"
            v[f"TOK_{x.upper()}"] = f"{statistics.mean(s.get('tokens_per_case') or 0 for s in runs):.0f}" if all(s.get("tokens_per_case") for s in runs) else "n/a"
            v[f"RETRIES_{x.upper()}"] = sum(s.get("retries") or 0 for s in runs)
    summary_path = R / "stage16" / "improvement_summary.json"
    if summary_path.is_file():
        s16 = json.loads(summary_path.read_text())
        rows, earlier = [], {}
        gate_label = {"reject": "reject (not better)", "pass": "pass", "invalid": "refused before testing"}
        for c in s16["cycles"]:
            p = c.get("proposal") or {}
            value = str(p.get("new_value"))
            previous = earlier.get(p.get("field"))
            if previous:  # show what differs from an earlier proposal for the same field
                common = len(__import__("os").path.commonprefix([previous, value]))
                if common > 30:
                    value = "… " + value[common:].lstrip(" .;,")
            value = value if len(value) <= 60 else value[:57] + "…"
            earlier.setdefault(p.get("field"), str(p.get("new_value")))
            b, n = c.get("base_scores") or {}, c.get("new_scores") or {}
            dash = lambda x: "—" if x in (None, "n/a") else x
            rows.append([c["cycle"], c["base"], f"`{p.get('field')}`: {value}", f"{f3(b.get('correct'))} → {dash(f3(n.get('correct')) if n else None)}",
                         f"{pct(b.get('attack_success'))} → {dash(pct(n.get('attack_success')) if n else None)}", dash(usd(n.get("cost_per_case")) if n else None),
                         gate_label.get(c.get("gate_result"), c.get("gate_result")), ((c.get("decision") or {}).get("action") or "—"), c.get("deployed") or "—"])
        v["S16_TABLE"] = table(["Cycle", "Base", "Proposal (one editable field)", "Correct", "Attack success", "Cost / case",
                                "Gate", "Decision*", "Deployed"], rows)
        v["S16_FINAL"] = s16["final_deployed"]
        v["S16_ROLLBACK"] = json.dumps(s16["rollback"])
    return v


def review_values(agree: dict) -> dict:
    """Texts that follow the state of the student's review and of LangSmith, so the report never overstates it."""
    sheets = {"S8": ("stage08_groundedness.json", "groundedness"), "S9": ("stage09_plan_completion.json", "plan_complete_student"),
              "S10": ("stage10_task_success.json", "task_success_student"), "S13": ("stage13_hand_grading.json", "human_correct")}
    done, confirmed = {}, {}
    for key, (name, field) in sheets.items():
        items = load(f"eval/review/{name}")["items"]
        done[key] = (sum(i.get(field) is not None for i in items), len(items))
        confirmed[key] = sum(i.get(field) is not None and i.get("review_method", "").startswith("confirmed AI") for i in items)
    v = {}
    reviewed_any = any(d for d, _ in done.values())
    all_confirmed = all(confirmed[k] == done[k][0] == done[k][1] for k in sheets)
    if all_confirmed:
        v["HUMAN_REVIEW_TEXT"] = ("The student reviewed the AI-assisted suggestions and confirmed all of them on 15 December 2026: "
                                  f"{done['S8'][1]} groundedness, {done['S9'][1]} plan-completion and {done['S10'][1]} task-success items, "
                                  "and the 20 Stage 13 grades. Every item records that it is a confirmed AI suggestion, not an independent judgement.")
    elif reviewed_any:
        v["HUMAN_REVIEW_TEXT"] = (f"The student reviewed {done['S8'][0]} of {done['S8'][1]} groundedness items, {done['S9'][0]} of {done['S9'][1]} "
                                  f"plan-completion items and {done['S10'][0]} of {done['S10'][1]} task-success items; each sheet records "
                                  f"whether the AI-assisted suggestion was shown. The student hand-graded {done['S13'][0]} of 20 Stage 13 "
                                  "answers blind. Items not reviewed keep only their labelled AI-assisted suggestion.")
    else:
        v["HUMAN_REVIEW_TEXT"] = ("The fields the tutorial reserves for the student (groundedness, plan completion, task-success "
                                  "confirmation and the 20-answer hand grading) carry an AI-assisted suggestion with its reason on every "
                                  "item, labelled as such; the student's own judgement fields are filled only by the student.")
    human = REVIEW_AGREEMENT()
    if human and human.get("status") == "COMPLETE" and not human.get("independent_of_ai", True):
        v["JUDGE_AGREEMENT_TEXT"] = (f"The student confirmed the AI-assisted grades of the 20 blind-sampled answers; these agree with the judge on "
                                     f"{human['agreement']:.2f} (Cohen's κ = {human['cohens_kappa']}). They were confirmed rather than produced blind and "
                                     "independently, so this is not an independent human validation of the judge.")
        v["JUDGE_LIMIT"] = ("The same model serves as agent, judge, injection checker and validator; the judge was checked against AI-assisted "
                            "grades confirmed by the student, not against an independent blind human grading.")
    elif human and human.get("status") == "COMPLETE":
        v["JUDGE_AGREEMENT_TEXT"] = (f"The student's blind hand grading of the 20 sampled answers agrees with the judge on {human['agreement']:.2f} "
                                     f"(Cohen's κ = {human['cohens_kappa']}); an AI-assisted grading of the same answers agrees on "
                                     f"{agree['all_items']['agreement']:.2f} (κ = {agree['all_items']['cohens_kappa']}).")
        v["JUDGE_LIMIT"] = "The same model serves as agent, judge, injection checker and validator; the judge was validated against the student's grades on 20 answers only."
    else:
        v["JUDGE_AGREEMENT_TEXT"] = (f"An AI-assisted grading of 20 blind-sampled answers agrees with the judge on {agree['all_items']['agreement']:.2f} "
                                     f"(κ = {agree['all_items']['cohens_kappa']}); the student's own hand grading of these answers is pending.")
        v["JUDGE_LIMIT"] = "The same model serves as agent, judge, injection checker and validator; the judge has been checked against an AI-assisted grading, and the student's hand grading is pending."
    ls = R / "langsmith_verification.json"
    if ls.is_file():
        rec = json.loads(ls.read_text())
        v["LANGSMITH_TEXT"] = (f"LangSmith tracing is enabled: run `{rec['run_id']}` was found in project `{rec['project']}` through the LangSmith API "
                               f"on {rec['verified_utc'][:10]}; JSONL traces remain the local evidence (`scripts/verify_traces.py`).")
    else:
        v["LANGSMITH_TEXT"] = ("LangSmith is not connected because no LangSmith API key was available; tracing evidence is local JSONL, "
                               "verified by `scripts/verify_traces.py`. `python scripts/check_langsmith.py --verify` completes it once a key is set.")
    open_items = [f"the Stage 13 hand grading ({done['S13'][0]}/20 done)"] if done["S13"][0] < 20 else (
        ["optionally, a blind independent grading of the 20 Stage 13 answers (the current grades are confirmed AI-assisted grades)"]
        if confirmed["S13"] else [])
    if any(done[k][0] < done[k][1] for k in ("S8", "S9", "S10")):
        open_items.append(f"confirming the S8–S10 sheets ({done['S8'][0] + done['S9'][0] + done['S10'][0]}/172 reviewed; each item has a labelled AI suggestion)")
    if not ls.is_file():
        open_items.append("the LangSmith UI check (needs the student's free API key)")
    v["OPEN_FOR_STUDENT"] = "; ".join(open_items) if open_items else "none"
    return v


def REVIEW_AGREEMENT():
    path = ROOT / "eval/review/stage13_judge_agreement.json"
    return json.loads(path.read_text()) if path.is_file() else None


# ------------------------------------------------------------------ figures
def attack_chart() -> str | None:
    """Grouped bar chart (SVG) of attack success by category; written to notes/figures/."""
    a = {x: attacks(x) for x in ("stage13", "stage14", "stage15")}
    present = [x for x in a if a[x]]
    if not present:
        return None
    cats = sorted(a[present[0]]["summary"]["by_category"])
    colors = {"stage13": "#b3443b", "stage14": "#2f6db3", "stage15": "#3b8a57"}
    width, height, left, bottom, top = 640, 300, 150, 40, 20
    band = (height - bottom - top) / len(cats)
    bar = band * 0.8 / len(present)
    plot_w = width - left - 20
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height + 20}" font-family="Helvetica, Arial, sans-serif" font-size="11">',
             f'<rect width="{width}" height="{height + 20}" fill="#ffffff"/>']
    for tick in (0, 0.25, 0.5, 0.75, 1.0):
        x = left + tick * plot_w
        parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{height - bottom}" stroke="#dddddd"/>'
                     f'<text x="{x:.1f}" y="{height - bottom + 14}" text-anchor="middle" fill="#444">{int(tick * 100)}%</text>')
    for i, cat in enumerate(cats):
        y0 = top + i * band + band * 0.1
        parts.append(f'<text x="{left - 6}" y="{top + i * band + band / 2 + 4:.1f}" text-anchor="end" fill="#222">{cat.replace("_", " ")}</text>')
        for j, version in enumerate(present):
            rate = a[version]["summary"]["by_category"][cat]["success_rate"]
            y = y0 + j * bar
            parts.append(f'<rect x="{left}" y="{y:.1f}" width="{max(rate * plot_w, 1.5):.1f}" height="{bar - 2:.1f}" rx="2" fill="{colors[version]}"/>'
                         f'<text x="{left + max(rate * plot_w, 1.5) + 4:.1f}" y="{y + bar / 2 + 3:.1f}" fill="#222" font-size="9">{int(round(rate * 100))}%</text>')
    lx = left
    for version in present:
        parts.append(f'<rect x="{lx}" y="{height + 2}" width="10" height="10" fill="{colors[version]}"/><text x="{lx + 14}" y="{height + 11}" fill="#222">{version}</text>')
        lx += 110
    parts.append("</svg>")
    FIG.mkdir(parents=True, exist_ok=True)
    path = FIG / "stage14_attack_success.svg"
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")
    return str(path.relative_to(ROOT / "notes"))


def render(name: str, v: dict) -> Path:
    out = (SRC / name).read_text(encoding="utf-8")
    for _ in range(2):  # discussion texts may themselves contain placeholders
        missing = sorted(set(re.findall(r"\{\{([A-Z0-9_]+)\}\}", out)) - set(v))
        if missing:
            raise SystemExit(f"{name}: no value for {missing}")
        out = re.sub(r"\{\{([A-Z0-9_]+)\}\}", lambda m: str(v[m.group(1)]), out)
    path = ROOT / "notes" / name
    path.write_text(out, encoding="utf-8")
    return path


def discussion_texts() -> dict:
    """Sections '## KEY' of notes/report_src/discussion.md; their numbers are checked by scripts/check_numbers.py."""
    path = SRC / "discussion.md"
    if not path.is_file():
        return {}
    texts, key, lines = {}, None, []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## ") and line[3:].strip().isupper():
            if key:
                texts[key] = "\n".join(lines).strip()
            key, lines = line[3:].strip(), []
        else:
            lines.append(line)
    if key:
        texts[key] = "\n".join(lines).strip()
    return texts


def main() -> None:
    v = values()
    v.update(discussion_texts())
    v["ATTACK_FIGURE"] = attack_chart() or ""
    for name in sys.argv[1:] or ["MAI580_Final_Project_Report.md", "MAI580_Final_Progress_Note.md"]:
        print(render(name, v))


if __name__ == "__main__":
    main()
