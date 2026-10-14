# Stage 2: Sequential Workflow

## Concept and implementation

Stage 2 adds a developer-defined sequence: `START → analyze → generate → review → END`. The shared `State` carries `analysis` and `draft` between nodes. `review` writes the final `AIMessage` to the `messages` field. The graph uses ordinary edges; every request follows this path.

Prompts are adapted to cybersecurity investigations. The review prompt checks clarity and unsupported claims but explicitly cannot verify local alert records that were not supplied to it.

## Experiment

`eval/stage02_questions.json` defines ten fixed inputs and a 1–5 quality rubric. The same inputs are intended for Stage 1 and Stage 2. `eval/results/stage02.json` records that the live comparison is blocked because no API key is configured. Quality, latency, token usage, answers, and comparative scores are not measured; no values are estimated or fabricated. Three model calls are structurally present in Stage 2, but actual latency/token cost was not observed.

## Test evidence

`tests/test_stage02.py`: 2 passed. The fake-model invocation verifies `analysis` and `draft` propagation and the final message. A streamed run verifies `analyze → generate → review`. Combined Stage 1 and Stage 2 tests: 4 passed. These are deterministic mocked tests, not live model tests.

## Reflections for student review

1. **Which state fields does `review` read and write?** It reads `draft` and writes a new item to `messages`. It does not independently validate the draft against alert records or an external evidence source.
2. **Name one request where the fixed path is the wrong path.** A direct severity/count lookup should eventually use deterministic alert-data tools instead of three LLM calls. A general definition may also not need a separate analyze/generate/review sequence.
3. **Can review verify unavailable alert data?** No. It can critique wording and obvious unsupported claims, but absent source data it cannot independently establish whether an alert ID, severity, or event detail is true.

## Observed limitation

Verified in the compiled graph and tests: every request visits all three nodes in order. Live answer consistency, quality improvement, extra latency, and token use remain unobserved. The workflow still has no alert-data tool.

## Remaining work

Configure an API key, run both versions on the exact ten inputs, record raw answers/latency/token metadata where supplied, and have the student review all subjective scores and reflections.
