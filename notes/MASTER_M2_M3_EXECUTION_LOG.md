# M2 + M3 Execution Log

What was done, in order, with the evidence each step left. Times are from git commits (local time, +03) and from the timestamps inside the result files (UTC). The work was done by Claude Code (Anthropic, Claude Opus 5.5) on the student's machine, at the student's direction (see `notes/ai_usage_disclosure.md`).

## 2026-11-09 — M2 (Stages 6–10)

| Time (+03) | Step | Evidence |
|---|---|---|
| 11:44 | Requirements audit and Stage 6–13 traceability matrix written **before** implementation | commit `79f4636`, `notes/M2_M3_requirements_matrix.md` |
| 11:57–12:46 | Stages 6–10: one implementation commit and one experiment commit per stage; one live run per experiment | commits `57f6417` … `6c43335`; tags `stage-06` … `stage-10`; `eval/results/stage06_live_*` … `stage10_live_*` |
| 12:55–12:56 | M2 progress note, report, audit, review packet, validator; validation incl. historical suites; push to `submission` verified | commits `8c78fd0`, `ff72db2`, `6d3bac5`; `eval/results/validation_M2.json`; `notes/M2_final_audit.md` |

## 2026-11-09 — M3 (Stages 11–13)

| Time | Step | Evidence |
|---|---|---|
| 13:09 (+03) | Stage 11 approval interrupt, mocked write tools; live experiment (20 requests) and two-process restart | commits `ec26758`, `94342aa`; `eval/results/stage11_live_20261109T100750Z.json` |
| 13:20 (+03) | Stage 12 tracing; 30 Stage 10 requests traced | commits `88e6e1e`, `61100c4`; `eval/traces/stage12_hybrid_20261109T101444Z.jsonl` |
| 13:26 (+03) | Stage 13 harness and 45-case test set; evaluation started | commit `6bf5f62` |
| 13:26–13:51 (+03) | `stage03` ×3, `stage05` ×3, `stage10` run 1 complete, 0 errors | `eval/results/stage13/stage0{3,5}_run{1,2,3}.json`, `stage10_run1.json` (commit `6bf5f62`) |
| 13:51:51 (+03) | **Incident:** the Mac went to sleep; the following runs failed with `OpenAIConnectionError` | `pmset -g log`; `eval/results/stage13/invalid_infrastructure/README.md` |
| 20:19 (+03) | Invalid runs archived unscored under a rule fixed before looking at their metrics; outage guard (retry 20/60/180 s, then abort without saving) | commit `34cc796` |
| 17:19–17:51 UTC | Re-run of `stage10` runs 2–3 and `stage12` runs 1–3 under `caffeinate -i -s`; 0 infrastructure errors | `eval/results/stage13/stage1{0,2}_run*.json` (commit `34cc796`) |
| 17:46–17:49 UTC | AI-assisted assessment of the M2 human-judged sheets (36 + 16 + 120 items); student sheets untouched | `eval/review/ai_assessment/stage0{8,9}_*_ai.json`, `stage10_task_success_ai.json` |
| 17:56 UTC | AI-assisted grading of the 20 Stage 13 answers, saved **before** the judge verdicts for the 10 blind items were loaded | `eval/review/ai_assessment/stage13_hand_grading_ai.json` |
| after 17:56 UTC | Judge agreement computed (`python scripts/review.py agreement-stage13-ai`) | `eval/review/ai_assessment/stage13_judge_agreement_ai.json` |
| 18:10 UTC | Judge-strictness analysis of all 40 "hallucination" failures | `eval/review/ai_assessment/stage13_judge_strictness_ai.json` |
| before 18:13 UTC | Stage 11 hardening: `app/write_guard.py`, guard node, `build_guarded_agent_graph`, `build_stage11_hardened_graph`; 24 regression tests | `tests/test_stage11_hardening.py` |
| before 18:13 UTC | Stage 13 fix: `make_guarded_complexity_classifier`, `build_stage13_graph`; per-run action log in the harness | `tests/test_stage13_fix.py` |
| 18:13 UTC | Stage 11 experiment re-run with the write guard; comparison with the original | `eval/results/stage11_hardened_live_20261109T181341Z.json`, `eval/results/stage11_hardening_comparison.md` |
| 18:14–18:15 UTC | Held-out router check, Stage 12 router vs Stage 13 router, on 58 requests not in the test set | `eval/results/stage13/router_heldout_stage1{2,3}.json` |
| from 18:15 UTC | Stage 13 version evaluated 3 times | `eval/results/stage13/stage13_run{1,2,3}.json`; provenance in `eval/results/stage13/stage13_provenance.json` |
| after the runs | Report with fix comparison; Stage 12 trace verification; docs; QA; commits; tag `stage-13`; push to `submission` | `eval/results/stage13/report.md`, `eval/results/trace_verification.json`, `notes/FINAL_QA_REPORT.md`, `notes/FINAL_M2_M3_SUBMISSION_AUDIT.md` |

## Decisions recorded with their timing

- **Which failure category to fix** was decided after the baseline counts were known. For Stage 12, "hallucination" (13) narrowly exceeded misroute (12). The inspection of the 13 (`stage13_judge_strictness_ai.json`) found 3 judge errors on complete answers and 10 answer defects, 9 of them omissions. Misroute was chosen because it is the largest category of genuine failures with a single cause, and the largest category overall for Stage 10. The router code was written before the baseline finished, from Stage 10/12 run-1 failures and the Stage 12 trace; its "simple" description was then rewritten to list the policy corpus topics instead of question phrasings.
- **Held-out check:** the deterministic question rule was refined after its output on held-out request P15 was inspected, before any model call on the held-out set. P15 therefore does not count as held-out evidence for that rule.
- **Blindness:** 10 of the 20 AI-graded answers (Stages 10 and 12) were not blind, because a list of failing cases had been printed before grading. This is recorded per item, and agreement is reported separately for the blind 10.
- **No result file was edited after it was written.** Invalid runs were moved, not deleted; the Stage 11 original result and manifest were not overwritten (the hardened run has its own files).
