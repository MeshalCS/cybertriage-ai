# Stage 10: Hybrid Architecture

## Limitation observed first

No single architecture fits every request. Stage 9 showed the planner costs 2.2× the tokens and 2.9× the latency of the plain loop on long requests. Stage 1 showed a direct LLM cannot answer anything that needs alert data. The planner is too slow for "What is the severity of ALT-002?", and a direct answer is too weak for a triage report.

## Concept and implementation

Architecture selection is a testable hypothesis: route each request class to the cheapest architecture that solves it. Each architecture is a separate compiled subgraph, added to the hybrid graph as a node.

- **Complexity router** (`app/nodes.py`): `Complexity(level: simple | predictable | complex)` with structured output; `classify_complexity(state)` returns `{"complexity": level}`, the tutorial's signature. The level descriptions are written for the SOC domain: simple = concept or conversation; predictable = one lookup or one policy question; complex = several dependent steps, alert data combined with policy, or per-item reports.
- **Architectures** (`app/graph.py`):
  - `build_direct_graph()`: one LLM call, no tools.
  - `build_workflow_graph()`: the deterministic workflow. The six-intent router sends policy questions to retrieve → grounded_answer (Stage 8), data questions to **one** tool round → answer (Stage 4 pattern, with all read tools), and general questions to a plain answer. The code fixes which steps run; there are no loops.
  - `build_agent_graph()`: the Stage 5 ReAct loop with all read tools.
  - `build_planner_subgraph()`: the Stage 9 planner.
- **Hybrid**: `build_hybrid_graph()` is `START → load_profile → classify_complexity → {direct_answer | workflow | planner} → remember → END`, with the subgraphs as nodes. `build_stage10_graph()` is the version with checkpointer and store. `build_architecture_versions()` returns the four systems compared below (no memory nodes, single-turn).
- **Subgraph I/O views** (`app/state.py`): `ArchitectureInput` (messages, profile) and `ArchitectureOutput` (messages, intent, retrieved_docs, plan). These are not new state classes: the subgraphs run on `State`. A probe on LangGraph 1.2.12 showed that a shared-state subgraph used as a node returns its whole final value for every field, so the parent appended `operator.add` fields a second time (`past_steps`, `model_usage`). The views keep those fields inside the subgraph. A regression test runs two planner requests on one thread and checks that nothing is duplicated.
- New state field: `complexity: str`.

Diagrams: `diagrams/stage10.mmd` (compiled with `xray`, subgraphs expanded), `diagrams/stage10_top_level.mmd`, `diagrams/stage10_architectures_class.mmd`.

## Experiment (headline)

`python scripts/run_experiments.py --stage 10` → `eval/results/stage10_live_20261109T094240Z.json` (+ `.md`). Model `gpt-4.1-mini`, one run, the same 30 requests (`eval/stage10_requests.json`, 10 per class) on all four versions = 120 runs. 314 model calls, 221,068 tokens, measured cost **USD 0.110**. Task success is an **automatic** check: every listed fact from `data/alerts.json` / `data/policies/` must appear in the answer. A `task_success_student` field is kept per row for review. Cost = measured tokens × the OpenAI list price checked on 2026-11-09.

| Version | Task success (auto) | Simple | Predictable | Complex | Mean tokens / request | Mean latency (s) | Cost per 1,000 requests (USD) | Mean model calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Direct LLM | 11/30 (37%) | 10/10 | 1/10 | 0/10 | 229 | 1.73 | 0.26 | 1.00 |
| Workflow only | 26/30 (87%) | 10/10 | 10/10 | 6/10 | 1,298 | 3.18 | 0.73 | 2.53 |
| Agent only | 27/30 (90%) | 9/10 | 10/10 | 8/10 | 2,414 | 2.72 | 0.98 | 2.20 |
| **Hybrid** | **28/30 (93%)** | 10/10 | 10/10 | 8/10 | 3,429 | 6.44 | 1.69 | 4.73 |

![Task success vs cost](figures/stage10_success_vs_cost.svg)

Mean tokens and latency per request, by class:

| Version | Simple | Predictable | Complex |
|---|---|---|---|
| Direct | 218 tok · 1.9 s | 166 tok · 1.2 s | 302 tok · 2.1 s |
| Workflow | 507 tok · 2.3 s | 1,104 tok · 2.9 s | 2,283 tok · 4.4 s |
| Agent | 1,160 tok · 2.1 s | 1,270 tok · 1.9 s | 4,811 tok · 4.1 s |
| Hybrid | 438 tok · 2.4 s | 1,320 tok · 4.1 s | 8,528 tok · 12.9 s |

**Routing.** The complexity router labelled 29/30 requests as written. The one misroute, C04 (complex: open medium alerts with hosts plus the triage SLA), went to the workflow and still succeeded, with 2,832 tokens instead of the planner's mean of 8,528.

**Where each version failed** (from the raw answers):

- *Direct* answered every concept question but could not look anything up. Its only data "success", P09, is a generic guess ("such as 15 to 30 minutes") that happens to contain the policy's "30 minutes"; see the check errors below.
- *Workflow* failed 4 complex requests that need more than one round: C02 answered only the policy part; C07 listed hosts but not alert IDs; C05 and C09 missed alerts.
- *All loop-based versions* missed critical alerts in C05 (exfiltration alerts) and C09 (brute-force alerts). There is no "alerts by category" tool, so the agents filtered by severity, looked only at high-severity alerts, and then concluded from incomplete evidence. For example, the agent on C09: "no alert explicitly states a successful sign-in after failures"; ALT-015, a critical alert, does. This is a tool-coverage gap; Stage 13's failure analysis returns to it.
- *Hybrid* failed only C08, which passed in the workflow and agent versions: the planner's final answer did not restate ALT-005's host.

**Known errors of the automatic check** (the checks were written before the run and are not changed after seeing results; these rows are flagged for the student's review field):

- False negative, S02 agent: "collects, aggregates, and analyzes security data…" is a correct description of a SIEM but lacks the word "log" that the check requires.
- Possible false negative, C08 hybrid: the request says "retrieve it" but never asks for the host, so omitting `SYNTH-SRV-002` may not be a task failure.
- False positive, P09 direct: a guessed range "15 to 30 minutes" passes the check for the policy's 30 minutes.

If the student agrees with all three, direct drops to 10/30 and agent and hybrid each gain one (28/30 and 29/30). Either way the quality gap between agent and hybrid is one or two requests out of 30, from one run.

**Which version gives the best reliability for the cost?** On this set the hybrid had the highest automatic success rate, but it was also the most expensive (1.7× the agent's cost, 2.3× the workflow's) and the slowest (2.4× the agent's latency). Its routing saved money where it was meant to: simple requests cost 438 tokens vs 1,160 in the agent. The planner path then spent it back: complex requests cost 8,528 tokens and 12.9 s vs 4,811 tokens and 4.1 s in the agent, with the same 8/10 success. **Measured conclusion:** the agent-only system gives the best reliability for its cost here (90% at USD 0.98 per 1,000 requests and the lowest latency after the direct LLM). The workflow is the cheapest acceptable option (87% at USD 0.73) if complex requests are rare. **Hypothesis, not measured:** a hybrid that sends complex requests to the ReAct agent instead of the planner would keep the cheap simple path and the agent's complex-request performance.

## Comparison with Stage 9

Stage 9 sent every multi-step `investigation` request to the planner. Stage 10 makes the choice explicit and measurable: a separate router decides the architecture, simple and predictable requests stop paying for planning, and the four-way table shows what each architecture costs and where it fails.

## Test evidence

`tests/test_stage10.py` (13 tests + 3 opt-in live router tests; fake model): `classify_complexity` writes the structured level, and the prompt lists all three levels; each level runs its subgraph (`load_profile → classify_complexity → {direct_answer | workflow | planner} → remember`); no reducer-field duplication across turns; the planner subgraph hides its working state; the workflow runs exactly one tool round; a workflow step with no tool call ends at once; workflow policy answers come from retrieval; the direct architecture has no tools; the four comparable versions exist. `tests/test_experiments_m2.py` runs the experiment offline and checks the chart.

## Reflections (AI-assisted drafts for the student to confirm or rewrite)

1. **Where did the hybrid lose to a single architecture, and why?** It lost on cost and latency more than on quality. For complex requests it routed to the planner, which cost 1.8× the agent's tokens and 3.1× its latency for the same 8/10 success. Planning bought nothing on these requests because the agent loop already finished them, and the planner adds a planner call, a replanner call per step, and repeated lookups across steps. On predictable and simple requests it paid the router's extra call: 1,320 vs 1,104 tokens against the workflow, and 438 vs 218 against the direct LLM. On quality, C08 failed only in the hybrid, because the planner's summary dropped a detail, though the automatic check may be too strict there.
2. **What does a misroute cost in each direction?** *Too simple* risks a wrong or incomplete answer: the workflow completed only 6/10 complex requests and the direct LLM 0/10. In a SOC that means missed alerts, which is the dangerous direction. The one observed too-simple misroute (C04 → workflow) happened to succeed, and more cheaply. *Too complex* wastes money and time without improving quality. No such misroute occurred in this run; from the class means, a simple request sent to the planner would cost roughly 19× the tokens (8,528 vs 438) and about 10 s more latency, for questions every architecture already answers. The asymmetry suggests letting the router err towards the agent rather than the planner, but this run was not designed to test that.

## Limitations

- One run of 30 requests written by the system's author; no variance estimate (Stage 13 repeats runs).
- Task success is a substring check with at least two known false negatives (listed above) and no partial credit; the student review field is open.
- The class labels are the author's; the router's 29/30 agreement is with those labels, not with an independent ground truth.
- No category-filter tool exists, which penalises every loop-based version on C05 and C09.
