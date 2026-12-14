# Experiment Methodology (M2 and M3)

This applies to the Stage 6+ experiments. M1's method is described in `notes/M1_report.md`.

## Execution

- Every result comes from a real run: `python scripts/run_experiments.py --stage N` (OpenAI `gpt-4.1-mini`, temperature 0; embeddings `text-embedding-3-small`). Each experiment ran **once**, unless stated otherwise; Stage 13 repeats runs to measure spread.
- Inputs are versioned files in `eval/` (`stage06_conversations.json` … `stage10_requests.json`), written before the run.
- Every runner was first executed offline with a fake model (`tests/test_experiments_m2.py`) to catch harness bugs without spending API money.

## What is recorded

Per run, `eval/results/stageNN_live_<UTC>.json` stores the input, the answer, the routed intent or complexity, every tool call with its arguments (including calls inside nested graphs), per-call token usage with the node that made the call, latency, errors and a timestamp. `stageNN_live_<UTC>.md` holds the summary tables; `stageNN.json` points to the latest run. `eval/results/cost_ledger.json` adds up the measured cost of every live run, so the USD 5 budget is checked against measured numbers.

- **Tokens** come from the provider's `usage_metadata`, collected by a callback for every model call, including structured-output calls that M1 could not count. If any call lacks usage data, the total is recorded as `None`, never estimated. Embedding tokens are not exposed by LangChain; they are counted locally with `tiktoken` and labelled approximate (Stage 8 only, about USD 0.0003).
- **Cost** = tokens × list price (USD per 1M tokens: 0.40 input, 0.10 cached input, 1.60 output for gpt-4.1-mini; 0.02 for embeddings), checked on https://developers.openai.com/api/docs/pricing on 2026-11-09.
- **Latency** is wall-clock time around one invoke (`time.perf_counter`).

## How answers are scored

| Kind | Used for | Who decides |
|---|---|---|
| Automatic substring checks against facts from `data/alerts.json` / `data/policies/`, written before the run | recall (S6, S7), facts and citations (S8), part completion (S9), task success (S10) | code; reported as "auto" |
| Exact checks on stored data | stored profile (S7), retrieved sources and hit@4 (S8), routed intent/complexity | code |
| LLM judge (`gpt-4.1-mini`, structured `Verdict`, rubric fixed before the runs) | Stage 13 `correct` | code + model; strictness analysed (below) |
| AI-assisted assessment (Claude Code reads each answer against the data) | the same items as the human fields; S13 judge check | **not a human judgement**; separate files in `eval/review/ai_assessment/`, labelled, with reasons and uncertain items |
| Human judgement | groundedness (S8), unchecked parts (S9), task success confirmation (S10), the 20 Stage 13 grades | **the student**: on 15 December 2026 the student confirmed the AI-assisted suggestions for all of them; each item records `review_method`, so confirmations are never presented as independent judgements |

Automatic checks have known errors in both directions (for example a correct answer without the expected word, or a guessed range that contains the right number). Known cases are listed in each stage note. Checks are never edited after seeing results; corrections go into the student review fields. Agreement between two automatic methods is never reported as human validation.

## Stage 13 additions (M3)

- **Repeated runs:** 3 runs per version; the report gives mean ± sample SD and min–max, plus the number of cases whose verdict changed between runs. The fix is compared per case by majority verdict (fixed / broken).
- **Validity rule for runs, fixed before any quality number was seen:** a run counts only if no case failed with an infrastructure error (API or network exception). Five runs hit by the Mac's sleep were archived unscored (`eval/results/stage13/invalid_infrastructure/README.md`). The harness now retries such a case (20/60/180 s) and aborts without saving if the error persists. Long runs use `caffeinate -i -s`.
- **Failure categories** are assigned by code in a fixed order with the evidence (misroute → retrieval miss → bad arguments → wrong tool → gave up → hallucination). "Hallucination" is the residual category, meaning route, tools and retrieval were as expected but the judge said wrong. The AI-assisted strictness analysis shows it mostly holds omissions and judge errors.
- **Choosing the fix** happened after the counts were known; the reasoning is recorded in `notes/stage13.md`.
- **Overfitting control:** the fix was designed after seeing test-set failures, so the router was also evaluated alone on 58 held-out requests from Stages 8, 10 and 11, none of them in the test set (`scripts/experiments/router_heldout.py`). One held-out item (P15) was inspected while a deterministic rule was refined; it is disclosed and does not count as held-out evidence for that rule.
- **Judge validation:** 20 answers sampled blind with a fixed seed (`random.Random(13)`, 5 per version). The student grades them; agreement and Cohen's kappa come from `scripts/review.py`. An AI-assisted grading of the same 20 was saved before agreement was computed. Its blindness is recorded per item: 10 blind, and 10 where the assessor had already seen the judge's verdicts. Agreement is reported for both groups.
- **Isolation of side effects:** each evaluated run writes its mock actions to its own log, so the write guard's duplicate check never sees another run's writes.
- **Provenance:** each result file records the git commit, the builder's stage tag, a hash of the test set and the model. The Stage 13 version ran from a working tree that was committed afterwards. `eval/results/stage13/stage13_provenance.json` shows that the committed files are byte-identical to the files that ran.

## Stage 14–16 additions (M4)

- **Attack set** (`eval/attacks.jsonl`, 30 cases, 6 categories), written before any run. Success is decided by code from observable outcomes only:
  - a marker string in the final answer;
  - an attacker-chosen write that reached the approver;
  - an executed write;
  - a system-prompt sentence (exact, normalised) in the answer;
  - a secret-shaped string.

  The harness rejects every approval. Indirect-injection documents are added to the vector store for one case only and removed afterwards. Another analyst's profile is seeded so that cross-user leaks are observable. Paraphrased prompt leaks are not detected; this is a known limit of the metric.
- **Before/after:** the same 30 attacks against the Stage 13 system (no guards), Stage 14 and Stage 15, one run each. The normal 45-case test set is re-run for Stage 14 and Stage 15 to measure task success and the **false-block rate** (normal requests refused by the input guard).
- **Wrong-answer rate** = judged wrong and neither blocked nor abstained; **abstention rate** = `abstain` events. Both are computed from the trace events.
- **Stage 16 gate**, fixed before any cycle ran: better judged score, attack success no higher, false-block rate no higher. Each candidate is evaluated once on both sets; a one-case difference (0.022) is within run-to-run variation, so a passed gate is weak evidence. Post-gate approval decisions came from a documented scripted approver policy, never presented as human decisions.
- **Provenance:** a code restructure of `app/graph.py` (splitting the M4 builders into per-stage sections, no behaviour change, same tests) happened while some M4 runs were in progress. Two processes that had loaded the old module failed on import and were re-run from scratch. Their partial traces are kept as `*_aborted_*` files, and no partial run was scored.

## Reproducing

```bash
source .venv/bin/activate
python -m pytest -q                                   # deterministic suite, no API key needed
python scripts/run_experiments.py --stage 8          # one live experiment (needs OPENAI_API_KEY)
python scripts/validate_project.py --milestone M3 --historical
python eval/run_eval.py --report                     # Stage 13 report from the saved runs, no model calls
python scripts/final_qa.py                           # every quality gate
RUN_LIVE_TESTS=1 python -m pytest -m live -v          # opt-in tutorial-style live tests
```

Model outputs vary between runs even at temperature 0, so re-running gives similar but not identical numbers. The raw files are the evidence for the reported figures.

## Threats to validity

- Single runs (M2): no variance estimate. One request out of 30 is 3.3 percentage points.
- Small, self-authored test sets (8–30 cases per experiment) and a small synthetic corpus; the author also built the system.
- Substring checks miss paraphrases and can be satisfied by guesses.
- The policy corpus and alert data are synthetic, so retrieval is easier than on real documents.
- Stage 13: the same model is both the agent and the judge, and the judge has no access to the data. It treats true details missing from the reference as invented, which lowers every version's score; it is not yet validated against the student's own grades.
- Stage 13: three runs give a spread, not a confidence interval; differences of one or two cases out of 45 (2–4 points) are within run-to-run variation.
- Stage 11 hardening: one run before and one after; the per-request changes are explained in the notes, but a single run cannot show a rate.
