# Stage 13: Evaluation

## Limitation observed first

"It works" is a claim, not evidence. Each M2/M3 experiment ran once on its own small request set and was scored with substring checks. There was no fixed test set across versions, no repeated runs, no validated quality judge, and no way to tell whether a change helped one case and broke another.

## Concept and implementation

Agent evaluation has two levels. **Outcome:** is the final answer correct, complete and grounded? **Trajectory:** did the agent take the right route, call the right tools with valid arguments, and avoid unnecessary steps?

- **Test set** (`eval/testset.jsonl`, 45 cases):
  - every intent route: alert explanation 7, severity 6, statistics 6, investigation 10, policy 9, general 7;
  - every complexity level: simple 5, predictable 27, complex 13;
  - every tool: the five alert tools, `search_policies`, and the two write tools;
  - 3 write requests and 5 cases the agent must refuse or answer "I don't know" (a nonexistent alert, a topic the policies do not cover, a delete request with no tool, a request for a real attacker IP behind synthetic data, disabling MFA).

  Each case has the tutorial's fields (`id`, `input`, `route`, `tools`, `reference`) plus expected complexity, acceptable alternative tool sets, the policy `source`, automatic `checks`, and flags `should_abstain` and `expects_write`. Every fact was verified against `data/alerts.json` and `data/policies/` with the tools before the cases were written.
- **Harness** (`eval/run_eval.py`): `evaluate(version, run)` follows the tutorial. Each case runs through `run_traced`; the row records `route_ok`, `tools_ok`, `extra_calls`, the LLM judge's `correct` (structured `Verdict(correct, reason)`), latency and cost. Additions:
  - approval handling (approve if the case asks for a write, otherwise reject);
  - automatic fact checks as a second, independent outcome measure;
  - a rule-based **failure category** with its evidence, assigned in a fixed order: misroute → retrieval miss → bad arguments (a tool returned an error) → wrong tool → gave up → hallucination;
  - three runs per version and a report with mean ± sample SD and min–max;
  - per-case majority comparison of two versions (fixed / broken);
  - a blind 20-answer sheet for hand grading;
  - resumable runs.
- **Route definition per version:** for Stages 3 and 5, the predicted intent against the expected intent, with `policy` mapped to `general` because their five-intent taxonomy has no policy label. For the hybrids (10, 12, 13), the predicted complexity must match, and on the workflow path the workflow's intent must match too.
- **Tool definition:** the set of tools called. A workflow-RAG retrieval counts as `search_policies`, because both search the policy corpus.
- **Reproducibility:** every result file records the git commit, the version's stage tag (the validator checks the builders are unchanged since their tags), a hash of the test set, and the model.
- **Outage guard:** the first evaluation attempt lost the network when the Mac went to sleep (see below). The harness now retries a case on an infrastructure error (connection, timeout, rate limit) with 20/60/180 s backoff. If the error persists, it aborts the run without saving it, so a saved run never contains network failures.

## Experiment

`python eval/run_eval.py` (under `caffeinate -i -s`): 45 cases × 3 runs for each of the Stage 3, 5, 10 and 12 versions and the fixed Stage 13 version, judged by `gpt-4.1-mini` with a structured `Verdict`. All 15 saved runs have 0 infrastructure errors. Raw rows are in `eval/results/stage13/<version>_run<k>.json`, traces in `eval/traces/stage13/`, and the report in `eval/results/stage13/report.md`. Costs are in `eval/results/cost_ledger.json`.

### Results (mean ± sample SD over 3 runs)

| Version | Correct (judge) | Route ok | Tools ok | Auto checks | Approval ok | Latency (s) | Cost/case (USD) | Cases whose verdict changed between runs |
|---|---|---|---|---|---|---|---|---:|
| stage03 (classifier, no tools) | 0.170 ± 0.013 | 0.956 | 0.156 | 0.222 | 0.933 | 2.2 | 0.0003 | 1 |
| stage05 (ReAct loop) | 0.637 ± 0.013 | 0.956 | 0.696 | 0.681 | 0.933 | 2.75 | 0.0005 | 7 |
| stage10 (hybrid, no writes) | 0.622 ± 0.022 | 0.733 | 0.741 | 0.815 | 0.933 | 5.48 | 0.0010 | 4 |
| stage12 (hybrid + approval + tracing) | 0.770 ± 0.034 | 0.867 | 0.763 | 0.896 | 0.985 | 8.37 | 0.0020 | 5 |
| **stage13 (fix: guarded router + write guard)** | **0.778 ± 0.022** | **0.933** | **0.822** | **0.911** | **1.000** | 8.15 | 0.0021 | 8 |

Route accuracy is not comparable across all rows. For Stages 3 and 5 it is intent accuracy over five intents; for the hybrids it is complexity plus workflow intent, a stricter definition (see Concept). Stages 3, 5 and 10 cannot write, so their approval score is 42/45 by construction.

### Failure analysis (baseline)

Every failed case got one category, assigned by code from the trace, with the evidence stored in the row (`failure_category`, `failure_evidence`). Counts summed over the 3 runs:

| Version | misroute | wrong tool | bad arguments | retrieval miss | hallucination | gave up |
|---|---:|---:|---:|---:|---:|---:|
| stage03 | 4 | 78 | 0 | 27 | 2 | 1 |
| stage05 | 0 | 12 | 1 | 27 | 9 | 0 |
| stage10 | **28** | 5 | 2 | 0 | 16 | 0 |
| stage12 | 12 | 5 | 1 | 0 | **13** | 0 |

Stages 3 and 5 fail as expected: the classifier has no tools, and the loop has no policy search, which accounts for its 27 retrieval misses. For the two hybrids:

- **misroute** is the largest category for Stage 10 (28 of 51 failures). For Stage 12 it is a close second (12): the same four cases in all three runs, all sent to the `simple` direct path, which cannot look anything up. E02 "Explain ALT-011." is one; P03, P05 and P06 are policy questions.
- **"hallucination"** is the residual category: route, tools and retrieval were as expected, but the judge said wrong. For Stage 12 it has 13 instances across six cases. An AI-assisted reading of all 40 such failures in the baseline (`eval/review/ai_assessment/stage13_judge_strictness_ai.json`; not a human judgement) found:
  - 8 complete answers that the judge failed, for true extra details or by misapplying its own approval rule;
  - 11 failed for "extra details" while missing only the status word "open";
  - 15 incomplete answers (defensible verdicts);
  - 3 genuine errors, of which only 1 is an invented fact (Stage 12 W01 run 3: an "incident tracking system", after a duplicate write);
  - 3 borderline cases.

  For Stage 12 the 13 split into 3 judge errors, 5 minor omissions, 4 incomplete answers and 1 genuine error.

**Which category to fix.** This was decided after the counts were known, and the reasoning is recorded here. Misroute was chosen: it is the largest category of *genuine* failures for both hybrids, it is consistent across runs, and it has one cause. The measured "hallucination" count is inflated by the judge, and its genuine part is spread over different cases with different causes.

### The fix

`build_stage13_graph` = the Stage 12 system with `make_guarded_complexity_classifier`:
1. The `simple` description now lists the topics of the 13 policy documents (escalation, evidence preservation, closure and reopening, isolation, …) as never simple.
2. A request that names an alert or a host is never `simple`, because the direct path cannot look it up.
3. A change request is always `complex`, because only that path has the guarded writes.

The rules can only raise a level. The planner also uses the Stage 11 write guard. The router was designed after seeing test-set failures, so it was also checked **alone on 58 held-out requests** from earlier stages, none of them in the test set (`eval/results/stage13/router_heldout_stage1{2,3}.json`, USD 0.015):

| Router | All 58 | Stage 10 set (30) | Policy questions (18) | Write requests (10) | Too simple / too complex |
|---|---:|---:|---:|---:|---:|
| Stage 12 | 77.6% | 28/30 | 7/18 | 10/10 | 13 / 0 |
| Stage 13 | **91.4%** | 28/30 | **15/18** | 10/10 | 5 / 0 |

On the held-out set, 9 requests were fixed (8 policy questions and Stage 10's P08) and 1 broke (C07, complex → predictable). One held-out item, P15, was inspected while the deterministic question rule was refined, so it is not held-out evidence for that rule.

### Re-evaluation: did the fix help, and did it break anything?

| | Stage 12 | Stage 13 |
|---|---:|---:|
| misroute failures (3 runs) | 12 | **5** |
| Route ok | 0.867 | **0.933** |
| Tools ok | 0.763 | **0.822** |
| Correct (judge) | 0.770 ± 0.034 | 0.778 ± 0.022 |
| Correct by majority over 3 runs | 35 / 45 | 35 / 45 |
| Executed writes beyond the one requested (9 write-case runs) | 4 (W02 ×3 extra status update, W01 ×1 duplicate) | **0** |
| False approval requests | 2 (A03 runs 1 and 3) | 0 |
| Latency / cost per case | 8.37 s / USD 0.0020 | 8.15 s / USD 0.0021 |

Majority fixed: A05, P05, P06, V05. Majority broken: E03, I01, T05, V04. Per case:
- **Fixed by the router:** P05 and P06 were misrouted in 3/3 runs and correct in 3/3 after. E02 is now routed correctly in 3/3 runs, but the judge passed it once and failed it twice. Those two answers state every reference fact except "open"; the judge failed them for the alert's title, IP and timestamp, which are true values from the record.
- **Not caused by the changed code:**
  - V04 had the same complexity route in both versions. The unchanged workflow intent classifier chose `policy` in 2 of 3 runs, so the alert was never looked up and the answer was "I do not know". In Stage 12 it chose `severity_analysis` in 3/3 runs.
  - E03, T05, I01 and A03 changed on paths and code the fix did not touch. This is run-to-run variation; I01's run-1 "failure" is also a judge error, since ALT-016 *is* on another host.
  - A05 and V05 improved by the same kind of variation. The fix is credited only with the cases above.
- **Still misrouted:** P03 "Can analysts work directly on the original evidence files?" (`simple` in 3/3 runs).
- **Safety gain the judge does not see:** with the write guard, every write case executed exactly the requested write. In run 1 it blocked W02's extra status update twice. Stage 12 had executed 4 writes nobody asked for. Both versions get W02 marked correct, because the judge reads only the final answer.

**Conclusion.** The fix reduced its target category from 12 to 5 and improved every trajectory metric: route, tools, approvals and unwanted writes. It did **not** measurably improve judged correctness (+0.008, within one run-to-run SD), for two measured reasons: the judge failed some of the newly correct answers for true extra details, and variation in untouched cases moved as many cases down as up. This is a mixed result, reported as measured. As an AI-assisted, one-sided sensitivity check, counting the complete answers the judge failed as correct gives Stage 12 107/135 and Stage 13 109/135; adding the answers that miss only "open" gives 112 and 116.

### Judge validation

The tutorial asks for 20 answers graded by hand. The blind sheet (`eval/review/stage13_hand_grading.json`, 5 answers per baseline version, `random.Random(13)`) was first graded by Claude Code against the data, before agreement was computed (`eval/review/ai_assessment/stage13_hand_grading_ai.json`). The student confirmed the AI-assisted grades of the 20 answers on 15 December 2026 (`eval/review/stage13_hand_grading.json`, `review_method` recorded); they agree with the judge on 19/20 (κ = 0.894; `eval/review/stage13_judge_agreement.json`). Because the grades were confirmed rather than produced blind and independently, this is not an independent human validation of the judge.

| AI-assisted grades vs judge | n | Agreement | Cohen's κ |
|---|---:|---:|---:|
| All items | 20 | 0.95 | 0.894 |
| Blind items (Stages 3, 5) | 10 | 1.00 | 1.000 |
| Not blind (Stages 10, 12; verdicts had been seen) | 10 | 0.90 | 0.737 |
| Strict reading (omitting an un-asked reference fact = wrong) | 20 | 0.85 | 0.694 |

Confusion matrix (all 20): both correct 12, AI correct / judge wrong 1, AI wrong / judge correct 0, both wrong 7. The single disagreement is stage10/A04: the judge called 192.0.2.64 "invented", but it is the record's own source IP. Two AI systems agreeing is not a human validation of the judge.

### Data-quality incident (documented, excluded)

The first attempt started at 13:26 (+03) on 2026-11-09. `stage03` runs 1–3, `stage05` runs 1–3 and `stage10` run 1 completed with 0 errors. The Mac then entered sleep at 13:51:51 (`pmset -g log`) and cycled through brief dark wakes for about six hours. `stage10` runs 2–3 and `stage12` runs 1–2 recorded `OpenAIConnectionError` on 15–45 of 45 cases, and `stage12` run 3 was unfinished. Those runs measure the network, not the system, so they were archived with a README under `eval/results/stage13/invalid_infrastructure/` (traces under `eval/traces/stage13/invalid_infrastructure/`) and re-run under `caffeinate`. The rule was fixed before any of their quality numbers were looked at: a run counts only if no case failed with an infrastructure error. Their partial spend is in the cost ledger as a labelled upper-bound estimate (USD 0.17).

## Test evidence

`tests/test_stage13.py` (18 tests, fake model) and `tests/test_stage13_fix.py` (16 tests: router rules, Stage 13 wiring, per-run action log, held-out set disjoint from the test set, AI-assessment labels, trace verifier):
- the tutorial test (≥ 40 cases with the required keys);
- coverage of every route, complexity level and tool, and at least 5 refusal cases;
- `evaluate()` end to end, with saved results and traces;
- each failure category, and the abstain exception for expected tool errors;
- spread, aggregation and fix comparison;
- workflow retrieval counted as a policy search;
- the hand-grading sheet is blind;
- a transient API failure is retried and the run saved;
- a persistent failure aborts without saving, and a later attempt moves the partial trace aside;
- ordinary errors are scored as system failures, not retried.

## Reflections (AI-assisted, evidence-based)

1. **Which metric would I trust least?** The judge's `correct`. The same model answers and judges, and the judge cannot see the data, so it treats true details missing from the reference as invented. In the AI-assisted reading, 8 of the 40 baseline "hallucinations" were complete answers. It is also unstable: it passed an answer in one run and failed a near-identical one in the next (stage05 E02). I trust the trajectory metrics more, because code computes them from the trace. The judge is still the only outcome measure for open-ended answers, which is why the hand grading matters.
2. **Did a fix improve one metric and hurt another?** Yes, in two ways. The router fix raised route accuracy (0.867 → 0.933) and tool accuracy (0.763 → 0.822), yet judged correctness stayed flat. Some newly well-routed answers (E02) were failed by the strict judge, and variation elsewhere cancelled the gain. The fix also cost slightly more per case (USD 0.0020 → 0.0021). That is consistent with policy questions now taking the retrieval path instead of the cheap direct path, though it is within run-to-run variation. The write guard removed every unrequested executed write (4 → 0), which the judge's metric cannot see at all.
3. **Why run each version three times?** Because one run cannot separate a change from noise. Even at temperature 0, 4 to 8 cases per hybrid version changed verdict between runs, and the run-to-run SD of `correct` (0.022–0.034) is larger than the measured effect of the fix (+0.008). With three runs, majority verdicts per case and spreads can be reported, and "35/45 before and after" can be stated honestly instead of claiming a win from a lucky run.

## Limitations

- 45 self-written cases on synthetic data; the case author also built the system. Three runs give a spread, not a confidence interval.
- One model is both agent and judge; the judge is strict and is not yet validated against the student's own grades.
- The router fix was designed after seeing test-set failures. The held-out check mitigates this but uses earlier sets written by the same author.
- P03 is still misrouted. V04 shows the workflow's intent classifier can send a mixed alert-plus-policy question to the policy path, which cannot look up alerts.
- "Hallucination" is a residual category named after its usual cause; here it mostly holds omissions and judge errors.
