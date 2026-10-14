# Stage 5: ReAct Agent Loop

## Concept and implementation

Stage 5 adds the `tools → agent` edge to the Stage 4 pattern. The agent can now inspect a `ToolMessage`, choose another read-only tool, and repeat until it responds without a tool call. The handwritten graph retains the Stage 3 structured intent router; general questions take the general branch, and alert-oriented requests enter the ReAct loop. It includes five read-only tools and an explicit recursion limit. `invoke_stage05()` catches `GraphRecursionError` and returns a clear incomplete-run message plus an error status rather than reporting success.

`build_prebuilt_agent(model)` uses LangChain's `create_agent(model, tools=TOOLS)` internally and only as a comparison. The handwritten graph remains the application implementation. Mermaid files for both graphs were generated from the installed API with a fake model; no live model was involved.

The synthetic fixture now contains deterministic shared indicators: ALT-001 and ALT-016 share a PowerShell-pattern indicator. This makes `get_related_alerts` behavior testable without asserting a real-world relationship.

## Experiment

`eval/stage05_requests.json` defines ten tasks for Stage 4, the handwritten Stage 5 graph, and the prebuilt `create_agent` comparison, with an explicit task-success rubric and multiple required sequential calls. `scripts/run_experiments.py` writes per-version success-review fields, tool-call counts/order, latency, available token metadata, and comparison tables. `eval/results/stage05.json` records that live evaluation is blocked by the missing API key. No success rates, tool-call totals, token counts, latency, or unnecessary-call observations are claimed. The question of unnecessary live tool usage is unassessed, not “none observed.”

## Test evidence

`tests/test_stage05.py`: 4 passed. A deterministic model makes two sequential tool calls (`get_alert`, then `get_related_alerts`) and terminates after observing two `ToolMessage`s. A controlled always-calls fake verifies the recursion-limit failure path. The additional severity/related tools return deterministic results, and the prebuilt `create_agent` graph compiles with `FakeListChatModel`. These are mocked/structural checks, not live model experiments.

## Reflections for student review

1. **Which single edge turned the workflow into an agent?** `tools → agent` sends the tool observation back to the model, which can decide whether another action is needed or whether to finish.
2. **What should happen when the step budget runs out mid-task?** The system should state that the task is incomplete, avoid presenting an unverified conclusion, and expose the limit error for the caller. The implementation returns this explicit message and `error="recursion_limit"`.
3. **Is `recursion_limit` a cost control, a safety control, or both?** Both: it caps graph steps and therefore constrains repeated model/tool work, while also preventing an unbounded loop. It does not replace tool authorization, argument validation, or monetary/token budgets.
4. **How does Stage 5 improve on Stage 4?** It can use a result to select a later tool call. Stage 4 routes from its one tool batch to a final answer and ends; Stage 5 loops back to the model. The improvement is architectural and tested with controlled calls; live success-rate improvement is unmeasured.
5. **How does `create_agent` compare?** It builds a similar model/tools loop with less explicit wiring, but the hand-built graph makes the router, loop, and stopping behavior visible and independently testable. The local graph structures compile; comparative live quality/cost is not measured.

## Remaining work

Run the ten requests through both versions after configuring credentials, record actual trajectories/tool calls/latency/token metadata, inspect unnecessary calls honestly, and have the student review labels/reflections. Confirm both diagrams and answers are understood before the defence.
