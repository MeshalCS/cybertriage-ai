# CyberTriage AI — Architecture Guide (Stages 1–10)

A map of the code for the defence. Each entry says what a component does, where it is, and why it is built that way. Stage 11–13 entries are added with M3.

## How the code is organised

| File | Contents |
|---|---|
| `app/state.py` | The one `State` class (fields are only ever added), the `Context(user_id)` runtime context, and two subgraph I/O views |
| `app/llm.py` | `get_model()`: the chat model, created once, temperature 0 |
| `app/tools.py` | Five read-only tools over the synthetic alert dataset (M1) |
| `app/nodes.py` | Node functions and node factories, with the Stage 6+ code appended after the unchanged M1 code |
| `app/rag.py` | Policy chunking, vector store, `retrieve_docs`, `search_policies` |
| `app/planning.py` | Planner, executor, replanner |
| `app/usage.py` | Callback that records every model call and tool call (tokens, latency, node) |
| `app/graph.py` | All wiring: one builder per stage (`build_graph` = Stage 1 … `build_stage10_graph`), plus helpers |
| `run.py` | Terminal runner for every stage |
| `scripts/run_experiments.py` | `--stage N` runs a live experiment; Stage 6+ runners are in `scripts/experiments/stageNN.py` |
| `scripts/validate_project.py` | Milestone validator (inputs, tags, unchanged builders, evidence, secrets, test suites) |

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
