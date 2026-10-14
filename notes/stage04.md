# Stage 4: Tool Calling

## Concept and implementation

Three `@tool` functions read the synthetic JSON dataset: `get_alert(alert_id)`, `get_alert_statistics(severity=None)`, and `get_host_alerts(hostname)`. Pydantic `AlertRecord`/`AlertDataset` models validate the dataset, enforce at least 15 records, unique alert IDs, valid categories/severities/statuses, synthetic labeling, and documentation-reserved IPs. Tool inputs are checked and failures return explicit error objects. All tools are read-only.

The Stage 3 classifier remains in front of the tool workflow. Alert explanation, severity, statistics, and investigation intents enter a model with bound tools; general concept requests use the general branch. `ToolNode` executes calls and returns `ToolMessage` observations. The Stage 4 edge is intentionally `tools → final_answer → END`, not `tools → tool_agent`.

## Experiment

`eval/stage04_requests.json` contains the four private-data prompts from the Stage 1 set and a request requiring a second tool call based on the first result. The success rubric requires evidence-correct output and requires a sequential second lookup for the multi-step case. `eval/results/stage04.json` records the missing API key; no model-selected tool calls, answers, success scores, latency, or token counts are claimed.

## Test evidence

`tests/test_stage04.py`: 5 passed. This includes dataset validation, timezone-aware timestamps, rejection of non-reserved IPs, known/unknown/malformed alert IDs, invalid severity/hostname arguments, expected alert statistics/host lookup, and a graph test proving the expected `ToolMessage` appears after one call. The streamed node order is `classify → tool_agent → tools → final_answer`; the mocked tool agent is called once. These are deterministic tests, not a live LLM experiment.

## Reflections for student review

1. **What happens if a tool docstring is poor?** The model uses tool names, argument schemas, and descriptions to choose tools and fill arguments. A vague or misleading docstring can cause missed or incorrect calls. This effect is plausible from the model/tool interface but has not been experimentally measured here.
2. **Why test tools without an LLM?** The tools are deterministic Python functions. Independent tests verify dataset/schema logic and input handling cheaply, isolating tool defects from model variability and API availability.
3. **What does the two-round request expose?** Stage 4 executes one model-produced tool-call batch. After `ToolNode`, control goes to a plain final-answer node and ends. The model does not inspect the tool result and request a follow-up tool through the graph. Stage 5 adds that loop.

## Remaining work

Configure an API key and run the listed prompts; save actual tool trajectories, answers, token metadata, and latency. Inspect the live multi-step result without forcing success. Review the reflections and experimental rubric before submission.
