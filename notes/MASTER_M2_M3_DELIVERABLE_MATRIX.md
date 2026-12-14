# Master Deliverable Matrix — M2 + M3

Every deliverable, where it is, which requirement it serves (IDs from `notes/MASTER_M2_M3_REQUIREMENTS_AUDIT.md`) and its status. Paths are relative to the repository root.

## Code

| Deliverable | Location | Serves | Status |
|---|---|---|---|
| One evolving `State`, `Context`, subgraph I/O views | `app/state.py` | Stages 6–13, X-01 | PASS |
| Memory nodes, RAG nodes, routers, approval node, write guard node, guarded router | `app/nodes.py` (M1 code unchanged, M2/M3 appended) | Stages 6–13 | PASS |
| Retrieval over 13 synthetic policies | `app/rag.py`, `data/policies/` | Stage 8 | PASS |
| Plan-execute-replan | `app/planning.py` | Stage 9 | PASS |
| Read tools and mocked write tools | `app/tools.py` | Stages 4, 11 | PASS |
| Deterministic write guard | `app/write_guard.py` | SO-04 | PASS |
| Tracing, custom events, usage callbacks | `app/monitor.py`, `app/usage.py` | Stage 12 | PASS |
| One builder per stage (`build_stage06_graph` … `build_stage13_graph`, `build_stage11_hardened_graph`) | `app/graph.py` | Stages 6–13, G-03 | PASS |
| Terminal runner, stages 1–13 | `run.py` | Stages 6–13 | PASS |

## Evaluation and experiments

| Deliverable | Location | Serves | Status |
|---|---|---|---|
| Experiment inputs, Stages 6–11 | `eval/stage06_conversations.json` … `eval/stage11_approval_requests.json` | Stages 6–11 | PASS |
| 45-case test set | `eval/testset.jsonl` | Stage 13 Task 1 | PASS |
| Evaluation harness | `eval/run_eval.py` | Stage 13 | PASS |
| Live raw results (one per experiment) | `eval/results/stage06_live_*` … `stage12_live_*` | Stages 6–12 | PASS |
| Stage 11 hardened re-run and comparison | `eval/results/stage11_hardened_live_20261109T181341Z.json`, `eval/results/stage11_hardening_comparison.{json,md}` | SO-04 | PASS |
| Stage 12 trace log and verification | `eval/traces/stage12_hybrid_20261109T101444Z.jsonl`, `eval/results/trace_verification.json` | Stage 12, SO-05 | PASS |
| Stage 13 runs (5 versions × 3) with traces | `eval/results/stage13/stage{03,05,10,12,13}_run{1,2,3}.json`, `eval/traces/stage13/` | Stage 13 Tasks 2, 4 | PASS |
| Stage 13 report: mean ± SD, categories, fix comparison | `eval/results/stage13/report.{json,md}` | Stage 13 experiment | PASS |
| Held-out router check | `eval/results/stage13/router_heldout_stage1{2,3}.json` | SO-08 | PASS |
| Excluded runs (infrastructure) with policy | `eval/results/stage13/invalid_infrastructure/` | SO-07 | PASS |
| Cost ledger (measured, plus labelled estimate) | `eval/results/cost_ledger.json` | budget rule | PASS |
| Stage 10 chart | `notes/figures/stage10_success_vs_cost.svg` | Stage 10 | PASS |

## Human-judged sheets and AI-assisted assessments

| Deliverable | Location | Serves | Status |
|---|---|---|---|
| Student sheets (empty): S8 groundedness, S9 plan completion, S10 task success, S13 hand grading | `eval/review/stage08_groundedness.json`, `stage09_plan_completion.json`, `stage10_task_success.json`, `stage13_hand_grading.json` | Stages 8, 9, 10, 13 | REQUIRES GENUINE STUDENT JUDGEMENT |
| AI-assisted assessments, labelled | `eval/review/ai_assessment/` (S8, S9, S10, S13 grading, agreement, judge strictness) | SO-02, SO-09, SO-11 | PASS |

## Tests and checks

| Deliverable | Location | Serves | Status |
|---|---|---|---|
| Deterministic tests (181) + 4 opt-in live tests | `tests/` | G-03, every stage | PASS |
| Project validator (with historical suites) | `scripts/validate_project.py` | G-03 | PASS |
| Number check of the documents | `scripts/check_numbers.py` → `eval/results/number_check.json` | SO-12 | PASS |
| Full QA run | `scripts/final_qa.py` → `eval/results/final_qa_summary.json`, `eval/results/pytest_junit.xml` | SO-13 | PASS |

## Documents

| Deliverable | Location | Serves | Status |
|---|---|---|---|
| Progress notes | `notes/M2_progress_note.md`, `notes/M3_progress_note.md` | G-01 | PASS (reflections: student) |
| Reports | `notes/M2_report.md`, `notes/M3_report.md` | report grade | PASS |
| Stage notes | `notes/stage06.md` … `notes/stage13.md`, `notes/stage09_plan_trace.md` | G-04 | PASS |
| Diagrams | `diagrams/stage06.mmd` … `diagrams/stage13.mmd`, `diagrams/stage11_hardened_agent.mmd`, `diagrams/stage13_evaluation_loop.mmd` and sequence/class diagrams | technical depth | PASS |
| Methodology and threats to validity | `notes/experiment_methodology.md` | evaluation rigour | PASS |
| Architecture guide | `notes/architecture_guide.md` | G-07 | PASS |
| Requirements matrix and audits | `notes/M2_M3_requirements_matrix.md`, `notes/M2_final_audit.md`, `notes/M3_final_audit.md`, `notes/MASTER_M2_M3_REQUIREMENTS_AUDIT.md`, `notes/FINAL_M2_M3_SUBMISSION_AUDIT.md` | SO-01 | PASS |
| Execution log | `notes/MASTER_M2_M3_EXECUTION_LOG.md` | SO-01 | PASS |
| QA report | `notes/FINAL_QA_REPORT.md` | SO-13 | PASS |
| Defence preparation | `notes/M2_M3_DEFENCE_GUIDE.md`, `notes/defence_qa_M2_M3.md`, `notes/demo_guide.md` | demo grade | PASS |
| Review packets | `notes/M2_student_review_packet.md`, `notes/M3_student_review_packet.md` | G-10 | PASS |
| AI-use disclosure | `notes/ai_usage_disclosure.md` | G-07 | REQUIRES GENUINE STUDENT JUDGEMENT (confirmation) |
| README | `README.md` | all | PASS |
