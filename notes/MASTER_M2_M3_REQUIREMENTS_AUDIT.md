# Master Requirements Audit — M2 + M3 (Stages 6–13)

Audit date 2026-11-09. Every requirement is traced to its official source and to repository evidence. **Status values:** `PASS` (evidence in the repository) · `FAIL` · `IN PROGRESS` · `BLOCKED BY EXTERNAL ACCESS` (needs a credential or account the agent does not have) · `REQUIRES GENUINE STUDENT JUDGEMENT` (only the student can do it honestly). The per-stage detail is in `notes/M2_M3_requirements_matrix.md`, `notes/M2_final_audit.md` and `notes/M3_final_audit.md`; the final table is in `notes/FINAL_M2_M3_SUBMISSION_AUDIT.md`.

**Sources** (inspected 2026-11-09): **T** = official tutorial `tutorial/index.html` (identical to the course repository's `project/tutorial/index.html` at `18e47c0`); **PP** = course `project/project_plan.md` (`18e47c0`); **LS** = course `project/slides/MAI580_project_launch.tex`; **SO** = the student's own instructions for this work (not an official source, listed so that it can be checked too). The project video (`https://youtu.be/zrv7kvixJe4`) covers the tutorial tour and Stage 1 only (official description); no Stage 6–13 requirement is attributed to it.

## A. Course-level requirements

| ID | Requirement | Source | Implementation / evidence | Status | Gap → action |
|---|---|---|---|---|---|
| G-01 | Milestone progress note (1–2 pages: what was built, experiment tables, reflection answers) | T (grading page), LS | `notes/M2_progress_note.md`, `notes/M3_progress_note.md` | PASS (reflections: see G-10) | — |
| G-02 | Commit and tag each stage; push the tags | T | Tags `stage-06` … `stage-13` on `submission` (verified with `git ls-remote`, `notes/FINAL_M2_M3_SUBMISSION_AUDIT.md`) | PASS | — |
| G-03 | Earlier tests keep passing on every commit | LS | `scripts/validate_project.py --milestone M3 --historical` runs every stage tag's own suite in a temporary worktree | PASS | — |
| G-04 | Save experiment tables in `notes/` | LS | `notes/stage06.md` … `notes/stage13.md` | PASS | — |
| G-05 | Avoid one huge commit per milestone | LS | Separate implementation and experiment commits per stage (`git log`) | PASS | — |
| G-06 | No API keys in the repository | T | `.env` ignored and untracked; secret scan in `scripts/final_qa.py` and the validator | PASS | — |
| G-07 | Disclose AI tools; be able to explain every line | T, LS | `notes/ai_usage_disclosure.md`, `notes/architecture_guide.md`, `notes/M2_M3_DEFENCE_GUIDE.md` | REQUIRES GENUINE STUDENT JUDGEMENT | Student confirms the disclosure matches their own use and prepares to explain the code |
| G-08 | Honestly measured negative results are acceptable | T | Reports keep negative results (hybrid not better than the loop; judge strictness; W06 in the re-run) | PASS | — |
| G-09 | Grading weights: milestones 20, evaluation rigour 25, technical depth 20, security and oversight 15, report 10, demo 10 | T, PP | Evidence mapped in `notes/FINAL_M2_M3_SUBMISSION_AUDIT.md` §B | PASS (mapping) | The demo itself is delivered by the student |
| G-10 | Reflection answers (12 for M2, 8 for M3) | T (each stage) | AI-assisted first-person drafts, labelled, in the progress notes | REQUIRES GENUINE STUDENT JUDGEMENT | Student confirms or rewrites them in their own words |
| G-11 | Private repository shared with the instructor | course practice (M1 record) | `submission` = `MeshalCS/cybertriage-ai` (anonymous API: HTTP 404, consistent with private) | BLOCKED BY EXTERNAL ACCESS | Whether the instructor accepted the invitation can only be seen with the owner's GitHub login |

## B. Stage requirements (summary; detail in the stage matrix and audits)

| Stage | Objective / tasks | Experiment | Tests | Reflections | Status |
|---|---|---|---|---|---|
| 6 Short-term memory | Checkpointer, `thread_id`, `/new`, `SqliteSaver` restart, state/history, trimming | `stage06_live_20261109T085542Z.json` | `tests/test_stage06.py` | drafts | PASS; reflections REQUIRES GENUINE STUDENT JUDGEMENT |
| 7 Long-term memory | Store, `Context(user_id)`, `load_profile`/`remember`, `/forget` | `stage07_live_20261109T090237Z.json` | `tests/test_stage07.py` | drafts | PASS; reflections as above |
| 8 RAG | 13 policies, retrieval node, `search_policies`, workflow vs agentic, chunk sizes | `stage08_live_20261109T091714Z.json` | `tests/test_stage08.py` | drafts | PASS; groundedness "judged by you": AI-assisted assessment done, student sheet REQUIRES GENUINE STUDENT JUDGEMENT |
| 9 Planning | planner → executor → replanner, `past_steps` reducer, plan trace | `stage09_live_20261109T092658Z.json`, `notes/stage09_plan_trace.md` | `tests/test_stage09.py` | drafts | PASS; plan completion: AI-assisted done, student sheet REQUIRES GENUINE STUDENT JUDGEMENT |
| 10 Hybrid | complexity router, subgraphs, four versions, chart | `stage10_live_20261109T094240Z.json`, `notes/figures/stage10_success_vs_cost.svg` | `tests/test_stage10.py` | drafts | PASS; task success: AI-assisted done, student sheet REQUIRES GENUINE STUDENT JUDGEMENT |
| 11 Oversight | write tools behind `interrupt()`, approve/edit/reject, re-run on resume, restart | `stage11_live_20261109T100750Z.json` + hardened re-run | `tests/test_stage11.py`, `tests/test_stage11_hardening.py` | drafts | PASS; reflections as above |
| 12 Monitoring | `run_traced`, custom events, summary, LangSmith | `eval/traces/stage12_hybrid_20261109T101444Z.jsonl`, `trace_verification.json` | `tests/test_stage12.py` | drafts | PASS; LangSmith UI: BLOCKED BY EXTERNAL ACCESS |
| 13 Evaluation | ≥ 40 cases, evaluate Stages 3/5/10 (+12, 13), 3 runs, judge, hand grading, failure analysis, fix, re-run | `eval/results/stage13/report.md` | `tests/test_stage13.py`, `tests/test_stage13_fix.py` | drafts | PASS; hand grading REQUIRES GENUINE STUDENT JUDGEMENT |

## C. The student's order for this pass (SO)

| ID | Requirement | Evidence | Status |
|---|---|---|---|
| SO-01 | Full audit with requirement → source → evidence → status | this file; `notes/MASTER_M2_M3_DELIVERABLE_MATRIX.md`; `notes/MASTER_M2_M3_EXECUTION_LOG.md` | PASS |
| SO-02 | Evaluate every review item independently (S8: 36, S9: 16, S10: 120), with reasons, uncertain items marked, in separate AI-assisted files, never labelled human; recompute aggregates | `eval/review/ai_assessment/stage08_groundedness_ai.json`, `stage09_plan_completion_ai.json`, `stage10_task_success_ai.json`; `notes/M2_report.md` §6a | PASS |
| SO-03 | Draft the 12 M2 (and 8 M3) reflections in first person, labelled AI-assisted, with no invented personal experience | `notes/M2_progress_note.md`, `notes/M3_progress_note.md` | PASS (drafts); confirmation REQUIRES GENUINE STUDENT JUDGEMENT |
| SO-04 | Stage 11: deterministic validation of action and target, block or clarify mismatches, prevent duplicates, regression tests, re-run, compare | `app/write_guard.py`; `tests/test_stage11_hardening.py`; `eval/results/stage11_hardening_comparison.md` | PASS |
| SO-05 | Stage 12: verify traces, JSONL validity, summary agrees with raw | `scripts/verify_traces.py` → `eval/results/trace_verification.json` | PASS |
| SO-06 | LangSmith: do not invent or claim a run | `scripts/check_langsmith.py` exits 2 (key empty); every document says BLOCKED | BLOCKED BY EXTERNAL ACCESS |
| SO-07 | Stage 13: complete all valid runs; archive infrastructure failures under a documented policy | 15 valid runs (5 versions × 3); `eval/results/stage13/invalid_infrastructure/README.md` | PASS |
| SO-08 | Failure analysis and fix, re-evaluated | `notes/stage13.md`; `eval/results/stage13/report.md` (fix comparison); held-out router check | PASS |
| SO-09 | Grade the 20 blind answers independently before looking at judge verdicts; agreement, confusion matrix, kappa; label AI-assisted | `eval/review/ai_assessment/stage13_hand_grading_ai.json` (saved first), `stage13_judge_agreement_ai.json`; blindness disclosed per item (10 blind, 10 not) | PASS (with the disclosed blindness limit) |
| SO-10 | Disclose that hand grading by the student remains a human requirement | `notes/M3_student_review_packet.md`, `notes/M3_report.md`, `notes/ai_usage_disclosure.md` | PASS |
| SO-11 | Analyse judge strictness | `eval/review/ai_assessment/stage13_judge_strictness_ai.json`; `notes/stage13.md` | PASS |
| SO-12 | Documents: README, M2/M3 reports, progress notes, methodology, audits, stage notes, diagrams, failure analysis, defence guide; numbers checked programmatically | `notes/`, `diagrams/`; `scripts/check_numbers.py` → `eval/results/number_check.json` | PASS |
| SO-13 | Full QA without weakening tests | `scripts/final_qa.py` → `eval/results/final_qa_summary.json`; `notes/FINAL_QA_REPORT.md` | PASS |
| SO-14 | Commit, tag, push only to `submission`, no force, verify | `notes/FINAL_M2_M3_SUBMISSION_AUDIT.md` (push section) | PASS |
| SO-15 | Never: fabricate reflections, experiments, approvals, citations or human grades; claim LangSmith; remove limitations | Limitations sections kept and extended; AI-assisted files labelled; no human field filled | PASS |

## D. Items only the student can complete

1. Grade the 20 Stage 13 answers by hand (`eval/review/stage13_hand_grading.json`), then run `python scripts/review.py agreement-stage13`.
2. Confirm or rewrite the 20 reflection drafts.
3. Optionally fill the M2 human-judged sheets (S8, S9, S10), or keep the declared AI-assisted assessment.
4. LangSmith: add a key and find a run in the UI, or leave it as the documented limitation.
5. Confirm the AI-use disclosure; confirm the instructor's access to the private repository; give the demo.
