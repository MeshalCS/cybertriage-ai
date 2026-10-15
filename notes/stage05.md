# Stage 5: ReAct Agent Loop

## Concept and implementation

Stage 5 adds the `tools → agent` edge to the Stage 4 pattern. The agent can now inspect a `ToolMessage`, choose another read-only tool, and repeat until it responds without a tool call. The handwritten graph retains the Stage 3 structured intent router; general questions take the general branch, and alert-oriented requests enter the ReAct loop. It includes five read-only tools and an explicit recursion limit. `invoke_stage05()` catches `GraphRecursionError` and returns a clear incomplete-run message plus an error status rather than reporting success.

`build_prebuilt_agent(model)` uses LangChain's `create_agent(model, tools=TOOLS)` internally and only as a comparison. The handwritten graph remains the application implementation. Mermaid files for both graphs were generated from the installed API with a fake model; no live model was involved.

The synthetic fixture now contains deterministic shared indicators: ALT-001 and ALT-016 share a PowerShell-pattern indicator. This makes `get_related_alerts` behavior testable without asserting a real-world relationship.

## Experiment

Ten multi-step requests (`eval/stage05_requests.json`) were run once live on the Stage 4 graph, the handwritten Stage 5 graph, and `create_agent` (recursion limit 12). Raw results: `eval/results/stage05_live_20261015T173344Z.json`.

| Version | Mean latency (s) | Tool calls | Matched expected tool set | Errors / limit hits | Tokens |
|---|---:|---:|---:|---:|---:|
| Stage 4 | 3.671 | 13 | 1/10 | 0 / 0 | 6,792 (excl. classifier) |
| Stage 5 handwritten | 3.891 | 20 | 6/10 | 0 / 0 | 14,169 (excl. classifier) |
| `create_agent` | 3.019 | 21 | 6/10 | 0 / 0 | 13,663 (complete) |

- Stage 4 frequently stopped after the first lookup and announced a step it could not take (M01, M08).
- Stage 5 completed the planned second lookup on M01, M02, M05, M07, M08, M09. On M04 a single `get_alerts_by_severity` call was enough to report 3 open high-severity alerts, which matches the dataset.
- Deviations from the planned tool list (extra calls): Stage 4 = 2, Stage 5 = 3, `create_agent` = 4. Some are reasonable (M03 compares two alerts, so two `get_alert` calls are needed). Others are redundant (M06: Stage 5 called `get_alert` with a hostname).
- **M10 failed in both loop agents:** each passed the hostname `SYNTH-ID-001` as an `alert_id`, received a format-validation error, and asked the user for an alert ID instead of trying `get_host_alerts`.
- No live run hit the recursion limit; limit handling is covered by `test_recursion_limit_returns_explicit_failure`.

`task_success` (30 rows) is left for student review.

## Test evidence

`tests/test_stage05.py`: 4 passed. A deterministic model makes two sequential tool calls (`get_alert`, then `get_related_alerts`) and terminates after observing two `ToolMessage`s. A controlled always-calls fake verifies the recursion-limit failure path. The additional severity/related tools return deterministic results, and the prebuilt `create_agent` graph compiles with `FakeListChatModel`. These are mocked/structural checks, not live model experiments.

## Reflections for student review

1. **Which single edge turned the workflow into an agent?** `tools → agent` sends the tool observation back to the model, which can decide whether another action is needed or whether to finish.
2. **What should happen when the step budget runs out mid-task?** The system should state that the task is incomplete, avoid presenting an unverified conclusion, and expose the limit error for the caller. The implementation returns this explicit message and `error="recursion_limit"`.
3. **Is `recursion_limit` a cost control, a safety control, or both?** Both: it caps graph steps and therefore constrains repeated model/tool work, while also preventing an unbounded loop. It does not replace tool authorization, argument validation, or monetary/token budgets.
4. **How does Stage 5 improve on Stage 4?** It can use a result to select a later tool call. Stage 4 routes from its one tool batch to a final answer and ends; Stage 5 loops back to the model. In the live run, Stage 5 matched the planned tool set on 6/10 requests vs 1/10 for Stage 4, at the cost of more tool calls (20 vs 13) and +0.22 s mean latency.
5. **How does `create_agent` compare?** It builds a similar model/tools loop with less explicit wiring, but the hand-built graph makes the router, loop, and stopping behavior visible and independently testable. Live: same 6/10 tool-set match and similar call counts (21 vs 20); `create_agent` was 0.87 s faster on average, partly because it has no classifier step. Both failed M10 the same way.

## Remaining work

Student: rate `task_success` for the 30 rows and confirm reflections and diagrams before the defence.
