# Stage 12: Monitoring

## Limitation observed first

Until Stage 11, when a run went wrong you could not tell from any record which node, tool or retrieval caused it, or what it cost. The M2 experiments needed hand-written analysis of raw rows. For example, Stage 10 counted model calls per request, but there was no per-node time and no log of events such as replans.

## Concept and implementation

Monitoring works at two levels: live streaming of what each node does, and a persistent trace for every run.

- **`app/monitor.py` — `run_traced(graph, inputs, config, context, log)`** follows the tutorial starter: it streams with `stream_mode=["updates", "custom"]` and appends one JSON line per run with route, nodes, tool calls, events, tokens, latency, cost, status and answer. Additions:
  - a `TraceCollector` callback counts tokens for **every** model call, including structured-output routers and calls inside nested graphs that never appear as messages;
  - it records each node's duration, including `planner/executor/agent` inside subgraphs, which "find the slowest node" needs;
  - streaming with `subgraphs=True` plus a `values` stream gives events and the final state even for graphs without a checkpointer (used by Stage 13 for the Stage 3/5 versions);
  - interrupts are logged as status `interrupted` with the approval payload, and a resume is logged as its own run;
  - a step-budget stop keeps the thread valid, as in Stage 6.
  - Cost uses the same verified price table as all experiments.
- **Custom events** through `emit()`, which does nothing outside a running graph: `retrieval` from the `retrieve` node and the `search_policies` tool (sources, scores); `approval_requested` before the interrupt (emitted again on resume, so the trace shows the re-run) and `approval_decision` after it; `plan_created`, `step_executed`, `replan` and `plan_finished` (with reason `done`, `no_remaining_steps` or `step_cap`) from the planner. Retry events are not emitted, because the system has no retry loop until Stage 15; replans are the nearest equivalent. Security events come with Stage 14.
- **What is not logged:** the user id is stored only as a 12-character SHA-256 prefix; prompts, API keys, configs and environment variables are never written. A test checks this.
- **`eval/summary.py`** (tutorial name) reads a trace log and prints runs, error rate, p50/p95 latency (nearest rank), mean and total cost, top 3 tools, route and complexity distributions, the slowest node, the slowest top-level node, the nodes with most total time, the most expensive request, and errors.
- **`run.py --stage 12`** traces every request and every approval resume to `eval/traces.jsonl` (ignored by git) and prints a one-line trace summary after each run. `build_stage12_graph()` is the Stage 11 graph unchanged: monitoring wraps the graph, it does not rewire it.
- **LangSmith: BLOCKED (student credential).** No code change is needed: with `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in `.env`, every run is sent to LangSmith. `LANGSMITH_API_KEY` is empty in `.env`, so "find one of your runs in the LangSmith UI" could not be done. `python scripts/check_langsmith.py` reports the configuration without printing secrets and lists the three steps to enable it.

Diagrams: `diagrams/stage12.mmd` (the compiled graph, identical to Stage 11) and `diagrams/stage12_tracing_sequence.mmd`.

## Experiment

`python scripts/run_experiments.py --stage 12` ran the 30 Stage 10 requests through the traced Stage 12 system (memory nodes on, fresh thread per request). Outputs:
- the trace log `eval/traces/stage12_hybrid_20261109T101444Z.jsonl` (30 runs);
- `eval/results/stage12_live_20261109T101838Z.json` (+ `.md`);
- `eval/results/stage12_summary_20261109T101444Z.txt`.

Measured cost, from the traces: **USD 0.065**, 184 model calls, 135,614 tokens. Everything below comes from the trace log alone; nothing was re-run.

**`eval/summary.py` output (abridged)**

| Measure | Value |
|---|---|
| Runs / errors / interrupts | 30 / 0 / 0 |
| Latency p50 / p95 | 4.36 s / 23.91 s |
| Mean cost per run | USD 0.0022 (total 0.0653) |
| Top tools | `get_alert` 25, `search_policies` 11, `get_alerts_by_severity` 10 |
| Complexity distribution | simple 11, predictable 10, complex 9 (labels: 10 / 10 / 10) |
| Leaf nodes with most total time | `planner/executor/agent` 77.4 s, `planner/replanner` 33.0 s |
| Slowest top-level node | `planner`, 28.6 s in one run |

Mean latency by routed class: simple 3.6 s, predictable 4.6 s, complex 16.5 s. The p95 is set by planner runs.

**1. Slowest node.** Per execution, the slowest leaf node was one `planner/executor/agent` model call of 2.96 s, in C03 ("Compare ALT-002 and ALT-009 …"; 7 agent calls, run total 22.8 s). No single call is slow; the planner is slow because it makes many calls. Across all runs the executor's agent took 77 s and the replanner 33 s, more than every other node combined. The slowest top-level node was `planner` at 28.6 s, in the run below.

**2. Most expensive request.** C05, "Find all alerts in the data exfiltration category with their severities, and tell me the immediate actions our exfiltration playbook requires." It cost USD 0.0114, with 26,209 input and 1,787 output tokens, in 30.2 s. Its trace shows:
- `plan_created` with 6 steps; 5 `step_executed` and 4 `replan` events; `plan_finished` (`done`);
- 13 model calls in `planner/executor/agent` holding 21,644 input tokens (83% of the run), because each step's agent re-reads the request and earlier results;
- a tool log of 12 calls: `get_alerts_by_severity('high')` twice and `('critical')` once, three `search_policies` calls, three calls on alert IDs that do not exist (`get_alert('ALT-101')`, `('ALT-102')`, `('ALT-103')`: invented arguments, made after the first high-severity lookup), and finally the real alerts ALT-006, ALT-012 and ALT-019.

The cost comes from the planner's repeated per-step context and from guessing IDs before searching.

**3. One failure explained from its trace: P08**, "How long are PowerShell logs kept?" The trace shows `complexity: simple`, nodes `load_profile → classify_complexity → direct_answer → remember`, no tool calls and **no `retrieval` event**. The router classified a policy question as general knowledge, so the request never reached retrieval. The answer described generic Windows Event Log behaviour instead of the SOC's 180-day rule. The cause is a misroute, not a retrieval miss and not a model knowledge gap; the trace alone separates these three.

Two more failures under the automatic Stage 10 checks:
- **C09:** the trace's tool calls are only `get_alerts_by_severity('high')` (twice), never `critical`, so the agent missed ALT-015 and concluded "No successful sign-in after failures". This is the tool-coverage gap seen in Stage 10.
- **C10:** the answer is substantively right (420 MB exceeds the 100 MB threshold; the privacy officer is informed within 24 hours) but does not list the alert ID the request asked for, so the check fails it.

## Comparison with Stage 11

The system's behaviour is unchanged; its runs are now explainable from the log. M2's questions such as "where does the hybrid spend its time?" can now be answered with `python eval/summary.py <log>`. Automatic success on this run was 27/30 vs 28/30 for the Stage 10 hybrid without memory, a difference of one request in one run each.

## Test evidence

`tests/test_stage12.py` (10 tests, fake model):
- the tutorial test (status `ok`, nodes, latency > 0, one log line);
- every model call counted, including structured ones, with cost;
- retrieval events with their subgraph location;
- an interrupted run and its resume both logged, with approval, plan and decision events and nested node timings;
- a hashed user and no secrets in the log;
- errors are logged, not hidden;
- a graph without a checkpointer is traced;
- `emit` outside a graph is a no-op;
- the interrupt signal is not counted as a node error;
- summary statistics (percentiles, error rate, top tools, slowest node, most expensive run).

`tests/test_experiments_m2.py` runs the experiment offline.

## Reflections (AI-assisted drafts for the student to confirm or rewrite)

1. **Which three numbers would you put on a production dashboard?** p95 latency, because the tail (23.9 s here) is what analysts feel and it exposes slow architectures like the planner; error-and-interrupt rate, because failures and pending approvals need attention; and cost per request (USD 0.0022 mean, 0.0114 max here), because cost scales with traffic and spikes reveal looping or guessing. Next to them I would track the misroute signal: requests answered on the direct path that mention alert IDs or policies, since P08-type misroutes are silent.
2. **What must never be written to a trace log?** Secrets (API keys, tokens, passwords, connection strings), raw personal data (here the user id is hashed), full system prompts and configs, and any untrusted content that could be replayed as instructions later. A trace store is also an attack surface: it outlives the session and is read by tools and people with broad access. In a real SOC, real alert payloads would need the same retention and access controls as the alerts themselves. This project logs synthetic data only.

## Limitations

- One run; the 30 requests are Stage 10's set.
- LangSmith is not connected (missing API key); the JSONL trace is the only persistent trace.
- Node durations are wall-clock times of callback start and end; nested durations overlap their parents, so only leaf nodes are compared.
- `emit()` swallows emission errors by design, so a broken event would disappear silently. Tests check that the expected events appear.
