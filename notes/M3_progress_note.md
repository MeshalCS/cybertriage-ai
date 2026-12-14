# M3 Progress Note — Oversight and Measurement (Stages 11–13)

**CyberTriage AI** · Meshal · MAI 580 · repository `MeshalCS/cybertriage-ai`, tags `stage-11` … `stage-13`

> **Draft status:** prepared with AI assistance (Claude Code) from the recorded results. The reflections are **AI-assisted drafts in the first person for the student to confirm or rewrite**; they state views and do not describe anything the student personally did. The 20-answer hand-grading sheet is still empty: the agreement figures below come from an AI-assisted grading, which is **not** the hand grading the tutorial asks for. See `notes/M3_student_review_packet.md`. Remove this box when done.

## What was built

- **Stage 11 — human oversight.** Two mocked write tools (`update_alert_status`, `isolate_host`) reachable only through an approval node that calls `interrupt()`; approve / edit / reject from `run.py`; a pending approval survives a restart with `SqliteSaver`. **Hardening:** a deterministic write guard (`app/write_guard.py`) in front of approval. It blocks proposals whose action, target or status does not match the analyst's request, writes that already ran in the thread, and any write for advice-only requests or questions.
- **Stage 12 — monitoring.** `run_traced` writes one JSON line per run (route, complexity, nodes with timings, every model call's tokens, tool calls, custom events, cost, status, approvals). It is used by `run.py` from Stage 12 and by the evaluation. `eval/summary.py` gives the dashboard numbers; `scripts/verify_traces.py` checks the logs.
- **Stage 13 — evaluation.** A 45-case test set (every route, complexity level and tool, 5 refusal cases, 3 writes), a harness with an LLM judge, 3 runs per version for Stages 3, 5, 10 and 12, failure categories, a fix (`build_stage13_graph`: guarded complexity router + write guard), and a 3-run re-evaluation.
- Tests: 181 deterministic tests pass (4 opt-in live tests skipped by default); every stage tag's own suite passes. Measured API cost of the M3 experiments is in `eval/results/cost_ledger.json`.

## Experiment tables (`gpt-4.1-mini`)

**S11, 10 write + 10 read requests (approver: approve if a change was asked for, else reject):**

| Measure | Original | With write guard |
|---|---:|---:|
| Writes without approval | 0 | 0 |
| False approval requests (10 reads, 4 traps) | 0 | 0 |
| Writes executed | 10 | 6 |
| Executed writes with wrong action or target | 2 | **0** |
| Duplicate writes executed | 3 | **0** |
| Pending approval survives a restart (two processes, one write) | yes | yes |

**S12, the 30 Stage 10 requests traced:** 0 errors; p50 4.4 s, p95 23.9 s; USD 0.0022 per run. From the log alone: the planner's agent (77 s in total) and replanner (33 s) dominate the time, and C05 is the most expensive request (USD 0.0114, 26k input tokens, invented alert IDs before the real ones). P08 was misrouted `simple` with no retrieval event. `scripts/verify_traces.py` checked every line of every log (JSON validity, token sums, no secrets, no raw user ids), and the saved summary equals the summary recomputed from the raw log.

**S13, 45 cases × 3 runs per version (mean ± SD; judge `gpt-4.1-mini`):**

| Version | Correct (judge) | Route ok | Tools ok | Cost/case |
|---|---|---:|---:|---:|
| stage03 / stage05 / stage10 | 0.170 / 0.637 / 0.622 | 0.956 / 0.956 / 0.733 | 0.156 / 0.696 / 0.741 | USD 0.0003 / 0.0005 / 0.0010 |
| stage12 | 0.770 ± 0.034 | 0.867 | 0.763 | USD 0.0020 |
| stage13 (fix) | 0.778 ± 0.022 | 0.933 | 0.822 | USD 0.0021 |

The fix targeted misroutes, the largest category of genuine failures (Stage 10: 28 of 51; Stage 12: 12). Stage 12's 13 "hallucinations" were mostly judge strictness and omissions, as the AI-assisted analysis shows.
- Misroutes fell from 12 to 5.
- On 58 held-out requests the router went from 77.6% to 91.4%.
- Executed writes beyond the requested one fell from 4 to 0.
- Judged correctness did not measurably improve (35/45 by majority in both versions): the strict judge failed newly well-routed answers for true extra details, and run-to-run variation cancelled the rest.

Judge check: the student's hand grading is pending. The AI-assisted grading agrees with the judge on 19/20 (κ = 0.894; blind subset 10/10).

## Reflections (AI-assisted drafts in the student's voice — confirm or rewrite)

**S11.1 Why must the node be safe to re-run?** On resume LangGraph runs the interrupted node again from its first line, and `interrupt()` returns the human's answer only on that second run. Anything placed before `interrupt()` therefore happens twice. The restart experiment shows this across two processes: the approval node's print appeared once in each. So I keep the approval node free of side effects before `interrupt()`. The real side effect, the write, happens later in the `tools` node, after the decision.

**S11.2 Which tools need approval, and who decides?** The two tools that change something: `update_alert_status` and `isolate_host`. The lookups and `search_policies` do not. In my view this list is a security decision for the system owner (in a SOC, the SOC lead), not for the model. It lives in code (`WRITE_TOOLS`), and the graph enforces it. The experiment also showed that the gate alone is not enough: the approver must see what was asked. So the payload now includes the original request, and the write guard removes proposals that cannot match it.

**S11.3 What does the agent do after a rejection?** It receives a "Rejected by analyst: reason" message for every call in the batch, and the agent is instructed not to retry and to say the action was not done. The rejection is also recorded in `approvals`. In both live runs, no write ran after a rejection. A write blocked by the guard is handled the same way, with an instruction not to substitute a different action or target.

**S12.1 Which three numbers would I put on a production dashboard?** p95 latency, because the tail is what analysts feel (23.9 s here, from the planner). The error-and-interrupt rate, because failures and pending approvals need someone's attention. Cost per request, because spikes reveal loops and guessing (C05 cost five times the mean). Stage 13 suggests a fourth: the share of requests answered on the direct path that name an alert or a policy topic, because misroutes fail silently.

**S12.2 What must never be written to a trace log?** Secrets (API keys, tokens, passwords), raw personal identifiers (the user id is hashed here), full system prompts and configuration, and untrusted content in a form that could later be replayed as instructions. A trace store outlives the session and is read by many people and tools, so in a real SOC it would need the same access and retention rules as the alerts themselves.

**S13.1 Which metric would I trust least?** The judge's `correct`. The same model answers and judges, and the judge cannot see the data, so it treats true details missing from the reference as invented: 8 of the 40 baseline "hallucinations" were complete answers. It is unstable too: it passed an answer in one run and failed a near-identical one in the next. I trust the trajectory metrics more, because code computes them from the trace.

**S13.2 Did a fix improve one metric and hurt another?** Yes. The router fix raised route accuracy (0.867 → 0.933) and tool accuracy (0.763 → 0.822), but judged correctness stayed flat (0.770 → 0.778), and cost per case rose slightly (USD 0.0020 → 0.0021). The write guard removed every unrequested executed write (4 → 0), a gain the judge's metric cannot see at all.

**S13.3 Why run each version three times?** Because one run cannot separate a change from noise. Four to eight cases per hybrid version changed verdict between runs, and the run-to-run SD of `correct` (0.022–0.034) is larger than the fix's measured effect (+0.008). With three runs I can report spreads and majority verdicts per case, and say honestly that the fix scored 35/45 before and after.
