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
| Human judgement | groundedness (S8), unchecked parts (S9), task success confirmation (S10) | **the student**; fields stay `null` until reviewed |

Automatic checks have known errors in both directions (for example a correct answer without the expected word, or a guessed range that contains the right number). Known cases are listed in each stage note. Checks are never edited after seeing results; corrections go into the student review fields. Agreement between two automatic methods is never reported as human validation.

## Reproducing

```bash
source .venv/bin/activate
python -m pytest -q                                   # deterministic suite, no API key needed
python scripts/run_experiments.py --stage 8          # one live experiment (needs OPENAI_API_KEY)
python scripts/validate_project.py --milestone M2 --historical
RUN_LIVE_TESTS=1 python -m pytest -m live -v          # opt-in tutorial-style live tests
```

Model outputs vary between runs even at temperature 0, so re-running gives similar but not identical numbers. The raw files are the evidence for the reported figures.

## Threats to validity

- Single runs (M2): no variance estimate. One request out of 30 is 3.3 percentage points.
- Small, self-authored test sets (8–30 cases per experiment) and a small synthetic corpus; the author also built the system.
- Substring checks miss paraphrases and can be satisfied by guesses.
- The policy corpus and alert data are synthetic, so retrieval is easier than on real documents.
