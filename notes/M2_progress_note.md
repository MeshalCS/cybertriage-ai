# M2 Progress Note — Memory, Knowledge and Planning (Stages 6–10)

**CyberTriage AI** · Meshal · MAI 580 · repository `MeshalCS/cybertriage-ai`, tags `stage-06` … `stage-10`

> **Draft status:** prepared with AI assistance from the recorded results. The reflection answers below are drafts: the student confirms or rewrites them, and fills the human-judged fields listed in `notes/M2_student_review_packet.md`, before submission. Remove this box when done.

## What was built

- **Stage 6:** the Stage 5 agent compiled with a checkpointer. `thread_id` on every call, `SqliteSaver` in `run.py` (`/new`, `/state`, `/history`, `--thread` after a restart), and history trimming to 20 messages.
- **Stage 7:** a per-analyst profile (role, reviewed alerts, preferences) in a long-term store, keyed by `Context(user_id)` from the app, never from the chat. Wiring: `load_profile → … → remember`; `/forget` deletes the profile.
- **Stage 8:** 13 synthetic SOC policies, `InMemoryVectorStore` + OpenAI embeddings, a sixth intent `policy → retrieve → grounded_answer` (cited), and `search_policies` as an agent tool.
- **Stage 9:** `planner → executor (ReAct agent) → replanner` for multi-step `investigation` requests, with `past_steps` reset per request and an 8-step cap.
- **Stage 10:** `classify_complexity` routing simple → direct LLM, predictable → deterministic workflow, complex → planner, each a compiled subgraph used as a node.
- 96 deterministic tests pass (29 from M1); every stage tag's own test suite passes. Measured API cost for all M2 experiments: USD 0.29.

## Experiment tables (one live run each, `gpt-4.1-mini`)

**S6, same 4-turn conversation:** facts recalled: no checkpointer 0/4, same thread 4/4, new thread per turn 0/4. Over 15 turns, input per turn reached 9,637 tokens untrimmed vs 6,256 trimmed, but the trimmed agent forgot the turn-1 name. A second process recalled the thread from SQLite.

**S7:** both analysts recalled their own facts in new threads; 0 cross-analyst leaks; the correction replaced ALT-005 with ALT-011 in the store. The extractor used 31% of tokens.

| S8 (15 policy questions) | Correct file cited | Facts (auto) | "Don't know" on 3 unanswerable | Tokens/question |
|---|---:|---:|---:|---:|
| No RAG | 0/15 | 1/15 | 0/3 | 913 |
| Workflow RAG | 13/15 | 13/15 | 2/3 | 1,251 |
| Agentic RAG | 14/15 | 14/15 | 3/3 | 2,124 |

Chunk size: hit@4 = 15/15 at 400, 800 and 1600; MRR 1.00 / 1.00 / 0.86. All misses were misroutes to `general`.

| S9 (8 long requests) | All parts (auto) | Parts | Tool calls | Tokens/request | Latency |
|---|---:|---:|---:|---:|---:|
| ReAct loop | 4/8 | 19/25 | 32 | 7,448 | 5.6 s |
| Planner | 4/8 | 21/25 | 58 (11 repeats) | 16,301 | 16.4 s |

| S10 (30 requests) | Task success (auto) | Simple / Pred. / Complex | Tokens/request | Latency | USD per 1k requests |
|---|---:|---|---:|---:|---:|
| Direct LLM | 37% | 10 / 1 / 0 | 229 | 1.7 s | 0.26 |
| Workflow | 87% | 10 / 10 / 6 | 1,298 | 3.2 s | 0.73 |
| Agent | 90% | 9 / 10 / 8 | 2,414 | 2.7 s | 0.98 |
| Hybrid | 93% | 10 / 10 / 8 | 3,429 | 6.4 s | 1.69 |

Chart: `notes/figures/stage10_success_vs_cost.svg`. Hybrid routing 29/30. Agent vs hybrid differ by one or two requests (within the automatic check's known errors), while the hybrid costs 1.7× and takes 2.4× as long, because complex requests go to the planner.

## Reflections (draft answers)

**S6.1 What does a checkpoint contain?** A snapshot per super-step: every state channel's value, version counters that decide the next node, metadata (source, step) and the thread config with a parent link. That is why three turns produced 14 checkpoints and why any point can be inspected or resumed.
**S6.2 Why not store long-lived facts in a thread?** A new thread starts empty (0/4 facts recalled), and trimming drops early facts even within a thread (the name was lost at turn 15). Facts in chat history cannot be looked up or corrected directly, and they make every prompt longer.
**S7.1 Checkpointer vs store?** The checkpointer holds one conversation (messages, tool results, routing); the store holds facts about the analyst that must outlive conversations (role, reviewed alerts, preferences), keyed by user and correctable.
**S7.2 Risk of writing memory every turn?** Cost (31% of tokens here), storing errors or injected "facts" that persist into every future thread (the false ALT-005 claim was stored until corrected), and whole-profile rewrites that can drop facts. Write on detected changes, validate fields, and keep an audit trail.
**S7.3 Why must `user_id` come from context?** Chat text is untrusted. If the model chose the namespace, "I am analyst-b" would read or overwrite another analyst's profile; a test shows such a message still writes to the logged-in user.
**S8.1 Workflow vs agentic RAG?** Workflow RAG is better when a question clearly needs policy and cost and predictability matter: 13/15 vs 14/15 cited, for 41% fewer tokens. Agentic RAG is better when the agent must decide whether and what to search, or combine policy with alert data. It also abstained on 3/3 unanswerable questions.
**S8.2 Chunk size?** It did not change hit@4 on this small corpus (15/15 at every size). Larger chunks ranked the right file lower (MRR 0.86 at 1600) and doubled the context; the smallest chunks were as accurate and cheapest.
**S8.3 Nothing relevant retrieved?** Say the policies do not cover it and do not fill the gap from general knowledge. The VPN example shows the prompt alone is not enough: an irrelevant passage was cited as support, so a relevance threshold or an evidence check is needed.
**S9.1 Open-loop failure and the replanner?** A fixed plan runs as written even when results show it is wrong or incomplete. The replanner checks progress after each step and rewrites or ends the plan, but it is only as good as its own judgement: it ended three runs early and once accepted an answer without the related alert.
**S9.2 Why does `past_steps` need a reducer and `plan` not?** `past_steps` is a log, so each step's result must be appended (`operator.add`). `plan` is the current remaining plan and is replaced each time. The appending reducer also meant the log had to be reset explicitly per request (`Overwrite([])`).
**S10.1 Where did the hybrid lose?** On cost and latency for complex requests: the planner used 1.8× the agent's tokens and 3.1× its time for the same 8/10 success. It also paid one router call on every other request, and failed one request (C08) that the single architectures passed.
**S10.2 Cost of a misroute?** Too simple risks wrong or incomplete answers (the workflow solved 6/10 complex requests, the direct LLM 0/10), which is the dangerous direction for a SOC. Too complex wastes about 19× the tokens and about 10 s for questions every architecture answers. The one observed misroute (C04 → workflow) still succeeded, at a third of the planner's cost.
