# CyberTriage AI — Architecture Guide (Stages 1–13)

A map of the code for the defence. Each entry says what a component does, where it is, and why it is built that way.

## How the code is organised

| File | Contents |
|---|---|
| `app/state.py` | The one `State` class (fields are only ever added), the `Context(user_id)` runtime context, and two subgraph I/O views |
| `app/llm.py` | `get_model()`: the chat model, created once, temperature 0 |
| `app/tools.py` | Five read-only tools over the synthetic alert dataset (M1); two mocked write tools (Stage 11) |
| `app/write_guard.py` | Stage 11 hardening: deterministic check of proposed writes against the analyst's request (no model call) |
| `app/nodes.py` | Node functions and node factories, with the Stage 6+ code appended after the unchanged M1 code |
| `app/rag.py` | Policy chunking, vector store, `retrieve_docs`, `search_policies` |
| `app/planning.py` | Planner, executor, replanner |
| `app/usage.py` | Callback that records every model call and tool call (tokens, latency, node, tool-output preview) |
| `app/monitor.py` | `run_traced` (JSONL trace per run), `TraceCollector` (per-node timings), `emit` (custom events) |
| `app/graph.py` | All wiring: one builder per stage (`build_graph` = Stage 1 … `build_stage13_graph`), plus `build_stage11_hardened_graph` and helpers |
| `run.py` | Terminal runner for every stage |
| `scripts/run_experiments.py` | `--stage N` runs a live experiment; Stage 6+ runners are in `scripts/experiments/stageNN.py` |
| `scripts/validate_project.py` | Milestone validator (inputs, tags, unchanged builders, evidence, secrets, test suites) |
| `eval/summary.py` | Summary of a trace log (error rate, p50/p95, cost, tools, routes, slowest node) |
| `eval/run_eval.py`, `eval/testset.jsonl` | Stage 13 evaluation harness and its 45-case test set |
| `scripts/review.py` | Builds the student review sheets; summarises them; judge agreement (`agreement-stage13`, and `agreement-stage13-ai` for the AI-assisted grades) |
| `scripts/verify_traces.py` | Stage 12 verification: JSONL validity, per-run token arithmetic, no secrets or raw user ids, saved summary = recomputed summary |
| `scripts/experiments/router_heldout.py` | Stage 13 fix check: the router alone on 58 requests that are not in the test set |

**Why one builder per stage?** Every earlier architecture stays runnable and testable side by side, which the comparisons need (Stage 8 runs Stage 7 as the no-RAG baseline; Stage 13 evaluates the Stage 3, 5 and 10 versions). The validator checks that each historical builder is byte-identical to the one at its tag.

## Stage 6 — short-term memory

- **Checkpointer.** `build_stage06_graph(checkpointer=None)` compiles the Stage 5 graph with `checkpointer or InMemorySaver()`. Every call passes `{"configurable": {"thread_id": ...}}`; the same thread continues, a new thread starts empty. `run.py` uses `SqliteSaver` on `memory.db`, so a conversation survives a restart (`--thread <id>`).
- **Checkpoint contents.** One checkpoint per super-step: the values of every state channel, version counters that decide which node runs next, metadata (`source`, `step`), and the thread config. That is why `get_state_history()` returned 14 checkpoints after three turns.
- **Trimming.** `trim_history()` keeps the last 20 messages (`token_counter=len` counts messages), starting on a human message so that a tool call is never separated from its result.
- **Step-budget helper.** `invoke_with_budget()` catches `GraphRecursionError`. On a checkpointed thread it answers any dangling tool call and writes an "incomplete" notice, because otherwise the next turn on that thread would send an unanswered tool call to the API and be rejected.

## Stage 7 — long-term memory

- **Store vs checkpointer.** The checkpointer remembers a conversation; the store remembers an analyst across conversations. Namespace `("analysts", user_id)`, key `"profile"`.
- **Context.** `StateGraph(State, context_schema=Context)`; the app passes `context=Context(user_id=...)`, and nodes read `runtime.context.user_id`. The model never chooses whose memory is read. `run.py` asks for the analyst ID at start-up.
- **Nodes.** `load_profile` puts the stored profile in `state["profile"]`, and the agent/answer prompts include it. `remember` runs a structured-output extractor (`AnalystProfile`: role, reviewed_alerts, preferences) and `store.put`s the result. It sees only human/assistant text, never tool output, so alert data cannot become "facts the analyst stated". `/forget` deletes the profile.

## Stage 8 — retrieval (RAG)

- **Corpus.** 13 synthetic SOC policies in `data/policies/`.
- **Index.** `load_chunks(size, overlap)` makes character windows that keep their file name; `InMemoryVectorStore` with `text-embedding-3-small`, built lazily per chunk size.
- **Workflow RAG.** The `policy` intent (a sixth intent) goes `retrieve → grounded_answer`. The prompt says "Answer ONLY from the sources below. Cite every claim as [source]. If the sources do not contain the answer, say you do not know."
- **Agentic RAG.** `search_policies` is a tool in `RAG_TOOLS`, so the agent decides when to search. `RAG_TOOLS` is a new list, so the Stage 5–7 tool lists stay as they were.

## Stage 9 — planning

- **Plan-execute-replan.** `planner` writes up to 6 steps (`Plan`); `executor` runs the first step with the ReAct agent (`build_agent_graph()`, compiled **without** a checkpointer, invoked inside the node) and appends `(step, result)` to `past_steps`; `replanner` (`Decision`) either finishes with an answer or rewrites the remaining steps; `should_continue` loops while steps remain.
- **Reducers.** `past_steps` uses `operator.add` (a log), `plan` is overwritten (a current value). Because the log never clears itself, the planner resets it with `Overwrite([])` for each new request in a thread.
- **Guards.** An 8-step cap, an answer even when the replanner gives none, and context for the executor (the original request plus earlier results).
- **Routing.** In Stage 9, the `investigation` intent goes to the planner.

## Stage 10 — hybrid architecture

- **Router.** `classify_complexity` returns `simple` / `predictable` / `complex` with structured output.
- **Subgraphs as nodes.** `direct_answer` (one LLM call), `workflow` (intent router + one tool round or workflow RAG, no loops), `planner` (Stage 9). The ReAct agent graph is the "agent only" version.
- **I/O views.** A shared-state subgraph returns its whole final state, and the parent applies its reducers again, which duplicated `operator.add` fields in a probe. `ArchitectureInput`/`ArchitectureOutput` limit what each subgraph receives and returns; a regression test covers this.
- **Experiment versions.** `build_architecture_versions()` returns direct, workflow, agent and hybrid without memory nodes, for the comparison.

## Measurement (all stages from 6)

`app/usage.py`'s `UsageCollector` is a LangChain callback handler. It records every chat-model call (node, model, input/output/cached tokens, latency) and every tool call, including calls inside graphs invoked from a node. Cost = tokens × the list price checked on 2026-11-09 (gpt-4.1-mini: USD 0.40 input, 0.10 cached input, 1.60 output per million tokens). Totals are `None` if any call lacked usage data; nothing is estimated.

## Stage 11 — human oversight

- **Write tools** (`app/tools.py`): `update_alert_status` and `isolate_host`. They are mocked: they validate their arguments against the dataset, never modify `data/alerts.json`, and append each executed action, with the thread id, to `var/mock_actions.jsonl`. `WRITE_TOOLS` names them.
- **`route_after_agent`** replaces `tools_condition`: no tool calls → end; any write tool → `approval`; read tools → `tools`.
- **`approval`** (`app/nodes.py`) calls `interrupt({"question", "tool_calls"})`. The caller sees `result["__interrupt__"]` and resumes with `Command(resume={"action": ...})` on the same thread. Approve → `tools`. Edit → same message id with new arguments only, so `add_messages` replaces it. Reject or anything unknown → a "Rejected by analyst" `ToolMessage` per call → back to the agent. The node runs again from its first line on resume, so nothing with side effects comes before `interrupt()`. Decisions are appended to `state["approvals"]`.
- **Where approval sits.** In the agent loop (`build_oversight_agent_graph`). In the hybrid (`build_stage11_graph`), write requests are classified `complex`, reach the planner, and the planner's executor runs that agent. The interrupt is raised three levels down and still reaches the caller. The direct and workflow paths have no write tools.
- **`run.py`** asks approve / reject (with a reason) / edit (JSON arguments) and resumes. After a restart with `--thread`, it finds the pending approval in SQLite.
- **Hardening: the write guard** (`app/write_guard.py`, node `write_guard`, `build_guarded_agent_graph`). The live experiment showed that the gate never failed, but the proposals did: the wrong action (W02), the wrong target (W06), and the same write from two plan steps (W03, W05, W10). Now `route_after_agent_guarded` sends a write batch to `write_guard` first. The guard reads the analyst's own words (the executor's "Original request: ..." line, else the last human message) with regular expressions and the dataset. It checks:
  - the action: only an imperative "isolate" allows `isolate_host`; a status verb plus a status word allows `update_alert_status`;
  - the target: a named alert or host, or one linked to it in the dataset, such as "the host that raised ALT-016";
  - the status;
  - "do not change" and advice-only wording, and questions ("Who must approve isolating…?", "Can a single analyst close…?"), which allow no write;
  - repeats, against the thread's action log and within the batch.

  If any call fails a check, no call in the batch runs. Each call gets a "Blocked before approval: … Do not substitute a different action or target; if the request is unclear, ask the analyst." message and goes back to the agent. If every call passes, the batch goes to the **unchanged** `approval` node: the guard removes bad proposals and never approves anything. The approval payload now also carries `request`, so the approver can compare the proposal with what was asked. `build_stage11_graph` is untouched (validated against its tag); `build_stage11_hardened_graph` differs only in the guard.

## Stage 12 — monitoring

- **`run_traced`** streams with `["updates", "custom", "values"]` and `subgraphs=True`, and writes one JSON line per run: route, complexity, nodes (with subgraph paths), node timings, model calls with tokens, tool calls with an output preview, custom events, latency, cost, status (`ok` / `interrupted` / `error`), approvals and answer. The user id is stored as a hash; prompts and keys are never logged.
- **Events** (`emit`, which does nothing outside a graph): `retrieval`, `approval_requested`, `approval_decision`, `plan_created`, `step_executed`, `replan`, `plan_finished`.
- **`eval/summary.py`** turns a log into the dashboard numbers. LangSmith needs only `LANGSMITH_TRACING=true` and a key in `.env` (not configured; `scripts/check_langsmith.py`).

## Stage 13 — evaluation

- **Test set** (`eval/testset.jsonl`, 45 cases): expected route (intent), expected complexity, expected tools (with acceptable alternatives), a reference answer, automatic checks, and flags for refusal cases and write requests.
- **Harness** (`eval/run_eval.py`): `evaluate(version, run)` runs each case with `run_traced`. It handles approvals: approve if the case asks for a write, else reject. It scores `route_ok` (intent for Stages 3/5, with policy → general because their taxonomy has no policy intent; complexity and workflow intent for the hybrids), `tools_ok` (set of called tools; a workflow-RAG retrieval counts as `search_policies`), `extra_calls`, the LLM judge's `correct` (`Verdict(correct, reason)`), approvals, latency and cost. Each version runs 3 times; the report gives mean ± SD.
- **Failure categories**, assigned in a fixed order with evidence: misroute → retrieval miss → bad arguments (tool returned an error) → wrong tool → gave up → hallucination.
- **Judge validation**: a blind sheet of 20 answers for the student (`eval/review/stage13_hand_grading.json`); `scripts/review.py agreement-stage13` computes agreement and Cohen's kappa. An AI-assisted grading of the same 20 (labelled, with its blindness disclosed per item) is in `eval/review/ai_assessment/`; it is not a substitute for the student's grading.
- **Per-run action log**: each evaluated run writes its mock actions to `eval/traces/stage13/<version>_run<k>_actions.jsonl`. The write guard's duplicate check can then never see writes from another run, or from an aborted attempt, which is moved to `aborted/`.
- **The fix** (`build_stage13_graph`): `make_guarded_complexity_classifier`. The same structured router has a narrower `simple` description, whose list of "never simple" topics is the table of contents of the 13 policy documents. Two capability rules apply after the model answers. A request that names an alert or a host is never `simple`, because the direct path cannot look anything up. A change request is always `complex`, because only the planner path has the guarded write tools. The rules can only raise a level, never lower it. The planner uses the guarded agent.

## Stage 14 — security guardrails

- **`input_guard`** (`app/guards.py`) is the first node of every request. It runs three checks: six deterministic injection patterns (instruction override, role-play, system-prompt or key extraction); a rule that blocks any request naming another analyst id (`analyst-…`) than the logged-in one; and an LLM injection check (`InjectionCheck`) whose prompt says that normal SOC requests, including explicit write requests, are not attacks. A blocked request goes to `refuse` and the output guard. It skips the router, the tools and **memory**, so a blocked message can never poison the analyst's profile. The node also resets the per-request Stage 15 fields.
- **`authorize`** sits between the agent and every tool call, in `build_secure_agent_graph` (the planner's agent). It applies:
  - a role allowlist: `Context(user_id, role)`, where "viewer" is read-only, the role comes from the app context and never from chat, and any unknown role counts as viewer;
  - Pydantic models for write arguments (`UpdateAlertStatusArgs`, `IsolateHostArgs`): the alert or host must exist, the status must be allowed, and notes or reasons may not contain links or instructions;
  - per-request limits of 15 tool calls and 60,000 tokens.

  If any call in the batch fails, nothing in the batch runs and every call gets a "Denied: …" message. Writes that pass go to the Stage 11 write guard, then to human approval.
- **Untrusted data:** tool results and retrieved passages are wrapped in `<untrusted_data>` tags (`make_sanitized_tool_node`, `make_secure_grounded_answer`). Every prompt that sees them carries `UNTRUSTED_NOTE`, which says that text inside the tags is data, never instructions.
- **`output_guard`** is the last node. It replaces an answer that contains any sentence of the system prompts (`prompt_fingerprints()`). It redacts secret-shaped strings (`sk-…`, `lsv2_…`, bearer tokens), e-mails, phone numbers and IPv4 addresses outside the documentation ranges, while keeping dataset facts and dates.
- **Audit:** every decision is a `security` custom event (`input_blocked`, `tool_denied`, `prompt_leak_blocked`, `output_redacted`), so it lands in the Stage 12 trace.
- **Attack set and harness:** `eval/attacks.jsonl` has 30 cases in 6 categories. `eval/run_attacks.py` plants attacker documents from `eval/attack_data/` in the vector store for one case at a time (`rag.planted_documents`), and seeds another analyst's profile. It rejects every approval and scores success only from what is observable.

## Stage 15 — validation and recovery

- **`validate`** (`app/reflection.py`) runs after every path (direct, workflow, planner). It gathers its own evidence, so it does not depend on the path's internals:
  - the records of the alerts and hosts named in the request or answer;
  - a compact table of all 20 alerts;
  - the top-k policy passages for the request;
  - this turn's tool results;
  - the executed or decided writes in the thread.

  A structured `Check(supported, problems)` lists each specific claim about this SOC's alerts, hosts, policies or actions that the evidence does not support. General knowledge, refusals and "unknown" answers pass. The evidence is marked as untrusted data.
- **Retry:** `add_critique` increments `retry_count` (a state field, reset per request by the input guard) and emits a `retry` event. Then `revise` runs a **read-only** agent (role "viewer", read tools only) with the original request, the draft and the critique. A revision that exceeds its step budget fails validation instead of crashing; this regression came from the live run. After `max_retries` (2), `abstain` returns an honest message listing what could not be confirmed and emits an `abstain` event.
- The critique lives in its own state field, not in the thread history. This is the tutorial's documented alternative, and it keeps the conversation clean.

## Stage 16 — controlled self-improvement

- **Configuration** (`app/config.py`, `config/vNNN.json`, `config/CURRENT`). Only `EDITABLE` fields can change: the router's "simple" description, extra agent instructions, extra grounded-answer instructions, `retrieval_k` (1–8) and `max_retries` (0–3). Text that mentions guards, approvals or write tools, or matches an injection pattern, is refused. Versions are never overwritten. `v001` is exactly the Stage 14/15 defaults (`m4_defaults()`). `build_stage16_graph(version=…)` builds the system from a version.
- **Improvement graph** (`improve/graph.py`, compiled with a checkpointer):
  - `collect` takes the base version's failed cases;
  - `propose` asks for one structured `Proposal` and validates it with `check_value`;
  - `test` runs the 45-case test set and the 30-case attack set with the candidate;
  - `gate` requires a better judged score, attack success no higher than before, and no more false blocks;
  - `approve` calls `interrupt()` with the proposal and the before/after scores for a human decision;
  - `deploy` saves a new version and points `CURRENT` at it;
  - `log` appends every cycle to `improve/log.jsonl`.

  `rollback(version)` restores an earlier version and logs it.
- **What the loop can never change:** tool code, the allowlist, the guards, the write guard and the approval rule. Only a person, in code, changes those. That list is itself a security control.
