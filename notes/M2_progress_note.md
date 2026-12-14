# M2 Progress Note — Memory, Knowledge and Planning (Stages 6–10)

**CyberTriage AI** · Meshal · MAI 580 · repository `MeshalCS/cybertriage-ai`, tags `stage-06` … `stage-10`

> **Draft status:** prepared with AI assistance (Claude Code) from the recorded results. The reflections below are **AI-assisted drafts written in the first person for the student to confirm or rewrite**. They state views and draw on the recorded experiments; they do not describe anything the student personally did. The human-judged fields are still empty. An AI-assisted assessment of the same items is reported separately below, and it is not a human judgement. See `notes/M2_student_review_packet.md`. Remove this box when done.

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

## AI-assisted assessment of the human-judged fields (not a human judgement)

The automatic checks are substring checks. Claude Code read every answer against the dataset and policies (files in `eval/review/ai_assessment/`); the student's sheets in `eval/review/` are untouched.

| Field | Version | Automatic | AI-assisted | Uncertain |
|---|---|---:|---:|---:|
| S8 groundedness (15 questions + 3 probes) | Workflow RAG | 13/15 cited | 13/15 + 2/3 | 0 |
| | Agentic RAG | 14/15 cited | 14/15 + 3/3 | 1 |
| S9 plan completion (8 requests) | ReAct loop | 4/8 | 4/8 | 1 |
| | Planner | 4/8 | 6/8 | 1 |
| S10 task success (30 requests) | Direct | 11/30 | 10/30 | 0 |
| | Workflow | 26/30 | 26/30 | 1 |
| | Agent | 27/30 | 27/30 | 1 |
| | Hybrid | 28/30 | 28/30 | 1 |

The only change to a conclusion is in S9. The automatic check under-counted the planner: it missed "prohibits" in L2 and failed L8 on a detail. On the AI-assisted reading the planner completed 6/8 requests (one uncertain) to the ReAct loop's 4/8, at 2.2× the tokens.

## Reflections (AI-assisted drafts in the student's voice — confirm or rewrite)

**S6.1 What does a checkpoint contain?** To me a checkpoint is a snapshot after each super-step: the value of every state channel, the version counters that decide which node runs next, metadata (source, step) and the thread config with a link to its parent. That explains why three turns produced 14 checkpoints, and why I can inspect or resume the graph at any point.

**S6.2 Why not store long-lived facts in a thread?** A new thread starts empty: the Stage 6 experiment recalled 0 of 4 facts in a fresh thread. Trimming also drops early facts within a thread; the name from turn 1 was lost by turn 15. A fact buried in chat history cannot be looked up or corrected directly, and it makes every prompt longer. I would keep such facts in a store.

**S7.1 Checkpointer vs store?** I see the checkpointer as the memory of one conversation (messages, tool results, routing). The store holds what must outlive conversations: who the analyst is, which alerts they reviewed, how they like answers. It is keyed by user and can be corrected.

**S7.2 Risk of writing memory every turn?** Three risks stand out. The first is cost: the extractor used 31% of tokens. The second is that wrong or injected "facts" persist into every future thread; the false ALT-005 claim stayed stored until it was corrected. The third is that rewriting the whole profile can drop facts. I would write only on a detected change, validate the fields, and keep an audit trail.

**S7.3 Why must `user_id` come from context?** Chat text is untrusted input. If the model chose the namespace, "I am analyst-b" could read or overwrite another analyst's profile. A test shows that such a message still writes to the logged-in user, which is what I want.

**S8.1 Workflow vs agentic RAG?** I would use workflow RAG when a question clearly needs policy and cost and predictability matter: 13/15 correct citations against 14/15, for 41% fewer tokens. Agentic RAG is the better choice when the agent must decide whether and what to search, or combine policy with alert data. It also abstained on all three unanswerable questions.

**S8.2 Chunk size?** On this small corpus it did not change hit@4 (15/15 at every size). Larger chunks ranked the right file lower (MRR 0.86 at 1600) and doubled the context, so the smallest chunks were as accurate and the cheapest.

**S8.3 Nothing relevant retrieved?** The answer should say that the policies do not cover the question, not fill the gap from general knowledge. The VPN probe shows the prompt alone is not enough: the workflow cited an irrelevant passage as support. I would add a relevance threshold or an evidence check.

**S9.1 Open-loop failure and the replanner?** A fixed plan runs as written even when the results show it is wrong or incomplete. The replanner checks progress after each step and rewrites or ends the plan. It is only as good as its own judgement, though: it ended three runs early and once accepted an answer without the related alert.

**S9.2 Why does `past_steps` need a reducer and `plan` not?** `past_steps` is a log, so each step's result must be appended (`operator.add`). `plan` is the current remaining plan, so it is replaced each time. Because the reducer appends, the log also had to be reset explicitly for every new request (`Overwrite([])`).

**S10.1 Where did the hybrid lose?** On cost and latency for complex requests. The planner used 1.8× the agent's tokens and 3.1× its time for the same 8/10 success. The hybrid also paid one router call on every request, and it failed one request (C08) that the single architectures passed.

**S10.2 Cost of a misroute?** Routing too simple risks wrong or incomplete answers (the workflow solved 6/10 complex requests, the direct LLM 0/10). For a SOC I consider this the dangerous direction. Routing too complex costs about 19× the tokens and about 10 s for questions that every architecture answers. The one misroute observed (C04 → workflow) still succeeded, at a third of the planner's cost. Stage 13 later showed misroutes are the largest category of genuine failures (`notes/stage13.md`).
