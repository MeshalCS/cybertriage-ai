# Stage 1: Single LLM Node

## Concept and implementation

The graph is `START → model → END`. `State` is a `TypedDict`; its `messages` field uses LangGraph's `add_messages` reducer. `call_model` returns only the new AI message, and `build_graph()` compiles the single-node graph. Model construction is lazy so importing or compiling the graph does not require an API key; an actual live request requires `OPENAI_API_KEY`.

The LLM does not receive `data/alerts.json`. Therefore it has no reliable path to private alert records in this stage. All dataset records are synthetic; the application must not describe them as real incidents.

## Experiment

Five cybersecurity questions and a separate-invocation memory check are listed in `eval/stage01_questions.json`. Actual responses and correctness are not recorded because no `OPENAI_API_KEY` is configured. `eval/results/stage01.json` records this blocker with an empty result list. The expected answers in the question bank are test criteria, not observed results.

## Test evidence

`tests/test_stage01.py`: 2 passed. The compile test needs no credentials; the invocation test replaces the model with a deterministic fake and verifies the human and AI messages remain in state. No live LLM execution has been tested.

## Reflections for student review

1. **Why return a message update instead of the complete list?** The node returns only the message it created. The `add_messages` reducer merges this update into the existing conversation history. Returning the whole history would repeat unchanged data and risks duplicating updates; node outputs are intended as state updates.
2. **What if `messages` had no reducer?** The default behavior for a field without a reducer is replacement. Returning only the AI message would replace the user's message rather than append to it.
3. **Which five questions were wrong, and why could the model not know the answer?** No live responses were obtained, so it is not possible to identify wrong answers. Questions about ALT-001/002/003 and local alert counts require access to the local JSON dataset, which the Stage 1 model node does not have. Review this answer after running the live experiment.
4. **What does the reducer do?** It defines how a field combines a node's returned update with the existing state. `add_messages` appends new messages and handles message IDs/updates according to LangGraph message semantics.
5. **Why can an LLM without tools not reliably access private alerts?** Model parameters are not a live connection to local files. Without a tool or retrieval path, the model only sees the prompt and supplied conversation; it must not be treated as having read the JSON file.

## Observed limitation

Verified in code: there is no tool, retrieval node, or dataset content supplied to the model in Stage 1. Live hallucination behavior and cross-invocation memory behavior remain unobserved because credentials are unavailable. A new graph invocation also starts with fresh input because this graph has no checkpointer.

## Remaining work

Configure `OPENAI_API_KEY`, run the five prompts and separate-run test, fill raw results with actual responses and measurements, and review the subjective correctness/unsupported-claim ratings. Confirm the reflections match your own observations before submission.
