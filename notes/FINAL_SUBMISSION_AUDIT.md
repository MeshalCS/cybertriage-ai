# Final Submission Audit — MAI 580 Project (M1–M4)

Audit date: 14 December 2026. Sources: the course tutorial (`tutorial/index.html`, identical to `aniskoubaa/agentic_workflow_tutorial` at `be99d83`; stage pages, "Final integration and demo", "Timeline and grading"), the course project plan (`aniskoubaa/mai580_agentic_ai` `project/project_plan.md` at `18e47c0`), and the instructor's December submission e-mail (push the final code; resubmit the link on XEducation; make the repository readable, public or with a token; include the PDF progress note in the repository). The project video's official description covers the tutorial tour and Stage 1 only. Status values: **PASS** (verified evidence in the repository) · **PARTIAL** · **BLOCKED** (needs a credential or an external action) · **STUDENT** (only the student can honestly do it).

## A. Requirements

| Requirement | Official source | Evidence | Status | Remaining action |
|---|---|---|---|---|
| Stages 1–5 (graph, workflow, routing, tools, ReAct loop), experiments, tests, tags | Tutorial M1 stages | `app/`, `tests/test_stage01.py`…`05`, `eval/results/stage0[1-5]_live_*`, tags `stage-01`…`05`, `notes/M1_report.md` | PASS | — |
| Stages 6–10 (memory, store, RAG, planning, hybrid), experiments, tests, tags | Tutorial M2 stages | `notes/M2_report.md`, `eval/results/stage0[6-9]_live_*`, `stage10_live_*`, tags `stage-06`…`10` | PASS | — |
| Stage 11 human oversight (interrupt, approve/edit/reject, restart) | Tutorial Stage 11 | `tests/test_stage11*.py`, `eval/results/stage11_*` | PASS | — |
| Stage 12 monitoring (`run_traced`, events, `eval/summary.py`) | Tutorial Stage 12 | `app/monitor.py`, `eval/traces/`, `eval/results/trace_verification.json` | PASS | — |
| Stage 12 "find a run in the LangSmith UI" | Tutorial Stage 12 task 3 | `scripts/check_langsmith.py` exits 2: no `LANGSMITH_API_KEY`; no LangSmith run is claimed | BLOCKED | Student: create a free key at smith.langchain.com, put `LANGSMITH_API_KEY=<key>` and `LANGSMITH_TRACING=true` in `.env`, run `python scripts/check_langsmith.py --verify`, open the printed URL |
| Stage 13 test set ≥ 40, evaluate Stages 3/5/10, 3 runs, failure analysis, fix, re-run | Tutorial Stage 13 | `eval/testset.jsonl` (45), `eval/results/stage13/report.md`, `notes/stage13.md` | PASS | — |
| Stage 13 "grade 20 cases by hand; report judge agreement" | Tutorial Stage 13 task 3 | `eval/review/stage13_hand_grading.json`: 20/20 graded, by student confirmation of the AI-assisted grades (method recorded; not blind); agreement with the judge 19/20, κ = 0.894 (`eval/review/stage13_judge_agreement.json`) | PASS (method disclosed) | Optional: a blind independent grading (`python scripts/student_review.py stage13` after clearing the field) would make it an independent human check |
| Stage 14 attack set ≥ 20, guards, argument validation, limits, before/after tables, residual risk | Tutorial Stage 14 | `eval/attacks.jsonl` (30), `app/guards.py`, `eval/results/stage14/`, `notes/stage14.md` | PASS | — |
| Stage 15 validator, bounded retry, abstain, events; evaluation with reflection on/off | Tutorial Stage 15 | `app/reflection.py`, `tests/test_stage15.py`, `eval/results/stage13/stage15_run*.json`, `notes/stage15.md` | PASS | — |
| Stage 16 versioned config, improvement graph, ≥ 3 cycles, ≥ 1 rejection, rollback | Tutorial Stage 16 | `app/config.py`, `config/`, `improve/graph.py`, `improve/log.jsonl`, `eval/results/stage16/`, `notes/stage16.md` | PASS | — |
| Every stage tag pushed (`stage-01` … `stage-16`) | Tutorial grading rules | Release record (§C) | PASS | — |
| Earlier tests keep passing | Launch slides | `scripts/validate_project.py --milestone M4 --historical` runs every tag's own suite | PASS | — |
| Final integration: clean clone runs, full pipeline, traces, comparison, failure analysis, attack results, improvement log | Tutorial "Final integration" | `build_stage16_graph` (default in `run.py`), `notes/MAI580_Final_Project_Report.pdf` | PASS | — |
| Report ≤ 12 pages with the required sections and an AI-tool disclosure | Tutorial "Final integration" | `notes/MAI580_Final_Project_Report.pdf` (page count in §C) | PASS | — |
| Progress note (1–2 pages: built, tables, reflections) as a PDF in the repository | Tutorial grading page; instructor e-mail | `notes/MAI580_Final_Progress_Note.pdf` (+ `notes/M2_progress_note.md`, `notes/M3_progress_note.md`) | PASS | — |
| Reflection answers for every stage | Tutorial (each stage) | stage notes and progress notes; prepared with AI assistance from the evidence and disclosed as such | STUDENT | Student confirms that the answers reflect their own understanding |
| Human-judged fields (S8 groundedness, S9 plan completion, S10 task success, M1 quality scores) | Tutorial S8–S10; M1 | S8 36/36, S9 16/16, S10 120/120 filled: AI-assisted suggestions confirmed by the student on 15 December 2026 (method recorded per item); M1 Stage 2 quality scores were handled at M1 | PASS (method disclosed) | — |
| Live demo and defence (10 + 5 minutes) | Tutorial "Final integration" | `notes/demo_guide.md`, `notes/M2_M3_DEFENCE_GUIDE.md` | STUDENT | Student gives the demo |
| AI tools disclosed | Tutorial rules | `notes/ai_usage_disclosure.md`, report §11 | PASS | Student confirms it matches their own use |
| No API keys in the repository | Tutorial rules | `notes/SECURITY_AUDIT_PUBLIC_RELEASE.md` | PASS | — |
| Repository readable by the instructor | Instructor e-mail | public repository, verified without login (§C) | PASS | — |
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

| Item | Value |
|---|---|
| Final branch | `main` on `submission` = `https://github.com/MeshalCS/cybertriage-ai` |
| Final code and documents commit | `41733b7` on 14 December; later commits on `main` (15 December) add the release record, the review tool (`scripts/student_review.py`), the labelled AI suggestions in every review sheet, and the LangSmith `--verify` mode |
| Push | `git push submission main` (fast-forward `4ab33a0..41733b7`, no force) and `git push submission stage-14 stage-15 stage-16`; `stage-11` … `stage-13` and `main` up to `4ab33a0` were pushed earlier the same day. `git ls-remote submission` matched every local ref. |
| `origin` (instructor's tutorial repository) | untouched: `be99d83`; nothing was pushed to it |
| Tests | 225 passed, 4 skipped (opt-in live tests), 0 failed (`python -m pytest -q`) |
| Validators | M1 validator PASS; `validate_project.py --milestone M4 --historical`: {'PASS': 85, 'FAIL': 0, 'NEEDS STUDENT REVIEW': 0, 'BLOCKED': 1} (every stage tag's own suite passes); traces verified; 43/43 document numbers match the artefacts (`notes/FINAL_QA_REPORT.md`) |
| Security audit | clean: no credential in 49 commits or the tree; the real key appears nowhere; `.env` never committed (`notes/SECURITY_AUDIT_PUBLIC_RELEASE.md`) |
| Visibility | changed to **public** at the student's instruction after the audit. Verified anonymously at 2026-12-14T18:47:30Z: the API reports `private: false, visibility: public`; the repository page, README and both PDFs return HTTP 200 without login; both PDFs download intact (9 and 2 pages); the 16 tags are listed publicly |
| Final report (PDF) | https://github.com/MeshalCS/cybertriage-ai/blob/main/notes/MAI580_Final_Project_Report.pdf |
| Progress note (PDF) | https://github.com/MeshalCS/cybertriage-ai/blob/main/notes/MAI580_Final_Progress_Note.pdf |
| API spend | USD 2.72 (measured USD 2.55 + labelled estimate USD 0.17), below the USD 5 threshold |
| XEducation | not accessible from this environment; **the student must open "MAI 580 Project Submission" and submit `https://github.com/MeshalCS/cybertriage-ai`**. Grading uses the repository at the moment Submit is pressed. The e-mail's deadline reads "Monday 15 December 2026 10:00 AM (Riyadh)", but 15 December 2026 is a Tuesday, so the deadline shown on the portal is authoritative |

| Tag | Commit | Commit message |
|---|---|---|
| `stage-01` | `83fafe7` | Implement Stage 1 single-node graph |
| `stage-02` | `ad464f3` | Implement Stage 2 sequential workflow |
| `stage-03` | `de78120` | Implement Stage 3 conditional alert routing |
| `stage-04` | `7757631` | Implement Stage 4 synthetic alert tools |
| `stage-05` | `269979d` | Implement Stage 5 bounded ReAct alert agent |
| `stage-06` | `c8b90bd` | Record Stage 6 memory experiment: threads, trimming and restart |
| `stage-07` | `63853ba` | Record Stage 7 two-analyst memory experiment and notes |
| `stage-08` | `e7e9c05` | Record Stage 8 RAG experiment: three versions and chunk sizes |
| `stage-09` | `005309f` | Record Stage 9 planner experiment and a full plan trace |
| `stage-10` | `6c43335` | Record Stage 10 four-architecture comparison and chart |
| `stage-11` | `94342aa` | Record Stage 11 approval experiment and SQLite restart test |
| `stage-12` | `61100c4` | Record Stage 12 traces of the 30 Stage 10 requests and analysis |
| `stage-13` | `4ab33a0` | Document Stage 11 hardening, Stage 12 verification and Stage 13 results; M2/M3 notes, audi |
| `stage-14` | `e027121` | Record Stage 14 attack results before and after the guards, and the test-set re-run |
| `stage-15` | `76682c3` | Record Stage 15 test-set runs with validation and the attack set |
| `stage-16` | `61f5fed` | Record three Stage 16 improvement cycles, the gate and approval decisions, and the rollbac |
