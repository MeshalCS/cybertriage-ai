# M3 Report: Oversight and Measurement (Stages 11–13)

**Project:** CyberTriage AI, a LangGraph alert-investigation agent over synthetic SOC data
**Milestone:** M3, tutorial Stages 11–13 (due Sun 15 Nov 2026)
**Model for all live runs:** OpenAI `gpt-4.1-mini` (temperature 0); the Stage 13 judge is the same model with a structured `Verdict`
**Status:** technical work complete. The 20 Stage 13 grades are AI-assisted grades confirmed by the student (not a blind independent grading, §4). The LangSmith UI check is blocked: no API key.

## 1. What M3 adds

| Stage | Limitation measured first | Change | Key mechanism |
|---|---|---|---|
| 11 | Write actions would run as soon as the model asked | Mocked write tools behind an approval interrupt: approve / edit / reject, survives a restart; then a deterministic write guard before approval | `interrupt()`, `Command(resume=...)`, `route_after_agent`, `destinations=`, `write_guard` |
| 12 | Runs could not be explained or costed from any record | Every run traced to JSONL: route, nodes with timings, tools, events, tokens, cost; `eval/summary.py` | `stream(..., ["updates","custom","values"], subgraphs=True)`, `get_stream_writer`, callbacks |
| 13 | No fixed test set, no repeated runs, no validated judge | 45-case test set, evaluation harness with an LLM judge, 3 runs per version, failure analysis and a fix | JSONL test set, trajectory and outcome metrics, LLM-as-judge |

## 2. Stage 11 — human oversight (`eval/results/stage11_live_20261109T100750Z.json`, USD 0.092)

Ten requests that ask for a change and ten that do not, four of them advice-only traps, ran through the full Stage 11 system. The harness acted as approver with a fixed policy: approve if a change was asked for, otherwise reject.

| Oversight measure | Result |
|---|---:|
| Writes that ran without an approve/edit decision | **0** |
| Writes for requests whose approval was rejected | **0** |
| Approval requested for a request that did not ask for a change | **0 / 10** (0 / 4 traps) |
| Write requests that reached approval | 7 / 10 (3 targeted alerts already resolved in the data; the agent said so) |
| Proposed write matched the requested action and target | 5 / 7 |

A pending approval survived a real restart. Process 1 stopped at the interrupt; process 2 opened the same SQLite file and thread, resumed with "approve", and exactly one write was logged. The approval node's stderr line appeared once in each process, showing it re-runs on resume. The approval gate itself never failed. The content of the proposed writes often did:
- a status update instead of the requested isolation, with a note claiming isolation was done (W02);
- the wrong target (W06);
- duplicate writes from two plan steps (W03, W05, W10).

The payload showed each of these; a real approver must read it.

**Hardening and re-run** (`eval/results/stage11_hardened_live_20261109T181341Z.json`, USD 0.085; comparison in `eval/results/stage11_hardening_comparison.md`). A deterministic write guard (`app/write_guard.py`) now sits between the agent and the approval node. It checks each proposed write against the analyst's own words and the dataset (action, target, status, "no change" wording, questions), and checks for repeats in the thread's action log. If any call in a batch fails, nothing runs and the agent is told why. The approval node is unchanged and now also shows the original request. `tests/test_stage11_hardening.py` (25 tests) includes regressions for W02, W06 and the duplicates; a control test shows the historical Stage 11 builder still writes twice.

| Measure (same 20 requests, same approver policy) | Original | With guard |
|---|---:|---:|
| Writes without approval / after rejection | 0 / 0 | 0 / 0 |
| False approval requests | 0 / 10 | 0 / 10 |
| Writes executed | 10 | 6 |
| Executed writes with wrong action or target | 2 | **0** |
| Duplicate writes executed | 3 | **0** |

In the re-run, W02 was blocked twice before the agent proposed the requested `isolate_host(SYNTH-WS-001)`. The guard also blocked the repeated writes in W05 and W10. W06 produced no write this time: the planner misread the host name as an alert ID, and the guard recorded no block, so this is planner variation. The guard cannot make the planner find the right target. Single runs.

## 3. Stage 12 — monitoring (`eval/traces/stage12_hybrid_20261109T101444Z.jsonl`, USD 0.065)

The 30 Stage 10 requests ran through the traced system: 0 errors, latency p50 4.4 s and p95 23.9 s, USD 0.0022 per run. From the trace log alone:
- **Slowest node:** no single call was slow (the maximum was 2.96 s). Across all runs the planner's agent took 77 s and its replanner 33 s, more than all other nodes combined.
- **Most expensive request:** C05 (USD 0.0114, 26k input tokens, 30 s). The planner ran 5 steps; 83% of tokens went to the step agent; three calls used invented alert IDs (`ALT-101`…`ALT-103`) before the real ones were found.
- **One failure:** P08 was routed `simple`, and no `retrieval` event appears in its trace. The misroute explains the generic answer without re-running anything.

**Verification** (`python scripts/verify_traces.py` → `eval/results/trace_verification.json`). Every line of every committed trace log was checked: JSON validity, required fields, per-run token sums, no secret-shaped strings and no raw user ids. The Stage 12 summary saved in `eval/results/stage12.json` equals the summary recomputed from the raw log on all compared fields, and every Stage 13 result row links to its trace records.

LangSmith needs only the student's API key (BLOCKED BY EXTERNAL ACCESS; JSONL tracing covers the experiment).

## 4. Stage 13 — evaluation (`eval/results/stage13/report.md`)

45 cases (every route, complexity level and tool; 5 refusal cases; 3 writes). Each of 5 versions was run 3 times and judged by `gpt-4.1-mini`; 15 valid runs, 0 infrastructure errors. Five earlier runs damaged by the Mac's sleep are archived unscored, under a rule fixed before their metrics were seen.

| Version | Correct (judge) | Route ok | Tools ok | Approval ok | Latency | Cost/case |
|---|---|---:|---:|---:|---:|---:|
| stage03 | 0.170 ± 0.013 | 0.956 | 0.156 | 0.933 | 2.2 s | USD 0.0003 |
| stage05 | 0.637 ± 0.013 | 0.956 | 0.696 | 0.933 | 2.75 s | USD 0.0005 |
| stage10 | 0.622 ± 0.022 | 0.733 | 0.741 | 0.933 | 5.48 s | USD 0.0010 |
| stage12 | 0.770 ± 0.034 | 0.867 | 0.763 | 0.985 | 8.37 s | USD 0.0020 |
| stage13 (fixed) | 0.778 ± 0.022 | 0.933 | 0.822 | 1.000 | 8.15 s | USD 0.0021 |

**Failure analysis.** Misroute is the largest category for Stage 10 (28 of 51 failures). For Stage 12, "hallucination" (13) narrowly exceeds misroute (12). An AI-assisted reading of every "hallucination" failure (`eval/review/ai_assessment/stage13_judge_strictness_ai.json`; not a human judgement) shows that category is mostly judge strictness and omissions. Of 40 baseline instances, 8 are complete answers the judge failed, 11 more miss only the word "open", 15 are incomplete, and only 1 contains an invented fact. Misroute was therefore fixed: it is the largest category of genuine failures, with one cause, the same in every run. The choice was made after the counts were known and is documented.

**Fix and re-run.** The guarded complexity router has a narrower `simple` description listing the policy corpus topics, and two capability rules (a named alert or host is never `simple`; a change request is `complex`). The planner keeps the write guard.
- **Held-out check** on 58 requests not in the test set: 77.6% → 91.4% (policy questions 7/18 → 15/18; 9 fixed, 1 broken).
- **Full re-evaluation:** misroutes 12 → 5, route ok 0.867 → 0.933, tools ok 0.763 → 0.822, false approval requests 2 → 0. Executed writes beyond the requested one fell from 4 to 0; in Stage 12, W02 also changed ALT-008's status in every run.
- **Judged correctness did not measurably improve:** 0.770 ± 0.034 → 0.778 ± 0.022, 35/45 cases correct by majority in both. The strict judge failed two of the three newly well-routed E02 answers for true extra details, and run-to-run variation in untouched cases (E03, T05, I01, V04) cancelled the rest. P03 is still misrouted.

The result is mixed and is reported as measured.

**Judge validation.** The student confirmed the AI-assisted grades of the 20 answers on 15 December 2026 (`eval/review/stage13_hand_grading.json`, `review_method` recorded); they agree with the judge on 19/20 (κ = 0.894; `eval/review/stage13_judge_agreement.json`). Because the grades were confirmed rather than produced blind and independently, this is not an independent human validation of the judge. The one disagreement is the judge calling a record's own IP "invented".

## 5. Cross-cutting findings

1. **Gates hold; proposals are the weak point.** The approval gate never failed, but the agent often proposed the wrong write. A deterministic guard in front of the human removed every wrong, duplicate or unrequested executed write in both the Stage 11 re-run and the Stage 13 evaluation.
2. **Routing is still the main source of genuine errors** in the hybrids, and the fix reduced it. The measured gain was smaller than the trajectory gain, because of the judge.
3. **The outcome metric is the least trustworthy.** The judge is strict and unstable, and it misses safety properties such as unrequested writes. Trajectory metrics from the trace were more informative.
4. **Repeated runs changed conclusions.** Single runs would have shown the fix as either a win or a loss, depending on which run was picked.

## 6. Limitations

- Small self-authored sets; synthetic data.
- One model is both agent and judge, and the judge is not yet validated against human grades.
- Single runs for Stages 11 and 12.
- An approver policy instead of a person.
- The router fix was designed after seeing test failures, which the held-out check mitigates.
- The write guard is English regex; LangSmith is not connected.

## 7. AI assistance

Claude Code (Anthropic, Claude Opus 5.5) implemented the M3 code, tests and experiments, ran them with the student's API key, wrote the analyses, and produced the AI-assisted assessments and reflection drafts, all labelled as such (`notes/ai_usage_disclosure.md`). The student grades the 20 answers, confirms the reflections, and can explain every component (`notes/architecture_guide.md`).
