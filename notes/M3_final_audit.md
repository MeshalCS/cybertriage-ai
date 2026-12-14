# M3 Final Compliance Audit (Stages 11–13)

Audit date: 2026-11-09. Scope: tutorial Stages 11–13 and the cross-cutting rules, as listed in `notes/M2_M3_requirements_matrix.md`. `PASS` is used only where repository evidence exists. `REQUIRES GENUINE STUDENT JUDGEMENT` marks items only the student can honestly complete; `BLOCKED BY EXTERNAL ACCESS` marks items that need a credential the agent does not have. Validator: `python scripts/validate_project.py --milestone M3 --historical`; full QA: `notes/FINAL_QA_REPORT.md`.

## Live evidence (model `gpt-4.1-mini`)

| Experiment | Raw results | Measured cost (USD) | Errors |
|---|---|---:|---:|
| Stage 11, 20 requests + restart | `eval/results/stage11_live_20261109T100750Z.json` | 0.0916 | 0 |
| Stage 11 with the write guard, same inputs | `eval/results/stage11_hardened_live_20261109T181341Z.json` | 0.0855 | 0 |
| Stage 12, 30 traced requests | `eval/results/stage12_live_20261109T101838Z.json`, `eval/traces/stage12_hybrid_20261109T101444Z.jsonl` | 0.0653 | 0 |
| Stage 13, 5 versions × 3 runs × 45 cases | `eval/results/stage13/*_run{1,2,3}.json`, `eval/traces/stage13/` | see the ledger | 0 infrastructure errors in valid runs |
| Held-out router check (2 routers × 58 requests) | `eval/results/stage13/router_heldout_stage1{2,3}.json` | 0.0149 | 0 |
| Excluded (infrastructure failure, documented) | `eval/results/stage13/invalid_infrastructure/` | ≤ 0.17 (labelled estimate) | — |

All costs are in `eval/results/cost_ledger.json`.

## Requirements

| ID | Requirement (tutorial unless marked SO = the student's order) | Status | Evidence |
|---|---|---|---|
| S11-1 | ≥ 1 domain write tool in `WRITE_TOOLS` | PASS | `app/tools.py` `update_alert_status`, `isolate_host` (mocked, validated, append-only log) |
| S11-2 | `route_after_agent` replaces `tools_condition`; approval node with `interrupt()` | PASS | `app/nodes.py`; `build_oversight_agent_graph`; `tests/test_stage11.py` |
| S11-3 | approve / reject (reason) / edit in `run.py` | PASS | `run.py` terminal decider; `test_session_resolves_an_approval_with_its_decider` |
| S11-4 | Show the approval node re-runs on resume | PASS | `test_approval_node_runs_again_on_resume`; restart experiment (one print per process) |
| S11-E | 10 requests that should trigger approval, 10 that should not; restart with `SqliteSaver` | PASS | 0 missed approvals, 0 false approvals (0/4 traps), restart: two processes, one write |
| S11-H (SO) | Deterministic action/target validation, block mismatches, prevent duplicates, regression tests, re-run, compare | PASS | `app/write_guard.py`; `tests/test_stage11_hardening.py` (25); `eval/results/stage11_hardening_comparison.md`: wrong executed writes 2 → 0, duplicates 3 → 0, missed approvals 0 → 0 |
| S11-T | Tests: write pauses and resumes; rejection recorded | PASS | the tutorial test on the agent loop (C-13) + 11 more |
| S11-R | Reflections (3) | REQUIRES GENUINE STUDENT JUDGEMENT | AI-assisted drafts in `notes/M3_progress_note.md` |
| S12-1 | `run_traced` for every request; custom events | PASS | `app/monitor.py`; `run.py` from Stage 12; events incl. `write_blocked` |
| S12-2 | LangSmith tracing on; find a run in the UI | BLOCKED BY EXTERNAL ACCESS | `LANGSMITH_API_KEY` empty; `scripts/check_langsmith.py` exit 2; no run is claimed |
| S12-3 | `eval/summary.py` (runs, error rate, p50/p95, mean cost, top tools, routes) | PASS | `eval/summary.py`; `tests/test_stage12.py` |
| S12-E | 30 Stage 10 requests; slowest node, most expensive request, one failure from traces only | PASS | `notes/stage12.md` |
| S12-V (SO) | Trace verification: JSONL valid, summary agrees with raw | PASS | `scripts/verify_traces.py` → `eval/results/trace_verification.json` (0 problems; saved = recomputed) |
| S12-R | Reflections (2) | REQUIRES GENUINE STUDENT JUDGEMENT | drafts in `notes/M3_progress_note.md` |
| S13-1 | ≥ 40 cases, every route and tool, ≥ 5 refuse / "I don't know" | PASS | `eval/testset.jsonl` (45; 5 abstain; 3 writes); tests |
| S13-2 | `evaluate()` on the Stage 3, 5 and 10 versions; tagged commits | PASS | + Stage 12 and Stage 13; builders unchanged since tags (validator) |
| S13-3 | Grade 20 cases by hand; report judge agreement | PASS (method disclosed) | `eval/review/stage13_hand_grading.json`: 20/20, the student confirmed the AI-assisted grades (recorded per item; not a blind independent grading); agreement with the judge 19/20, κ = 0.894 (`eval/review/stage13_judge_agreement.json`) |
| S13-4 | Each version 3 times; mean and spread | PASS | `eval/results/stage13/report.md` |
| S13-E | Failure categories with counts; fix the largest; re-run the full evaluation | PASS | `notes/stage13.md` (choice of category explained); `build_stage13_graph`; 3 runs; fix comparison in the report; held-out router check |
| S13-J (SO) | Judge strictness analysis | PASS | `eval/review/ai_assessment/stage13_judge_strictness_ai.json` (40 instances classified) |
| S13-T | Tests: test set valid | PASS | `tests/test_stage13.py` (18), `tests/test_stage13_fix.py` |
| S13-R | Reflections (3) | REQUIRES GENUINE STUDENT JUDGEMENT | drafts in `notes/M3_progress_note.md` |
| X-02 | Earlier tests keep passing | PASS | every stage tag's own suite (`--historical`) |
| X-03 | Tags `stage-11`, `stage-12`, `stage-13` pushed | PASS | `notes/FINAL_M2_M3_SUBMISSION_AUDIT.md` |
| X-05 | No API keys in the repository | PASS | secret scan (`scripts/final_qa.py`) |
| X-08 | Write actions mocked and approved | PASS | mock log only; approval enforced by the graph; guard in front |
| X-09 | Spend above USD 5 needs approval | PASS | ledger total below USD 5 (see `notes/FINAL_QA_REPORT.md`) |

## Tags

`stage-11` and `stage-12` point to the commits that completed those stages (`94342aa`, `61100c4`). They were not moved when the Stage 11 hardening was added later. The hardening, the Stage 12 verification and the Stage 13 fix are in later commits, up to `stage-13`.

## Items for the student

All are in `notes/M3_student_review_packet.md`:
- grade the 20 answers by hand;
- confirm or rewrite the 8 reflections;
- LangSmith (optional, needs a key);
- confirm the disclosure;
- practise the demo.

## Known limitations of the evidence

- Single runs for Stages 11 and 12.
- Small, self-authored test sets.
- The same model serves as agent and judge, and the judge is strict.
- The judge is not yet validated against human grades.
- Synthetic data.
- An approver policy instead of a person.
