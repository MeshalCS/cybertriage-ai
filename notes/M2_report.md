# M2 Report: Memory, Knowledge and Planning (Stages 6–10)

**Project:** CyberTriage AI, a LangGraph alert-investigation agent over synthetic SOC data
**Milestone:** M2, tutorial Stages 6–10 (due Fri 30 Oct 2026; this work is dated 9 Nov 2026)
**Model for all live runs:** OpenAI `gpt-4.1-mini` (temperature 0), embeddings `text-embedding-3-small`; one run per experiment
**Status:** technical work complete. The human-judged fields hold the AI-assisted assessment of §6a, which the student reviewed and confirmed on 15 December 2026 (method recorded per item). The reflections are AI-assisted and evidence-based.

## 1. What M2 adds

M1 ended with a routed ReAct agent (Stage 5) that forgets every turn, cannot see the SOC's policies, wanders on long requests, and uses the same architecture for every request. M2 fixes these one at a time, measuring the limitation before each change:

| Stage | Limitation measured first | Change | Key LangGraph mechanism |
|---|---|---|---|
| 6 | A second invoke forgets the first | Checkpointer + threads, SQLite persistence, history trimming | `InMemorySaver`, `SqliteSaver`, `thread_id`, `get_state_history`, `trim_messages` |
| 7 | A new thread forgets the analyst | Per-analyst profile in a long-term store, chosen by runtime context | `InMemoryStore`/`SqliteStore`, `context_schema`, `Runtime` |
| 8 | Policy answers are uncited general knowledge | 13-document policy corpus, workflow RAG and agentic RAG | `InMemoryVectorStore`, `OpenAIEmbeddings`, retrieval node and tool |
| 9 | Long requests lose parts | Plan → execute → replan for `investigation` requests | `plan` / `past_steps` (`operator.add`), compiled graph inside a node |
| 10 | One architecture for every request | Complexity router over direct, workflow and planner subgraphs | Subgraphs as nodes, conditional routing over architectures |

All earlier stage builders are unchanged (checked against their tags), so every comparison runs the real previous version. Architecture details: `notes/architecture_guide.md`. Measurement method: `notes/experiment_methodology.md`.

## 2. Results

### Stage 6 — short-term memory (`eval/results/stage06_live_20261109T085542Z.json`, USD 0.038)

| Condition (same 4-turn conversation) | Facts recalled at turns 3–4 |
|---|---:|
| No checkpointer | 0 of 4 |
| Checkpointer, same thread | 4 of 4 |
| Checkpointer, new thread per turn | 0 of 4 |

After three turns: 8 messages in the state, 14 checkpoints in `get_state_history`. Over 15 turns, the history-reading node's input grew to 9,637 tokens per turn untrimmed vs 6,256 trimmed (20 messages). But at turn 15 the trimmed agent no longer knew the analyst's name, and at turn 14 it wrongly said ALT-001 had never been discussed. With `SqliteSaver`, a second process recalled the name and alert from the first.

### Stage 7 — long-term memory (`stage07_live_20261109T090237Z.json`, USD 0.005)

Two analysts, two threads each: both recalled their own role and reviewed alerts in new threads, with **no** cross-analyst fact in any answer or stored profile. A false claim ("reviewed ALT-005") was stored and then replaced after the correction (stored list ALT-002, ALT-009, ALT-011). `/forget` removed the profile. The per-turn extractor accounted for 31% of all tokens.

### Stage 8 — RAG (`stage08_live_20261109T091714Z.json`, USD 0.058)

| Version (15 policy questions) | Correct file cited | Facts correct (auto) | "Don't know" on 3 unanswerable | Tokens / question |
|---|---:|---:|---:|---:|
| No RAG (Stage 7) | 0/15 | 1/15 | 0/3 | 913 |
| Workflow RAG | 13/15 | 13/15 | 2/3 | 1,251 |
| Agentic RAG | 14/15 | 14/15 | 3/3 | 2,124 |

Retrieval alone found the right file in the top 4 for 15/15 questions at chunk sizes 400, 800 and 1600; at 1600 the right file ranked lower (MRR 0.86) and the context doubled. All system-level misses were **routing** misses: policy questions classified as `general`. One answer, "VPN logs are retained for 180 days [script_execution_policy.md]", cites a retrieved file that does not support it (the file is about PowerShell logs), which is why groundedness is left to human review.

### Stage 9 — planning (`stage09_live_20261109T092658Z.json`, USD 0.074)

| Version (8 long requests) | All parts complete (auto) | Parts | Tool calls (repeats) | Tokens / request | Latency (s) |
|---|---:|---:|---:|---:|---:|
| ReAct loop | 4/8 | 19/25 | 32 (0) | 7,448 | 5.56 |
| Planner | 4/8 | 21/25 | 58 (11) | 16,301 | 16.36 |

The planner helped on L4 (4/4 vs 2/4) and L8 and was worse on L2. It used 2.2× the tokens and 2.9× the latency. Three runs collapsed to a single step, and in the saved trace (`notes/stage09_plan_trace.md`) the replanner accepted an answer that dropped the related alert.

### Stage 10 — four architectures, same 30 requests (`stage10_live_20261109T094240Z.json`, USD 0.110)

| Version | Task success (auto) | Simple / Predictable / Complex | Tokens / request | Latency (s) | Cost per 1,000 requests (USD) |
|---|---:|---|---:|---:|---:|
| Direct LLM | 37% | 10 / 1 / 0 | 229 | 1.73 | 0.26 |
| Workflow only | 87% | 10 / 10 / 6 | 1,298 | 3.18 | 0.73 |
| Agent only | 90% | 9 / 10 / 8 | 2,414 | 2.72 | 0.98 |
| Hybrid | 93% | 10 / 10 / 8 | 3,429 | 6.44 | 1.69 |

![Task success vs cost](figures/stage10_success_vs_cost.svg)

The hybrid routed 29/30 requests to the intended architecture. Its routing made simple requests cheap (438 tokens vs 1,160 for the agent), but sending complex requests to the planner cost 8,528 tokens and 12.9 s vs the agent's 4,811 tokens and 4.1 s, for the same 8/10 complex success. On this set the **agent-only system gives the best reliability for the cost**, and the workflow is the cheapest acceptable option. The difference in success between agent and hybrid is one or two requests from one run, within the known error of the automatic check: three rows are flagged as false negatives or false positives in `notes/stage10.md`.

## 3. Cross-cutting findings

1. **Routing is now the main error source.** Stage 8's misses and Stage 10's single failure mode were classification decisions, not retrieval or tool errors.
2. **More architecture is not automatically better.** On the 30 Stage 10 requests the hybrid cost more than the plain loop without a clear quality gain. On the 8 long Stage 9 requests the AI-assisted assessment (§6a) found a gain for the planner (6/8 vs 4/8 complete) that the automatic check missed, at 2.2× the tokens. These are mixed results, reported as measured.
3. **Missing tools produce confident wrong negatives.** With no category filter, every loop-based version missed critical alerts in C05 and C09 and then said no such alert existed.
4. **Automatic checks need human review.** Citations can be present but unsupported (Stage 8), and substring checks produced at least one false positive and two false negatives (Stage 10).

## 4. Engineering notes

- The deterministic suite has 96 tests (29 from M1 + 67 new), all passing; 4 more opt-in live tests (the tutorial's retrieval and router tests against the real model) passed once (`eval/results/live_tests_M2_*.txt`). Every stage tag's own suite also passes when checked out on its own (`scripts/validate_project.py --historical`).
- Three LangGraph details found by probes and covered by tests: shared-state subgraphs duplicate `operator.add` fields (fixed with I/O views); `past_steps` accumulates across requests in a thread (reset with `Overwrite`); a step-budget stop can leave an unanswered tool call in a saved thread (closed by `invoke_with_budget`).
- One new dependency, `numpy==2.2.6`: the tutorial's `InMemoryVectorStore` needs it.
- Total measured API cost for M2: USD 0.286 (`eval/results/cost_ledger.json`).

## 5. Limitations

Single runs on small, self-authored sets; synthetic data; automatic scoring with known errors; human-judged fields pending (an AI-assisted assessment exists but is not a human judgement); class labels and policy questions written by the system's author. Stage 13 (M3) adds repeated runs, an LLM judge checked against a 20-item blind grading sheet, and a failure analysis.

## 6a. AI-assisted assessment of the human-judged fields

**Not a human judgement.** Claude Code read every answer against `data/alerts.json` and `data/policies/` and recorded a verdict and a reason per item in `eval/review/ai_assessment/stage08_groundedness_ai.json`, `stage09_plan_completion_ai.json` and `stage10_task_success_ai.json`. It marked uncertain items as such. On 15 December 2026 the student reviewed these AI-assisted suggestions and confirmed all of them; the sheets in `eval/review/` record each value as a confirmed AI suggestion (`review_method`), not as an independent judgement.

| Field | Version | Automatic | AI-assisted |
|---|---|---:|---:|
| S8 groundedness | Workflow RAG | 13/15 cited | 13/15 questions, 2/3 probes (N3 VPN answer ungrounded) |
| | Agentic RAG | 14/15 cited | 14/15 questions, 3/3 probes (1 uncertain) |
| S9 plan completion | ReAct loop / Planner | 4/8 / 4/8 | 4/8 / 6/8 |
| S10 task success | Direct / Workflow / Agent / Hybrid | 11 / 26 / 27 / 28 of 30 | 10 / 26 / 27 / 28 of 30 |

Disagreements with the automatic check: S9 planner L2 (the check looked for "prohibited" and missed "prohibits") and planner L8 (the check failed "alert facts"; the AI assessment counts it complete, uncertain, because the '11 failures' count is not stated); S10 direct P09 (false positive), agent S02 (false negative), agent C03 (passed automatically, failed by the AI assessment, uncertain). The Stage 10 ranking does not change.

## 6. AI assistance

Claude Code (Anthropic, Claude Opus 5.5) implemented the M2 code, tests, experiments and documents under the student's direction; see `notes/ai_usage_disclosure.md`. The student reviews the results, fills the human-judged fields, and confirms or rewrites the reflections.

## References

- Course tutorial, Stages 6–10: `tutorial/index.html` (https://github.com/aniskoubaa/agentic_workflow_tutorial)
- Course project plan and grading: https://github.com/aniskoubaa/mai580_agentic_ai/blob/main/project/project_plan.md
- LangGraph persistence, memory, subgraphs, and workflows-and-agents documentation: https://docs.langchain.com/oss/python/langgraph/overview
- OpenAI API pricing (checked 2026-11-09): https://developers.openai.com/api/docs/pricing
