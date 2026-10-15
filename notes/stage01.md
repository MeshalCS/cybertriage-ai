# Stage 1: Single LLM Node

## Concept and implementation

The graph is `START → model → END`. `State` is a `TypedDict`; its `messages` field uses LangGraph's `add_messages` reducer. `call_model` returns only the new AI message, and `build_graph()` compiles the single-node graph. Model construction is lazy so importing or compiling the graph does not require an API key; an actual live request requires `OPENAI_API_KEY`.

The LLM does not receive `data/alerts.json`. Therefore it has no reliable path to private alert records in this stage. All dataset records are synthetic; the application must not describe them as real incidents.

## Experiment

Five cybersecurity questions and a separate-invocation memory check (`eval/stage01_questions.json`) were run once live with `gpt-4.1-mini`. Raw results: `eval/results/stage01_live_20261015T170449Z.json`.

| Metric | Value |
|---|---|
| Mean latency (5 questions) | 2.395 s |
| Total tokens (5 questions) | 880 |

- S1-Q1 (general PowerShell concept): long, general answer (615 tokens, 7.41 s).
- S1-Q2–Q5 (ALT-001, ALT-002, local critical count, ALT-003): every answer was a clarification request, e.g. "Could you please specify the context or system where you encountered the alert 'ALT-001'?" No alert facts were invented, and none of the data-dependent questions were answered.
- Memory test: first invocation "Hello Sara! How can I assist you today?"; fresh invocation "You haven't given me a name. Would you like to give me one?" No cross-run memory. Token usage for these two calls was not preserved in the original record.

`correctness` and `unsupported_claims` per row are left for student review.

## Test evidence

`tests/test_stage01.py`: 2 passed. The compile test needs no credentials; the invocation test replaces the model with a deterministic fake and verifies the human and AI messages remain in state. Live behaviour is recorded separately in the experiment above.

## Reflections for student review

1. **Why return a message update instead of the complete list?** The node returns only the message it created. The `add_messages` reducer merges this update into the existing conversation history. Returning the whole history would repeat unchanged data and risks duplicating updates; node outputs are intended as state updates.
2. **What if `messages` had no reducer?** The default behavior for a field without a reducer is replacement. Returning only the AI message would replace the user's message rather than append to it.
3. **Which five questions were wrong, and why could the model not know the answer?** In the live run, S1-Q2–Q5 (ALT-001, ALT-002, the local critical count, ALT-003) were not answered: the model asked for clarification each time. Those questions require the local JSON dataset, which the Stage 1 model node never receives. Only the general concept question (S1-Q1) was answered.
4. **What does the reducer do?** It defines how a field combines a node's returned update with the existing state. `add_messages` appends new messages and handles message IDs/updates according to LangGraph message semantics.
5. **Why can an LLM without tools not reliably access private alerts?** Model parameters are not a live connection to local files. Without a tool or retrieval path, the model only sees the prompt and supplied conversation; it must not be treated as having read the JSON file.

## Observed limitation

Observed live: the model could not answer any of the four data-dependent questions because Stage 1 has no tool, retrieval node, or dataset content. In this run it asked for clarification rather than hallucinating; that behaviour is not guaranteed on other runs. The memory test confirmed that a new invocation starts fresh, because the graph has no checkpointer.

## Remaining work

Student: score `correctness`/`unsupported_claims` per row and confirm the reflections match your own observations.
