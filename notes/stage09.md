# Stage 9: Planning

## Limitation observed first

On long, multi-part requests the Stage 8 ReAct loop drops parts. In the experiment below it completed every part of only 4 of 8 long requests (19/25 parts). Examples: on L4 it never listed the three exfiltration alerts with their hosts, and on L8 it gave neither the required actions nor the missing-MFA rule.

## Concept and implementation

Plan-then-execute separates deciding what to do from doing it. A planner writes the steps; an executor runs one step at a time with the ReAct agent; a replanner checks progress and either finishes or rewrites the remaining steps.

- **State** (`app/state.py`): `plan: list[str]` (overwritten) and `past_steps: Annotated[list[tuple[str, str]], operator.add]` (appended).
- **`app/planning.py`** follows the tutorial starter (`Plan`, `Decision`, `planner`, `make_executor`, `replanner`, `should_continue`) with four guards, each tested:
  1. The planner resets `past_steps` with `Overwrite([])`. Because of the `operator.add` reducer, a second planning request in the same checkpointed thread would otherwise see the first request's steps; a probe on LangGraph 1.2.12 confirmed both the problem and the fix.
  2. The executor gives the agent the original request and the earlier steps' results, so a step like "find alerts on that host" can use step 1's answer. The tutorial passes only the step text.
  3. The replanner stops after 8 executed steps.
  4. "Done" without an answer, or "not done" with no remaining steps, still ends with an answer built from the completed steps.
- **`app/graph.py`**:
  - `build_agent_graph()` is the Stage 5 ReAct loop with the grown tool list, compiled **without** a checkpointer, as the tutorial requires for `react_graph`.
  - `build_planner_graph()` is `planner → executor → replanner → (executor | END)`.
  - `build_stage09_graph()` routes the multi-step `investigation` intent into this sub-flow. The tutorial's `planning` intent maps to our existing `investigation` intent (no seventh label; see the requirements matrix, C-10). The sub-flow ends in `remember → END`; the other intents keep their Stage 8 paths.
- The tool calls made by the executor happen inside the agent graph, so they never appear in the outer state. The usage collector now also records tool calls from callbacks, so both versions are counted the same way.

Diagrams: `diagrams/stage09.mmd` (integrated graph), `diagrams/stage09_planner.mmd`, `diagrams/stage09_plan_sequence.mmd`. A full streamed plan trace is in `notes/stage09_plan_trace.md`.

## Experiment

`python scripts/run_experiments.py --stage 9` → `eval/results/stage09_live_20261109T092658Z.json` (+ `.md`). Model `gpt-4.1-mini`, one run, 8 long requests (`eval/stage09_long_requests.json`), each split into 2–4 parts with automatic checks; parts that string matching cannot judge are listed as "unchecked" for student review. Both versions are run directly (no router or memory) with the same tools and a recursion limit of 60. Measured cost for the stage (including the trace run) **USD 0.074**.

| Version | All parts complete (auto) | Parts complete | Tool calls | Repeated identical tool calls | Model calls | Mean tokens / request | Mean latency (s) | Cost (USD) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ReAct loop (Stage 5 agent, Stage 8 tools) | 4/8 | 19/25 | 32 | 0 | 26 | 7,448 | 5.56 | 0.019 |
| Planner (plan → execute → replan) | 4/8 | 21/25 | 58 | 11 | 91 | 16,301 | 16.36 | 0.050 |

| Request | Parts (loop / planner) | Tool calls | Executed plan steps | Tokens (loop / planner) | Latency s (loop / planner) |
|---|---|---|---:|---|---|
| L1 open-critical handover | 3/3 / 3/3 | 2 / 4 | 2 | 2,364 / 7,296 | 6.4 / 10.6 |
| L2 ALT-001 end to end | **3/3 / 2/3** | 4 / 4 | 1 | 5,356 / 8,570 | 5.5 / 11.8 |
| L3 brute-force review | 2/3 / 2/3 | 8 / 6 | 1 | 21,888 / 17,559 | 7.7 / 11.6 |
| L4 compare exfiltration alerts | **2/4 / 4/4** | 6 / 19 | 4 | 13,039 / 43,941 | 6.7 / 30.3 |
| L5 privilege escalation summary | 2/3 / 2/3 | 3 / 4 | 1 | 6,676 / 11,354 | 4.2 / 9.8 |
| L6 severity report | 2/2 / 2/2 | 4 / 10 | 3 | 4,011 / 11,517 | 3.7 / 14.6 |
| L7 host SYNTH-WS-016 | 4/4 / 4/4 | 3 / 8 | 4 | 3,983 / 20,448 | 5.9 / 26.6 |
| L8 ALT-015 response | **1/3 / 2/3** | 2 / 3 | 3 | 2,265 / 9,726 | 4.4 / 15.7 |

- **Overall:** the planner did not raise full-request completion (4/8 for both). It completed two more parts (21 vs 19), clearly helping on L4 (4/4 vs 2/4) and L8. It cost 2.2× the tokens, 3.5× the model calls and 2.9× the latency.
- **Where planning is worse:** on L2 it completed fewer parts (2/3: the encoded-PowerShell rule is missing) at 1.6× the tokens. On L1, L5, L6 and L7 it completed the same parts at 1.7–5.1× the tokens; L7 cost 20,448 tokens vs 3,983. These are the requests where the loop already covered everything.
- **Repeated calls moved into the planner:** each step's agent starts from a fresh message list and sees earlier results only as text, so it often re-fetches data. L4 made 19 tool calls with repeated `get_alerts_by_severity` and `get_alert` calls (11 identical repeats across all requests); the loop made none.
- **Plan collapse:** 3 of 8 planner runs (L2, L3, L5) executed only one step. Because the executor sees the original request, the first step's agent did most of the request, and the replanner then declared it done. The saved trace (`notes/stage09_plan_trace.md`, L2 through the full Stage 9 graph) shows the same failure: the step "Search for related alerts" returned the policy and escalation answers instead, the replanner finished, and the final answer omitted ALT-016, the one related alert. A part was dropped by the very mechanism meant to keep all parts.

## Comparison with Stage 8

Stage 9 only changes the `investigation` route; other intents behave as in Stage 8. On long requests it buys some completeness (L4, L8) at a large, consistent cost in tokens and latency, and it introduces two failure modes the loop did not have: repeated tool calls across steps and premature "done" decisions.

## Test evidence

`tests/test_stage09.py` (9 tests, fake model): `should_continue` (the tutorial test), `operator.add` appends while `plan` is overwritten, the full loop runs each step and passes step 1's result into step 2, executor tool calls stay out of the outer state but reach the collector, `past_steps` is reset for each new request in a thread, the step cap stops a replanner that never finishes, "done" without an answer still returns the results, a step that hits its step budget is reported, and only `investigation` goes to the planner. `tests/test_experiments_m2.py` runs the experiment offline.

## Reflections (AI-assisted drafts for the student to confirm or rewrite)

1. **What is the open-loop failure of a fixed plan, and how does the replanner address it?** A fixed plan is written before any evidence is seen and then executed blindly. If step 1 shows that a request needs something different (another host, three alerts instead of one), or a step fails, the later steps still run as written, and nothing checks that every part was answered. The replanner closes the loop: after every step it compares the results with the original request and rewrites or ends the plan. In L2 it removed the steps that step 2 had already covered. The experiment also shows the limit of that feedback: the replanner judged "done" too early three times, and in the saved trace it accepted an answer without the related alert. It is only as reliable as its own judgement, so completeness still needs checking (Stage 13).
2. **Why does `past_steps` need a reducer and `plan` does not?** `past_steps` is a log: each executor run returns only its new `(step, result)` pair, and `operator.add` appends it instead of replacing the history. `plan` is a current value: the planner and replanner always return the whole remaining plan, so replacing it is correct, and appending would duplicate steps. The other side of the reducer is that the log never clears on its own. Clearing it per request needed `Overwrite([])`.

## Limitations

- One run; 8 requests written by the same author as the system; completion checks are substring matches, with unchecked parts left for review.
- Passing the original request to the executor helps steps use earlier results but encourages the step agent to run ahead (plan collapse). Passing only the step, as in the tutorial, would trade this for open-loop context loss; this was not measured.
- The executor shares results between steps only as text, so data is re-fetched.
