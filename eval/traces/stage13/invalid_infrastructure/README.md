# Excluded Stage 13 runs (infrastructure failure)

These runs are kept as evidence but are **not** part of the evaluation.

**Rule:** a run counts only if no case failed with an infrastructure error, meaning an exception of the model API or the network (for example `OpenAIConnectionError`). Such an error says nothing about the system under test. The rule is about data validity and was applied before looking at any quality metric of these runs. Since this incident, `eval/run_eval.py` retries such a case with backoff (20/60/180 s) and, if it keeps failing, aborts the run without saving it.

**What happened (2026-11-09):** the evaluation started at 13:26 (+03). `stage03` runs 1–3, `stage05` runs 1–3 and `stage10` run 1 completed with 0 errors. The Mac then went to sleep. The power log (`pmset -g log`) shows "Entering Sleep" at 13:51:51, followed by repeated brief DarkWake/Sleep cycles until about 20:00. During the dark wakes the process ran for a few seconds without a usable network:

| Run | Cases with `OpenAIConnectionError` | Status |
|---|---:|---|
| `stage10_run2` | 15 / 45 | excluded, re-run |
| `stage10_run3` | 45 / 45 | excluded, re-run |
| `stage12_run1` | 45 / 45 | excluded, re-run |
| `stage12_run2` | 29 / 45 | excluded, re-run |
| `stage12_run3` | unfinished (stopped by hand at 20:16; trace only) | excluded, re-run |

The traces are in `eval/traces/stage13/invalid_infrastructure/`.

**Cost:** these runs' calls that did complete cost money, but their ledger entries could not record it (usage was incomplete). A correction entry in `eval/results/cost_ledger.json` adds an **upper bound of USD 0.17**. It is computed from the per-call token counts in the traces at the uncached input price, plus the judge calls at the mean judge cost per call of the valid runs, plus at most about USD 0.006 for the unfinished run's judge calls. This one figure is an estimate, labelled as such; all other ledger figures are measured.

The re-runs were started under macOS `caffeinate -i -s`, which prevents idle sleep only while that process runs.
