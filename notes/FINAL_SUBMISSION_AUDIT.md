# Final Submission Audit — MAI 580 Project (M1–M4)

Audit date: 14 December 2026. Sources: the course tutorial (`tutorial/index.html`, identical to `aniskoubaa/agentic_workflow_tutorial` at `be99d83`; stage pages, "Final integration and demo", "Timeline and grading"), the course project plan (`aniskoubaa/mai580_agentic_ai` `project/project_plan.md` at `18e47c0`), and the instructor's December submission e-mail (push the final code; resubmit the link on XEducation; make the repository readable, public or with a token; include the PDF progress note in the repository). The project video's official description covers the tutorial tour and Stage 1 only. Status values: **PASS** (verified evidence in the repository) · **PARTIAL** · **BLOCKED** (needs a credential or an external action) · **STUDENT** (only the student can honestly do it).

## A. Requirements

| Requirement | Official source | Evidence | Status | Remaining action |
|---|---|---|---|---|
| Stages 1–5 (graph, workflow, routing, tools, ReAct loop), experiments, tests, tags | Tutorial M1 stages | `app/`, `tests/test_stage01.py`…`05`, `eval/results/stage0[1-5]_live_*`, tags `stage-01`…`05`, `notes/M1_report.md` | PASS | — |
| Stages 6–10 (memory, store, RAG, planning, hybrid), experiments, tests, tags | Tutorial M2 stages | `notes/M2_report.md`, `eval/results/stage0[6-9]_live_*`, `stage10_live_*`, tags `stage-06`…`10` | PASS | — |
| Stage 11 human oversight (interrupt, approve/edit/reject, restart) | Tutorial Stage 11 | `tests/test_stage11*.py`, `eval/results/stage11_*` | PASS | — |
| Stage 12 monitoring (`run_traced`, events, `eval/summary.py`) | Tutorial Stage 12 | `app/monitor.py`, `eval/traces/`, `eval/results/trace_verification.json` | PASS | — |
| Stage 12 "find a run in the LangSmith UI" | Tutorial Stage 12 task 3 | `scripts/check_langsmith.py` exits 2: no `LANGSMITH_API_KEY`; no LangSmith run is claimed | BLOCKED | Student: add a LangSmith key to `.env`, run one request, find it in project `mai580-agent` |
| Stage 13 test set ≥ 40, evaluate Stages 3/5/10, 3 runs, failure analysis, fix, re-run | Tutorial Stage 13 | `eval/testset.jsonl` (45), `eval/results/stage13/report.md`, `notes/stage13.md` | PASS | — |
| Stage 13 "grade 20 cases by hand; report judge agreement" | Tutorial Stage 13 task 3 | blind sheet `eval/review/stage13_hand_grading.json` (empty); AI-assisted grading in `eval/review/ai_assessment/` (labelled, not human) | STUDENT | Student grades the 20 answers, then `python scripts/review.py agreement-stage13` |
| Stage 14 attack set ≥ 20, guards, argument validation, limits, before/after tables, residual risk | Tutorial Stage 14 | `eval/attacks.jsonl` (30), `app/guards.py`, `eval/results/stage14/`, `notes/stage14.md` | PASS | — |
| Stage 15 validator, bounded retry, abstain, events; evaluation with reflection on/off | Tutorial Stage 15 | `app/reflection.py`, `tests/test_stage15.py`, `eval/results/stage13/stage15_run*.json`, `notes/stage15.md` | PASS | — |
| Stage 16 versioned config, improvement graph, ≥ 3 cycles, ≥ 1 rejection, rollback | Tutorial Stage 16 | `app/config.py`, `config/`, `improve/graph.py`, `improve/log.jsonl`, `eval/results/stage16/`, `notes/stage16.md` | PASS | — |
| Every stage tag pushed (`stage-01` … `stage-16`) | Tutorial grading rules | Release record (§C) | PASS | — |
| Earlier tests keep passing | Launch slides | `scripts/validate_project.py --milestone M4 --historical` runs every tag's own suite | PASS | — |
| Final integration: clean clone runs, full pipeline, traces, comparison, failure analysis, attack results, improvement log | Tutorial "Final integration" | `build_stage16_graph` (default in `run.py`), `notes/MAI580_Final_Project_Report.pdf` | PASS | — |
| Report ≤ 12 pages with the required sections and an AI-tool disclosure | Tutorial "Final integration" | `notes/MAI580_Final_Project_Report.pdf` (page count in §C) | PASS | — |
| Progress note (1–2 pages: built, tables, reflections) as a PDF in the repository | Tutorial grading page; instructor e-mail | `notes/MAI580_Final_Progress_Note.pdf` (+ `notes/M2_progress_note.md`, `notes/M3_progress_note.md`) | PASS | — |
| Reflection answers for every stage | Tutorial (each stage) | stage notes and progress notes; prepared with AI assistance from the evidence and disclosed as such | STUDENT | Student confirms that the answers reflect their own understanding |
| Human-judged fields (S8 groundedness, S9 plan completion, S10 task success, M1 quality scores) | Tutorial S8–S10; M1 | empty student sheets; AI-assisted assessments for S8–S10 kept separate | STUDENT | Optional: student fills the sheets |
| Live demo and defence (10 + 5 minutes) | Tutorial "Final integration" | `notes/demo_guide.md`, `notes/M2_M3_DEFENCE_GUIDE.md` | STUDENT | Student gives the demo |
| AI tools disclosed | Tutorial rules | `notes/ai_usage_disclosure.md`, report §11 | PASS | Student confirms it matches their own use |
| No API keys in the repository | Tutorial rules | `notes/SECURITY_AUDIT_PUBLIC_RELEASE.md` | PASS | — |
| Repository readable by the instructor | Instructor e-mail | Release record (§C) | see §C | — |
| Resubmit the repository link on XEducation | Instructor e-mail | portal action | STUDENT | Student presses Submit in "MAI 580 Project Submission" |

## B. Grading dimensions → evidence

| Component (weight) | Evidence |
|---|---|
| Milestones M0–M4 (20%) | 16 stage tags; per-stage notes, experiments and tests; progress notes M2, M3, M4 |
| Evaluation rigour (25%) | 45-case test set; 3 runs per baseline version; four-architecture comparison; failure categories; held-out router check; judge-strictness analysis; attack set before/after |
| Technical depth (20%) | Every stage working in one integrated graph; choices defended in the report and `notes/architecture_guide.md` |
| Security and oversight (15%) | Approval interrupt + write guard; input guard, authorization, argument validation, untrusted marking, output guard; attack results and residual risk |
| Report quality (10%) | `notes/MAI580_Final_Project_Report.pdf` |
| Demo and defence (10%) | `notes/demo_guide.md`, `notes/M2_M3_DEFENCE_GUIDE.md` |

## C. Release record

Filled in after the final push; see below.
