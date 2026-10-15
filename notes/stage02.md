# Stage 2: Sequential Workflow

## Concept and implementation

Stage 2 adds a developer-defined sequence: `START → analyze → generate → review → END`. The shared `State` carries `analysis` and `draft` between nodes. `review` writes the final `AIMessage` to the `messages` field. The graph uses ordinary edges; every request follows this path.

Prompts are adapted to cybersecurity investigations. The review prompt checks clarity and unsupported claims but explicitly cannot verify local alert records that were not supplied to it.

## Experiment

The same ten inputs (`eval/stage02_questions.json`) were run once live on Stage 1 and Stage 2. Raw results: `eval/results/stage02_live_20261015T171056Z.json`.

| Version | Mean latency (s) | Total tokens | Model calls/request | Mean quality (1–5) |
|---|---:|---:|---:|---|
| Stage 1 | 2.135 | 1,976 | 1 | pending student review |
| Stage 2 | 4.312 | 5,155 | 3 | pending student review |

Stage 2 cost ×2.02 latency and ×2.61 tokens. Token metadata was complete for all 20 rows. Quality scores use the 1–5 rubric in the questions file and are left `null` for the student; after scoring, regenerate the table with `python scripts/run_experiments.py --summarize-file eval/results/stage02_live_20261015T171056Z.json`.

## Test evidence

`tests/test_stage02.py`: 2 passed. The fake-model invocation verifies `analysis` and `draft` propagation and the final message. A streamed run verifies `analyze → generate → review`. Combined Stage 1 and Stage 2 tests: 4 passed. These are deterministic mocked tests, not live model tests.

## Reflections for student review

1. **Which state fields does `review` read and write?** It reads `draft` and writes a new item to `messages`. It does not independently validate the draft against alert records or an external evidence source.
2. **Name one request where the fixed path is the wrong path.** A direct severity/count lookup should eventually use deterministic alert-data tools instead of three LLM calls. A general definition may also not need a separate analyze/generate/review sequence.
3. **Can review verify unavailable alert data?** No. It can critique wording and obvious unsupported claims, but absent source data it cannot independently establish whether an alert ID, severity, or event detail is true.

## Observed limitation

Every request visits all three nodes, so every request pays ~3 model calls even for simple lookups. Neither stage has data access, so the review step cannot make data-dependent answers grounded. Whether the extra cost improves quality depends on the student's rubric scores.

## Remaining work

Student: assign 1–5 quality scores to the 20 rows and confirm the reflections.
