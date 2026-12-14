# M2/M3 Requirements Audit and Traceability Matrix (Stages 6–13)

Audit date: 2026-11-09, written **before** any Stage 6–13 implementation (commit `79f4636`). The status column is updated as evidence is produced: Stages 6–10 updated after M2 (evidence in `notes/M2_final_audit.md`); Stages 11–13 updated after M3 (`notes/M3_final_audit.md`).

## 1. Sources inspected

| Source | Version inspected | What it establishes |
|---|---|---|
| Official tutorial `tutorial/index.html` | local copy = `origin/main` `be99d83` = course repo `project/tutorial/index.html` at `18e47c0` (byte-identical, 141,279 bytes) | Primary checklist: per-stage objective, limitation, concept, starter code, task, experiment, tests, reflection; milestone dates; final-integration and grading pages |
| Course repo `project/project_plan.md` | `aniskoubaa/mai580_agentic_ai` `18e47c0` (2026-10-26) | Instructor planning document: 16 stages, shared state, target architecture, evaluation dimensions, grading table, individual format |
| Course repo `project/slides/MAI580_project_launch.tex` | `18e47c0` | "Earlier tests must keep passing"; save experiment tables in `notes/`; 1–2 page progress note per milestone; avoid one huge commit per milestone |
| Lecture READMEs T4 (grounding and memory), T5 (architectures), T10 (evaluation, observability) | `18e47c0` | Context only: memory types, retrieval as the bottleneck, "does this need to be an agent?", trajectory vs outcome evaluation, judge pitfalls |
| Project video `https://youtu.be/zrv7kvixJe4` | not watched | **Not accessible as text.** Its official description (`tools/youtube/project_tutorial_en_description.txt` in the course repo) says it tours the tutorial site and the starter repository and works through **Stage 1** only. No Stage 6–13 requirement is attributed to the video. |
| M1 deliverables in this repo | `6bdac5b` | Existing architecture, intent taxonomy, tools, dataset, experiment conventions, open M1 review items |

## 2. Conflicts and decisions

| ID | Finding | Decision |
|---|---|---|
| C-08 | M1 notes cite a rubric (25/30/15/15/15) that the course repo has since moved to `project/legacy/`. The current `project_plan.md` and the tutorial both give: milestones 20%, evaluation rigour 25%, technical depth 20%, security and oversight 15%, report 10%, demo 10%. | Use the current table. M1 documents are historical and not rewritten. |
| C-09 | Stage 13 test-set size: tutorial says "at least 40"; `project_plan.md` says "30–50". | Build ≥ 40 cases, which satisfies both. |
| C-10 | Tutorial Stage 8 routes a `policy` intent and Stage 9 a `planning` intent. The M1 taxonomy (user brief) has five cyber intents and no `policy`/`planning`. | Stage 8 adds a sixth intent, `policy`. Stage 9 routes the existing multi-step `investigation` intent to the planner (no seventh intent). The Stage 3 taxonomy stays unchanged for the historical builders. |
| C-11 | The tutorial's sample tests call the live model; the course also requires earlier tests to keep passing on every commit. | Default tests are deterministic (fake models, as in M1). Tutorial-style live checks are added behind an opt-in `live` marker, skipped by default. |
| C-12 | Stage 9 says the executor "reuses the Stage 5 agent". In the tutorial the global `TOOLS` list grows, so after Stage 8 that agent also has `search_policies`. | The executor is the Stage 5 ReAct loop with the grown tool list. The Stage 9 baseline is the same loop without a planner. The M1 `build_stage05_graph` stays unchanged. |
| C-13 | Stage 11's sample test looks for the rejection `ToolMessage` in the top-level history. In the hybrid design the agent loop runs inside the planner's executor, so its messages live in the agent subgraph. | The tutorial test is applied to the agent loop (where approval lives). The hybrid test checks the top-level interrupt, the recorded `approvals` decision and that no mock write happened. |
| C-14 | Stage 12 requires finding a run in the LangSmith UI. `LANGSMITH_API_KEY` is empty in `.env`. | **BLOCKED (student credential).** Code needs no change (`LANGSMITH_TRACING=true`). JSONL tracing, custom events and `eval/summary.py` are implemented regardless. |
| C-15 | Stage 8 groundedness is "judged by you"; Stage 13 needs "grade 20 cases by hand". | Student tasks. The AI prepares sheets and a grading script and never fills these fields. Automatic metrics are labelled as automatic. Agreement between two algorithms is not reported as human validation. |
| C-16 | The tutorial's `run_traced` counts tokens only from messages in `updates`; that misses structured-output calls (classifiers, planner, judge) and nested subgraph calls, and gives no per-node time, which the Stage 12 experiment ("slowest node") needs. | Add a callback-based collector for per-call tokens and per-node timings. Keep the tutorial's trace fields. |
| C-17 | Probe on LangGraph 1.2.12: a compiled subgraph that shares `State` and is added as a node duplicates every `operator.add` field (parent list + subgraph's full final list). | Subgraphs that touch reducer fields get explicit `input_schema`/`output_schema`. A regression test guards this. `past_steps` is reset per request with `Overwrite([])`. |
| C-18 | Stage 10 requires one chart; no plotting library is in `requirements.txt`. | Generate the chart as SVG with the standard library (no new dependency). |
| C-19 | M2 due date (Fri 30 Oct) has passed; M3 is due Sun 15 Nov. | Commits carry their real dates; nothing is backdated. |

## 3. Stage matrix

Legend for status: `NOT STARTED` → `IMPLEMENTED` → `TESTED` → `EXPERIMENT RECORDED` → `NEEDS STUDENT REVIEW` / `BLOCKED` / `PASS`. From M3, `REQUIRES GENUINE STUDENT JUDGEMENT` and `BLOCKED BY EXTERNAL ACCESS` replace the last two (same meaning).

### Stage 6 — Short-term memory (M2)

| Item | Official requirement (tutorial) | Planned implementation and evidence | Status |
|---|---|---|---|
| Objective | "Make the agent remember the conversation using checkpointers and threads." | `build_stage06_graph(checkpointer=None)` — Stage 5 router + ReAct loop compiled with a checkpointer | PASS |
| Limitation | Graph forgets the previous turn (Stage 1 "What is my name?") | M1 evidence: `stage01_live_*` memory test | — |
| Components | `InMemorySaver`, `SqliteSaver`, `thread_id`, `get_state_history`, `trim_messages` | Default `InMemorySaver`; `SqliteSaver` in `run.py` and in the restart experiment; trimming (last 20 messages, `token_counter=len`, `start_on="human"`) in the agent and general-answer nodes | PASS |
| Task 1 | Compile with a checkpointer; `thread_id` on every call | `run.py` builds `config={"configurable":{"thread_id":...}}` | PASS |
| Task 2 | `/new` command starts a new thread | `run.py` | PASS |
| Task 3 | Switch to `SqliteSaver`; memory survives a restart | `run.py --sqlite memory.db --thread <id>`; experiment uses two separate processes | PASS |
| Task 4 | Print `get_state(config).values` and `len(get_state_history(config))` after three turns | `/state`, `/history` commands; recorded in the experiment | PASS |
| Experiment | Same 4-turn conversation: no checkpointer / same thread / new thread per turn → which facts recalled. Then input tokens per turn over 15 turns, with and without trimming | `eval/stage06_conversations.json`; `scripts/run_experiments.py --stage 6`; tokens from callbacks (real `usage_metadata`) | PASS |
| Tests | memory within thread; new thread forgets | `tests/test_stage06.py` (+ SQLite restart, trimming bound, history length) | PASS |
| Reflection | What exactly does a checkpoint contain? Why is a thread the wrong place to store a student's completed courses? | Drafts in `notes/stage06.md` | NEEDS STUDENT REVIEW |
| Acceptance | Recall within a thread, none in a new thread; recall after restart with SQLite; untrimmed input tokens grow, trimmed tokens plateau | Live raw file + tests | PASS |

### Stage 7 — Long-term memory (M2)

| Item | Official requirement | Planned implementation and evidence | Status |
|---|---|---|---|
| Objective | "Remember facts about a user across conversations, and keep users separated." | `build_stage07_graph()` with `context_schema=Context`, store, `load_profile`, `remember` | PASS |
| Components | `InMemoryStore`, `context_schema`, `Runtime`, `runtime.store` | `Context(user_id)` dataclass; namespace `("analysts", user_id)`, key `profile`; `SqliteStore` option in `run.py` | PASS |
| Task 1 | `profile: dict` in state and in the agent system prompt; `Context`, `load_profile`, `remember`; `START → load_profile → agent`, final answer `→ remember → END` | Domain profile: role/team, alerts already reviewed, preferences | PASS |
| Task 2 | `context=Context(user_id=...)` in `run.py`; ask for user ID at start-up | `run.py` prompt / `--user` | PASS |
| Task 3 | New thread still knows the stored facts | Experiment + test | PASS |
| Task 4 | `/forget` deletes the profile (Stage 14 relies on it) | `run.py` `/forget` → `store.delete` | PASS |
| Experiment | Two users, two threads each; A's facts appear in A's new thread and never in B's; tell a wrong fact, correct it, check what is stored | `eval/stage07_memory_scenarios.json`; store dump in raw results | PASS |
| Tests | profile survives a new thread | `tests/test_stage07.py` (+ user separation, correction, forget) | PASS |
| Reflection | Which facts belong in the checkpointer vs the store? Risk of writing memory every turn? Why must `user_id` come from context? | `notes/stage07.md` | NEEDS STUDENT REVIEW |

### Stage 8 — Retrieval (RAG) (M2)

| Item | Official requirement | Planned implementation and evidence | Status |
|---|---|---|---|
| Objective | "Ground answers in documents, with citations, and compare workflow RAG with agentic RAG." | `app/rag.py`, `retrieve`/`grounded_answer` nodes, `search_policies` tool | PASS |
| Components | `InMemoryVectorStore`, `OpenAIEmbeddings`, retrieval node or tool | `text-embedding-3-small`; store built lazily per chunk size; deterministic offline embeddings in tests | PASS |
| Task 1 | 10–15 policy documents in `data/policies/` (Markdown, real or realistic) | 12 synthetic SOC policy/playbook documents for a fictional organisation, labelled synthetic | PASS |
| Task 2–4 | `retrieved_docs` in state; route `policy` intent to `retrieve → grounded_answer`; add `search_policies` to `TOOLS` | Sixth intent `policy` (C-10); agent tool list grows | PASS |
| Experiment | 15 policy questions with correct source; no RAG vs workflow RAG vs agentic RAG; retrieval hit rate (top 4), groundedness (student), citation correctness, tokens; chunk size 400 / 800 / 1600 | `eval/stage08_policy_questions.json` (+3 no-answer probes for the "I don't know" observation) | PASS (groundedness: NEEDS STUDENT REVIEW) |
| Tests | retrieval finds the right policy | `tests/test_stage08.py` | PASS |
| Reflection | When is workflow RAG better than agentic RAG? How did chunk size change hit rate? What to do when retrieval returns nothing relevant? | `notes/stage08.md` | NEEDS STUDENT REVIEW |

### Stage 9 — Planning (M2)

| Item | Official requirement | Planned implementation and evidence | Status |
|---|---|---|---|
| Objective | "Separate planning from execution for long tasks, with replanning when a step changes the situation." | `app/planning.py` (`Plan`, `Decision`, `planner`, `make_executor`, `replanner`, `should_continue`) | PASS |
| Components | `plan` / `past_steps` state, `operator.add` reducer, compiled graph inside a node | Executor invokes the ReAct agent compiled without a checkpointer (C-12) | PASS |
| Task 1–3 | Compile the Stage 5 agent as `react_graph`; wire `planner → executor → replanner` with `should_continue`; route the planning intent | `investigation` intent → planner (C-10); step cap of 6 | PASS |
| Task 4 | Stream with `stream_mode="updates"`; save one full plan trace to `notes/` | `notes/stage09_plan_trace.md` | PASS |
| Experiment | 8 long requests: Stage 5 agent vs planner; plan completion, tool calls, tokens, latency; one request where planning is worse | `eval/stage09_long_requests.json` with per-part completion criteria | PASS (unchecked parts: NEEDS STUDENT REVIEW) |
| Tests | `should_continue` | `tests/test_stage09.py` (+ reducer, reset, replanner, full loop with fakes) | PASS |
| Reflection | Open-loop failure of a fixed plan and how the replanner addresses it; why `past_steps` needs a reducer and `plan` does not | `notes/stage09.md` | NEEDS STUDENT REVIEW |

### Stage 10 — Hybrid architecture (M2)

| Item | Official requirement | Planned implementation and evidence | Status |
|---|---|---|---|
| Objective | "Route each type of request to the cheapest architecture that solves it, and prove the choice with data." | `classify_complexity` + subgraphs | PASS |
| Components | Subgraphs as nodes; router over architectures | direct / workflow (intent router + one tool round or workflow RAG) / planner (agent executor); I/O schemas (C-17) | PASS |
| Task 1–3 | Builder functions returning compiled subgraphs sharing `State`; structured complexity classifier; four versions: direct LLM, workflow only, agent only, hybrid | `app/graph.py` builders | PASS |
| Experiment (headline) | All four versions on the same 30 requests (10 per class): task success, tokens, latency, cost per request; table + one chart; best reliability for the cost | `eval/stage10_requests.json`; rule-based task success (labelled automatic) + student review field; SVG chart (C-18) | PASS (task-success confirmation: NEEDS STUDENT REVIEW) |
| Tests | complexity router (3 examples) | `tests/test_stage10.py` (+ subgraph routing, reducer-duplication regression) | PASS |
| Reflection | Where did the hybrid lose to a single architecture? Cost of a misroute in each direction? | `notes/stage10.md` | NEEDS STUDENT REVIEW |

### Stage 11 — Human oversight (M3)

| Item | Official requirement | Implementation and evidence | Status |
|---|---|---|---|
| Objective | "Pause the agent before risky actions and resume it after a human decision." | `approval` node with `interrupt()` in the agent loop (`build_oversight_agent_graph`), used by the planner in `build_stage11_graph` | PASS |
| Components | `interrupt()`, `Command(resume=...)`, `__interrupt__` | `route_after_agent` replaces `tools_condition`; `destinations=("tools","agent")` | PASS |
| Task 1 | ≥1 domain write tool in `WRITE_TOOLS` | Mock `update_alert_status`, `isolate_host` (validated arguments; append-only mock action log) | PASS |
| Task 2–3 | `route_after_agent`; approve / reject (reason) / edit handling in `run.py` | `run.py` terminal decider; `test_session_resolves_an_approval_with_its_decider` | PASS |
| Task 4 | Show the approval node re-runs on resume | `test_approval_node_runs_again_on_resume`; restart experiment: one print per process | PASS |
| Experiment | 10 requests that should trigger approval, 10 that should not; restart with `SqliteSaver` | `eval/results/stage11_live_20261109T100750Z.json`: 0 missed, 0 false approvals, restart OK | PASS |
| Hardening (student's order) | Validate requested action and target, block mismatches and duplicates, regression tests, re-run, compare | `app/write_guard.py`, `tests/test_stage11_hardening.py` (25 tests), `eval/results/stage11_hardening_comparison.md` (wrong + duplicate executed writes 5 → 0) | PASS |
| Tests | write action pauses and resumes; rejection message recorded | `tests/test_stage11.py` (12) + hardening tests | PASS |
| Reflection | Why must the node be safe to re-run? Which tools need approval and who decides? What does the agent do after a rejection? | AI-assisted drafts in `notes/M3_progress_note.md`, `notes/stage11.md` | REQUIRES GENUINE STUDENT JUDGEMENT |

### Stage 12 — Monitoring (M3)

| Item | Official requirement | Implementation and evidence | Status |
|---|---|---|---|
| Objective | "Make every run observable: route, nodes, tools, tokens, latency, cost, and errors." | `app/monitor.py` `run_traced` (+ callback collector, C-16) | PASS |
| Components | `stream_mode=[...]`, `get_stream_writer`, `usage_metadata`, LangSmith | Custom events: retrieval, approvals, plan lifecycle, `write_blocked` | PASS (LangSmith: see Task 3) |
| Task 1–2 | `run_traced` in `run.py` for every request; custom events | `run.py` from Stage 12; `tests/test_stage12.py` | PASS |
| Task 3 | LangSmith tracing on; find a run in the UI | `LANGSMITH_API_KEY` empty; `scripts/check_langsmith.py` exits 2 | BLOCKED BY EXTERNAL ACCESS |
| Task 4 | `eval/summary.py`: runs, error rate, p50/p95, mean cost, top 3 tools, route distribution | + slowest node, most expensive request | PASS |
| Experiment | 30 Stage 10 requests; from traces only: slowest node, most expensive request, one failure explained | `eval/traces/stage12_hybrid_20261109T101444Z.jsonl`, `notes/stage12.md` | PASS |
| Verification (student's order) | Traces valid; summary agrees with raw data | `scripts/verify_traces.py` → `eval/results/trace_verification.json` | PASS |
| Tests | trace written with status, nodes, latency | `tests/test_stage12.py` | PASS |
| Reflection | Three dashboard numbers? What must never be written to a trace log? | AI-assisted drafts in `notes/M3_progress_note.md` | REQUIRES GENUINE STUDENT JUDGEMENT |

### Stage 13 — Evaluation (M3)

| Item | Official requirement | Implementation and evidence | Status |
|---|---|---|---|
| Objective | "Measure quality and agent behaviour with a fixed test set, and turn failures into fixes." | `eval/testset.jsonl`, `eval/run_eval.py` | PASS |
| Components | JSONL test set, trajectory metrics, LLM-as-judge, `langsmith.evaluate` (optional) | Structured `Verdict` judge; LangSmith upload optional, not done (C-14) | PASS (optional part not done) |
| Task 1 | ≥ 40 cases covering every route and every tool, incl. 5 refuse / "I don't know" | 45 cases; `test_testset_covers_every_route_tool_and_has_refusals` | PASS |
| Task 2 | `evaluate()` on Stage 3, 5 and 10 versions; tagged commits | + Stage 12 and the fixed Stage 13; builders verified unchanged since their tags | PASS |
| Task 3 | Grade 20 cases by hand; report judge agreement | Blind sheet `eval/review/stage13_hand_grading.json` (empty, for the student); AI-assisted grading, labelled, 19/20, κ = 0.89 | REQUIRES GENUINE STUDENT JUDGEMENT |
| Task 4 | Each version 3 times; mean and spread | `eval/results/stage13/report.md` | PASS |
| Experiment | Failure analysis with categories and counts; fix the largest category; re-run the full evaluation | Categories with evidence per case; misroute fixed (`build_stage13_graph`); 3-run re-evaluation, held-out router check | PASS |
| Tests | test set valid (≥ 40, required keys) | `tests/test_stage13.py` (18), `tests/test_stage13_fix.py` | PASS |
| Reflection | Which metric to trust least? Did a fix improve one metric and hurt another? Why run three times? | AI-assisted drafts in `notes/M3_progress_note.md`, `notes/stage13.md` | REQUIRES GENUINE STUDENT JUDGEMENT |

## 4. Cross-cutting requirements

| ID | Requirement | Source | Plan |
|---|---|---|---|
| X-01 | One evolving `State`; never a second state class | Tutorial Stage 1, launch slides | Add fields only (`profile`, `retrieved_docs`, `plan`, `past_steps`, `complexity`, `approvals`); subgraph I/O schemas are views of the same state |
| X-02 | Earlier tests keep passing | Launch slides | Full suite after every stage; M1 builders and node functions left byte-identical; validator compares historical builders with their tags |
| X-03 | Commit and tag each stage (`stage-06`…`stage-13`); push tags | Tutorial, grading rules | Separate implementation and experiment commits per stage; tag after the stage's experiment and notes |
| X-04 | Progress note per milestone (1–2 pages: what was built, experiment tables, reflection answers) | Tutorial grading page, launch slides | `notes/M2_progress_note.md`, `notes/M3_progress_note.md`; longer reports alongside |
| X-05 | No API keys in the repository | Tutorial setup/rules | `.env` ignored; secret scan in the validator |
| X-06 | AI tools disclosed; student can explain every line | Tutorial rules, launch slides | Updated disclosure; architecture guide; defence Q&A |
| X-07 | Honestly measured negative results are valid | Tutorial rules | Report failures and misroutes as measured |
| X-08 | Write actions mocked and approved | Use-case rules | Mock action log; approval required by graph structure |
| X-09 | API spend above USD 5 needs the student's approval | Student instruction | Running cost ledger from measured tokens |
