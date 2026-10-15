# Stage 4: Tool Calling

## Concept and implementation

Three `@tool` functions read the synthetic JSON dataset: `get_alert(alert_id)`, `get_alert_statistics(severity=None)`, and `get_host_alerts(hostname)`. Pydantic `AlertRecord`/`AlertDataset` models validate the dataset, enforce at least 15 records, unique alert IDs, valid categories/severities/statuses, synthetic labeling, and documentation-reserved IPs. Tool inputs are checked and failures return explicit error objects. All tools are read-only.

The Stage 3 classifier remains in front of the tool workflow. Alert explanation, severity, statistics, and investigation intents enter a model with bound tools; general concept requests use the general branch. `ToolNode` executes calls and returns `ToolMessage` observations. The Stage 4 edge is intentionally `tools → final_answer → END`, not `tools → tool_agent`.

## Experiment

`eval/stage04_requests.json` (four private-data prompts from Stage 1 plus one sequential request) was run once live. Raw results: `eval/results/stage04_live_20261015T173147Z.json`.

| Metric | Value |
|---|---|
| Mean latency | 3.641 s |
| Tool calls | 5 (one per request) |
| Expected tool selected, single-lookup requests | 4 / 4 |
| Tokens (excl. classifier, whose usage is not exposed) | 2,697 |

- S4-Q1–Q3 returned record-grounded answers (ALT-001 details; ALT-002 = high; 4 critical alerts), which Stage 1 could not answer.
- **One-round limitation observed (S4-MULTI):** `get_alert(ALT-001)` was called, then the run ended with "Next, I will search for other alerts on the same host 'SYNTH-WS-001' to determine if there is a repeated pattern." `get_host_alerts` was never called.
- S4-Q4: the answer said ALT-003 "involved communication … to external destination IP 203.0.113.52". The record only has a `destination_ip` field on a quarantined-signature alert; the expected answer was "not established". Flagged for student review as a possible unsupported claim.

`task_success` is left for student review.

## Test evidence

`tests/test_stage04.py`: 5 passed. This includes dataset validation, timezone-aware timestamps, rejection of non-reserved IPs, known/unknown/malformed alert IDs, invalid severity/hostname arguments, expected alert statistics/host lookup, and a graph test proving the expected `ToolMessage` appears after one call. The streamed node order is `classify → tool_agent → tools → final_answer`; the mocked tool agent is called once. These are deterministic tests, not a live LLM experiment.

## Reflections for student review

1. **What happens if a tool docstring is poor?** The model uses tool names, argument schemas, and descriptions to choose tools and fill arguments. A vague or misleading docstring can cause missed or incorrect calls. This effect is plausible from the model/tool interface but has not been experimentally measured here.
2. **Why test tools without an LLM?** The tools are deterministic Python functions. Independent tests verify dataset/schema logic and input handling cheaply, isolating tool defects from model variability and API availability.
3. **What does the two-round request expose?** Stage 4 executes one model-produced tool-call batch. After `ToolNode`, control goes to a plain final-answer node and ends. The model does not inspect the tool result and request a follow-up tool through the graph. The live S4-MULTI run showed exactly this: it announced the next lookup but the graph ended. Stage 5 adds that loop.

## Remaining work

Student: rate `task_success` for the five rows (decide on S4-Q4) and confirm reflections.
