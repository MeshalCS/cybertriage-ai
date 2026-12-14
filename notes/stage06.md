# Stage 6: Short-Term Memory

## Limitation observed first

Stage 1–5 graphs forget the previous turn. In the M1 Stage 1 run the second, separate invoke answered "You haven't given me a name." (`eval/results/stage01_live_20261015T170449Z.json`). Stage 5 also forgets: every `invoke` starts from an empty state.

## Concept and implementation

A checkpointer saves the full graph state after every super-step, keyed by `thread_id`. Invoking again with the same thread continues from the saved state; a new thread starts empty.

- `build_stage06_graph(checkpointer=None)` in `app/graph.py` keeps the Stage 5 architecture (intent router → ReAct loop, general branch) and compiles it with `checkpointer or InMemorySaver()`. `persist=False` compiles without a checkpointer (the experiment baseline).
- History trimming: `trim_history()` in `app/nodes.py` calls `trim_messages(strategy="last", max_tokens=20, token_counter=len, start_on="human", include_system=True)` before the agent and general-answer calls. `token_counter=len` counts messages, not tokens (as the tutorial notes). Starting on a human message keeps every AI tool call next to its `ToolMessage`. If a single turn is longer than the cap, that whole turn is kept rather than sending a history that starts mid-exchange.
- The classifier still sees only the latest message. Follow-ups like "Which host was that alert raised on?" are resolved by the agent, which sees the trimmed history.
- `invoke_with_budget()` generalises the Stage 5 step budget. When the recursion limit stops a checkpointed thread right after the model requested a tool, the helper answers the dangling call ("Not executed: the step budget ran out.") and appends the incomplete-run notice. Without this, the saved thread would end with an unanswered tool call and the next turn on that thread would be rejected by the API. A probe confirmed that writing the update as the `agent` node leaves the thread idle (`next == ()`).
- `run.py --stage 6` (default for stage ≥ 6) uses `SqliteSaver` on `memory.db` (ignored by git), prints the thread id, and accepts `--thread <id>` to continue after a restart, `--in-memory` for RAM only, and the commands `/new`, `/state` (prints `graph.get_state(config).values`) and `/history` (prints `len(get_state_history(config))`).
- New measurement helper `app/usage.py`: a callback handler that records every chat-model call with the node that made it. It makes token totals complete, including the structured-output classifier that M1 could not count.

The Stage 1–5 builders and node functions are unchanged; new code is appended.

Diagrams: `diagrams/stage06.mmd` (compiled graph; the checkpointer is not drawn because it is a compile option, not a node) and `diagrams/stage06_memory_sequence.mmd` (two turns on one thread vs a new thread).

## Experiment

`python scripts/run_experiments.py --stage 6` → `eval/results/stage06_live_20261109T085542Z.json` (+ `.md`). Model `gpt-4.1-mini`, one run, 110 model calls, 122,787 tokens (54,784 of the 118,537 input tokens served from OpenAI's prompt cache), measured cost **USD 0.0378**. Recall checks are automatic substring checks on the answers.

**Same 4-turn conversation, three ways** (`eval/stage06_conversations.json`)

| Condition | Turn 3 "Which host was that alert raised on?" | Turn 4 "What is my name, which team am I on, and which alert ID did we just look at?" |
|---|---|---|
| No checkpointer | "Could you please provide the alert ID you are referring to?" — host not recalled | "I don't have any information about your name, team, or the alert ID…" — 0/3 facts |
| Checkpointer, same thread | "The alert ALT-002 was raised on the host with the hostname SYNTH-ID-001." (no new tool call) | "Your name is Sara, you work on the identity team, and we just looked at alert ID ALT-002." — 3/3 facts |
| Checkpointer, new thread per turn | Same clarification request as no checkpointer | 0/3 facts |

After three turns on one thread, `graph.get_state(config).values` held 8 messages (human, AI, human, AI tool call, tool result, AI, human, AI) plus `intent`, and `len(get_state_history(config))` was **14**: one checkpoint per super-step (4 for the greeting turn, 6 for the tool turn, 4 for the follow-up).

**15-turn conversation, input tokens of the history-reading nodes per turn**

| Turn | 1 | 3 | 5 | 7 | 9 | 11 | 13 | 15 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Untrimmed | 67 | 1,504 | 2,461 | 1,695 | 6,285 | 8,691 | 9,637 | 5,092 |
| Trimmed (20 messages) | 67 | 1,500 | 2,463 | 1,283 | 4,716 | 6,169 | 6,256 | 2,806 |
| History messages sent (untrimmed / trimmed) | 1 / 1 | 9 / 9 | 17 / 17 | 23 / 17 | 31 / 19 | 37 / 19 | 43 / 19 | 47 / 19 |

(All 15 turns are in the `.md` file.) Tool turns make two agent calls, so per-turn tokens alternate; the untrimmed history keeps growing (47 messages by turn 15), while the trimmed one stays at 17–19 messages. Trimming made no difference until turn 6, when the history first exceeded 20 messages.

Trimming has a cost that the token numbers do not show:
- Turn 15, "What is my name?": untrimmed → "You mentioned that your name is Sara."; trimmed → "I don't have access to personal information such as your name." The name from turn 1 had been trimmed away.
- Turn 14, "Summarize what we discussed about ALT-001": the trimmed agent replied "We have not discussed alert ALT-001 yet." This is false (ALT-001 was looked up in turn 2). Trimming can make the model misstate the conversation, not just forget it.

**Restart with `SqliteSaver`.** Two separate processes (pids 28699 and 28703) opened the same SQLite file and thread. Process 2 started with 4 saved messages and answered "Your name is Sara, and you are investigating alert ALT-002." (both facts recalled).

## Comparison with Stage 5

Stage 5 has no checkpointer, so it behaves like the "no checkpointer" row: every follow-up that depends on an earlier turn fails. Stage 6 keeps the same nodes and edges, so single-turn behaviour is unchanged; the extra cost of memory is the longer prompt (turn 4 here: 948 input tokens on the same thread vs 481 without memory).

## Test evidence

`tests/test_stage06.py` (10 tests, fake model, no API): recall within a thread, a new thread forgets, no checkpointer forgets, SQLite checkpoints survive a new connection and a new compiled graph, state and history after three turns, a follow-up sees the earlier `ToolMessage`, trimming caps the history (≤ 20 vs 29 untrimmed after 15 turns), trimmed history starts on a human turn with no orphan tool messages, the step-budget stop leaves a usable idle thread, and `/new` starts a fresh thread. `tests/test_experiments_m2.py` checks the experiment runner offline.

## Reflections (AI-assisted drafts for the student to confirm or rewrite)

1. **What exactly does a checkpoint contain?** One checkpoint is written per super-step. It stores the values of every state channel (here `messages`, `intent`, `model_usage`), channel version counters that tell LangGraph which nodes still have to run, and metadata (`source` = input/loop/update, `step`, parents), plus the thread's config (`thread_id`, `checkpoint_ns`, `checkpoint_id`) and a link to the parent checkpoint. `get_state()` exposes this as a snapshot with `values`, `next`, `config`, `metadata`, `created_at`, `parent_config`, `tasks` and `interrupts`. Because every step is kept, `get_state_history()` can replay or resume from any point, which Stage 11 relies on.
2. **Why is a thread the wrong place to store an analyst's long-lived facts (the tutorial's "completed courses")?** A thread is one conversation. The experiment shows a new thread recalls nothing, and trimming silently drops early facts even inside the same thread (turn 15 forgot the name). Facts stored only as chat text cannot be looked up or corrected directly, and they make every later prompt longer. Facts about the user belong in a store keyed by the user, which Stage 7 adds.

## Limitations

- One live run; recall checks are substring matches (an answer could mention a fact without asserting it).
- Message-count trimming ignores message size: one 8-alert tool result costs as much budget as a one-word reply.
- The classifier sees only the last message, so routing cannot use context (it still routed this conversation sensibly).
- `memory.db` grows without bound; there is no retention policy.
