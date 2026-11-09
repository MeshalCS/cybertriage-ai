# M2 Final Compliance Audit (Stages 6–10)

Audit date: 2026-11-09. Scope: tutorial Stages 6–10 and the cross-cutting rules, as listed in `notes/M2_M3_requirements_matrix.md`. `PASS` is used only where repository evidence exists. `NEEDS STUDENT REVIEW` marks items whose technical evidence exists but which need the student's judgement or confirmation. Validator output: `eval/results/validation_M2.json` (`python scripts/validate_project.py --milestone M2 --historical`).

## Live evidence (model `gpt-4.1-mini`, one run each)

| Stage | Raw results | Model calls | Measured cost (USD) | Errors |
|---|---|---:|---:|---:|
| 6 | `eval/results/stage06_live_20261109T085542Z.json` | 110 | 0.0378 | 0 |
| 7 | `eval/results/stage07_live_20261109T090237Z.json` | 30 | 0.0054 | 0 |
| 8 | `eval/results/stage08_live_20261109T091714Z.json` | 262 (+ embeddings) | 0.0580 (+0.0003) | 0 |
| 9 | `eval/results/stage09_live_20261109T092658Z.json` | 128 | 0.0742 | 0 |
| 10 | `eval/results/stage10_live_20261109T094240Z.json` | 314 | 0.1099 | 0 |
| Opt-in live tests | `eval/results/live_tests_M2_*.txt` | 4 tests | not in ledger (a few cents at most) | 0 |

## Requirements

| ID | Requirement (tutorial) | Status | Evidence |
|---|---|---|---|
| S6-1 | Compile with a checkpointer; `thread_id` on every call | PASS | `build_stage06_graph`; `run.py` `MemorySession.config`; `tests/test_stage06.py` |
| S6-2 | `/new` command starts a new thread | PASS | `run.py`; `test_session_new_command_starts_a_fresh_thread` |
| S6-3 | `SqliteSaver`; memory survives a restart | PASS | `run.py --db/--thread`; two-process experiment (pids 28699 → 28703 recalled name and alert); `test_sqlite_checkpoints_survive_a_restart` |
| S6-4 | Print `get_state(config).values` and `len(get_state_history(config))` after three turns | PASS | `/state`, `/history`; experiment snapshot: 8 messages, 14 checkpoints |
| S6-5 | Message trimming | PASS | `trim_history` (`trim_messages`, `token_counter=len`, `start_on="human"`); trimming test |
| S6-E | 4-turn conversation three ways; input tokens per turn over 15 turns with and without trimming | PASS | Stage 6 raw file and `notes/stage06.md` |
| S6-T | Tests: memory within thread; new thread forgets | PASS | 10 tests pass |
| S6-R | Reflections (2) | NEEDS STUDENT REVIEW | Drafts in `notes/M2_progress_note.md`, `notes/stage06.md` |
| S7-1 | `profile` in state and system prompt; `Context`, `load_profile`, `remember`; `START → load_profile → …`, final answer `→ remember → END` | PASS | `app/state.py`, `app/nodes.py`, `build_stage07_graph`; `diagrams/stage07.mmd` |
| S7-2 | `context=Context(user_id=...)` in `run.py`; ask for user ID at start-up | PASS | `run.py` `ask_user_id`, `--user` |
| S7-3 | New thread still knows the stored facts | PASS | Experiment A2, B2, A5; `test_profile_survives_new_thread` |
| S7-4 | `/forget` deletes the profile | PASS | `run.py`; experiment forget test; `test_session_forget_and_profile_commands` |
| S7-E | Two users, two threads each; isolation; wrong fact then correction | PASS | Stage 7 raw file: 0 leaks; stored list after correction ALT-002, ALT-009, ALT-011 |
| S7-T | Test: profile survives new thread | PASS | 10 tests pass |
| S7-R | Reflections (3) | NEEDS STUDENT REVIEW | Drafts |
| S8-1 | 10–15 policy documents in `data/policies/` | PASS | 13 synthetic documents |
| S8-2 | `retrieved_docs` in state | PASS | `app/state.py` |
| S8-3 | Route the `policy` intent to `retrieve → grounded_answer` | PASS | `build_stage08_graph`; streamed-order test |
| S8-4 | `search_policies` added to the agent's tools | PASS | `RAG_TOOLS` (M1 `TOOLS` unchanged; tested) |
| S8-E1 | 15 questions with correct source; no RAG vs workflow RAG vs agentic RAG; hit rate (top 4), citation correctness, tokens | PASS | Stage 8 raw file and `notes/stage08.md` |
| S8-E2 | Groundedness, "judged by you" | NEEDS STUDENT REVIEW | `eval/review/stage08_groundedness.json` (36 items, 0 judged) |
| S8-E3 | Chunk size 400 vs 800 vs 1600 | PASS | Chunk-size table (hit@4, MRR, citations, tokens) |
| S8-T | Test: retrieval finds the right policy | PASS | 16 offline tests; the live retrieval test passed once |
| S8-R | Reflections (3) | NEEDS STUDENT REVIEW | Drafts |
| S9-1 | Stage 5 agent compiled without a checkpointer as `react_graph` for `make_executor` | PASS | `build_agent_graph()`; `build_planner_graph` |
| S9-2 | `planner → executor → replanner` with `should_continue` | PASS | `_add_planning_nodes`; `test_should_continue`, full-loop test |
| S9-3 | Route the planning intent into this sub-flow | PASS | `investigation → planner` in `build_stage09_graph` (mapping recorded as C-10) |
| S9-4 | Stream with `stream_mode="updates"`; save one full plan trace to `notes/` | PASS | `notes/stage09_plan_trace.md` |
| S9-E1 | 8 long requests: Stage 5 agent vs planner; completion, tool calls, tokens, latency; one case where planning is worse | PASS | Stage 9 raw file and `notes/stage09.md` (L2 worse; L1/L5/L6/L7 equal at higher cost) |
| S9-E2 | Completion of parts that cannot be checked automatically | NEEDS STUDENT REVIEW | `eval/review/stage09_plan_completion.json` (16 items) |
| S9-T | Test: `should_continue` | PASS | 9 tests pass |
| S9-R | Reflections (2) | NEEDS STUDENT REVIEW | Drafts |
| S10-1 | Earlier stages as builder functions returning compiled subgraphs sharing `State` | PASS | `build_direct_graph`, `build_workflow_graph`, `build_agent_graph`, `build_planner_subgraph` (with I/O views) |
| S10-2 | Structured-output complexity classifier and routing | PASS | `classify_complexity`, `route_by_complexity`; tests; 3 live router tests passed once |
| S10-3 | Four versions: direct LLM, workflow only, agent only, hybrid | PASS | `build_architecture_versions()` |
| S10-E1 | All four on the same 30 requests (10 per class); task success, tokens, latency, cost per request; table and one chart | PASS | Stage 10 raw file; `notes/stage10.md`; `notes/figures/stage10_success_vs_cost.svg` |
| S10-E2 | Task success confirmation | NEEDS STUDENT REVIEW | `eval/review/stage10_task_success.json` (29 priority rows incl. 3 known check errors) |
| S10-T | Test: complexity router | PASS | 13 offline tests |
| S10-R | Reflections (2) | NEEDS STUDENT REVIEW | Drafts |
| X-01 | One evolving `State`, no second state class | PASS | `app/state.py` (I/O views are filters of `State`, documented) |
| X-02 | Earlier tests keep passing | PASS | 96 tests pass; every tag's own suite passes (`--historical`); historical builders unchanged since their tags |
| X-03 | Commit and tag each stage; push the tags | PASS | Tags `stage-06` `c8b90bd`, `stage-07` `63853ba`, `stage-08` `e7e9c05`, `stage-09` `005309f`, `stage-10` `6c43335` |
| X-04 | 1–2 page progress note | NEEDS STUDENT REVIEW | `notes/M2_progress_note.md` (draft; reflections unconfirmed) |
| X-05 | No API keys in the repository | PASS | Validator secret scan; `.env` untracked |
| X-06 | AI tools disclosed; student can explain the work | NEEDS STUDENT REVIEW | `notes/ai_usage_disclosure.md`, `notes/architecture_guide.md`, `notes/defence_qa_M2_M3.md` |
| X-07 | Honest measurement, including negative results | PASS | Planner and hybrid cost results reported as measured; known check errors listed |
| X-09 | API spend within the student's USD 5 budget | PASS | USD 0.29 measured (`eval/results/cost_ledger.json`) |

## Push to the private submission repository

Verified 2026-11-09 after `git push submission main` (fast-forward `6bdac5b..ff72db2`, no force) and `git push submission stage-06 … stage-10`:

| Ref | Local = remote |
|---|---|
| `main` | `ff72db2` |
| `stage-01` … `stage-05` (M1, unchanged) | `83fafe7`, `ad464f3`, `de78120`, `7757631`, `269979d` |
| `stage-06` … `stage-10` (M2) | `c8b90bd`, `63853ba`, `e7e9c05`, `005309f`, `6c43335` |

`git ls-remote submission` matched every local ref. `origin/main` is still the public starter commit `be99d83`, and no project commit was ever pushed to `origin`. An anonymous GitHub API request for the repository returns HTTP 404, which is consistent with a private repository. Whether the instructor's collaborator invitation has been accepted cannot be checked without the owner's GitHub login (M1 recorded it as pending). This audit update is in a later commit on `main`.

## Items for the student

All collected in `notes/M2_student_review_packet.md`: 12 reflections, Stage 8 groundedness (36), Stage 9 plan completion (16), Stage 10 task-success confirmation (29 priority rows), the AI-use disclosure, and demo practice. M1's open items are unchanged and separate.

## Known limitations of the evidence

One run per experiment; small, self-authored test sets; automatic substring checks with known errors in both directions; synthetic data. The project video (`https://youtu.be/zrv7kvixJe4`) was not watched; its official description says it covers the tutorial tour and Stage 1 only.
