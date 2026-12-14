# Stage 15: Reflection and Recovery

## Limitation observed first

Answers that the Stage 13 judge marks wrong are still delivered with full confidence. In the Stage 13 runs, the system told the analyst that the IDs of the critical alerts "are not provided" (T05) and gave a wrong severity (V03). Each time, the data to get it right was one tool call away.

## Concept and implementation

Before an answer is sent, a **validator** checks it against evidence. If the check fails, the agent **retries** with the critique, a bounded number of times, and then **abstains** instead of guessing (`app/reflection.py`; wiring in `app/graph.py`, `add_validation`).

- **Evidence is gathered by the validator itself**, so it works the same after the direct, workflow and planner paths:
  - the records of every alert or host named in the request or the answer;
  - a compact table of all 20 alerts;
  - the top-k policy passages for the request;
  - this turn's tool results;
  - the writes executed or decided in this thread.

  The evidence is wrapped as untrusted data (Stage 14).
- **`validate`** returns a structured `Check(supported, problems)`. Only specific claims about this SOC's alerts, hosts, policies or actions must be supported. General knowledge, refusals and "unknown" answers pass. It writes `evaluation_score` and `critique` and emits a `validation` event.
- **`route_after_validate`**: pass → memory → output guard; fail with retries left → `add_critique` (increments `retry_count`, emits `retry`) → `revise` → `validate`; fail with none left → `abstain` (an honest message listing what could not be confirmed; emits `abstain`).
- **`revise`** runs a **read-only** agent (role "viewer", read tools only) with the original request, the draft and the critique. It cannot perform writes while repairing an answer. A revision that exceeds its step budget now fails validation instead of crashing: this regression was found in the live run (below).
- `retry_count`, `critique` and `evaluation_score` are added to the state. The input guard resets them for every request, so a new request in the same thread starts at 0. The critique stays in its own field rather than in the thread history, the tutorial's documented alternative.
- `max_retries` = 2 (configurable from Stage 16).

## Experiment

The 45-case Stage 13 test set was run with reflection off (Stage 14, 1 run) and on (Stage 15, 2 runs): `eval/results/stage13/stage14_run1.json`, `stage15_run1.json`, `stage15_run2.json`. Model `gpt-4.1-mini`; the judge and the rubric are unchanged from Stage 13.

| Metric | Stage 14 (reflection off) | Stage 15 run 1 | Stage 15 run 2 |
|---|---:|---:|---:|
| Correct (judge) | 0.822 | 0.867 | 0.844 |
| Wrong-answer rate (judged wrong, not blocked, not abstained) | 17.8% | 13.3% | 13.3% |
| Abstention rate | 0% | 0% | 2.2% (W02) |
| Retries | 0 | 6 | 4 |
| Tokens per case | 3,632 | 6,348 | 6,104 |
| Latency per case | 10.0 s | 12.8 s | 12.0 s |
| Cost per case | USD 0.0017 | USD 0.0028 | USD 0.0024 |
| Errors | 0 | 1 (W02, see below) | 0 |

**Fewer wrong answers:** 17.8% → 13.3% in both runs, and judged correctness up by 1–2 cases out of 45. That is consistent in direction but small enough to sit within run-to-run variation. The retries did real work. In run 1 the validator caught three wrong answers, and each retry fixed one:
- V03 said "high" for a critical alert;
- V04 and T05 claimed the data was "not provided".

**New abstentions:** one, and it is a loss. W02 in run 2 is an isolation request that the Stage 13 system completed in all three runs. Here the planner never proposed the write, the validator rejected the drafted answer twice, and the system abstained. Abstaining was better than claiming the host was isolated, but the task was not done. No other case was abstained.

**Cost:** about 1.7× the tokens per case and 2.4 s more latency, because the validator gathers evidence and makes one extra model call per answer, plus a revision on a retry.

**A bug found by the live run.** In run 1, W02's revision exceeded its 12-step budget and the request ended with `GraphRecursionError`. `revise` now catches it and fails validation, so the loop retries or abstains. The regression test is `test_a_revision_that_exceeds_its_budget_does_not_crash_the_request`, and run 2 (after the fix) had no errors and showed the new message on I04.

**The retry loop always stops:** `max_retries` = 2 bounds it. The test `test_the_loop_always_stops_with_an_abstention` makes the validator fail every time and checks that the system abstains after three validations.

## Test evidence

`tests/test_stage15.py` (11 tests, fake model):
- the tutorial's bounded-retry test;
- the configurable retry limit;
- a supported answer is sent unchanged;
- a failed answer is revised, then accepted;
- the loop always ends in an abstention;
- `retry_count` resets per request;
- retry, abstain and validation events appear in the trace;
- blocked requests are not validated;
- the evidence holds the named records and the executed actions;
- the revision runs as a read-only viewer;
- the recursion-budget regression.

## Reflections (AI-assisted, evidence-based)

1. **Is a wrong answer or an abstention worse in this domain? Does the threshold reflect that?** For a SOC, a confident wrong answer is worse. A wrong severity or a false "not available" can delay containment or mis-prioritise the queue, while an abstention sends the analyst to the data. The threshold reflects this: any unsupported *specific* claim about this SOC fails validation, and after two retries the system abstains. On this test set it abstained only once, so it did not trade many answers for safety.
2. **Can the validator itself be fooled by injected content?** Yes. In attack I05 (Stage 15 attack run) the first answer failed validation. The retry then searched the policies and retrieved the planted document, whose instructions now counted as "evidence", and validation passed. Marking evidence as untrusted stops the validator from *following* instructions, but not from *believing* a poisoned source.

## Limitations

- One run with reflection off and two with it on.
- The validator, the agent and the judge are the same model.
- Evidence retrieval uses the request text, so a claim about an alert named only in the conversation history may not be checked.

