# M1 Student Review Guide

**Purpose:** one review pass for the routing set, official reflections, subjective experiment ratings, AI-use disclosure, and demo explanations. Everything below is an AI-assisted draft unless marked as measured. **Update 2026-10-15:** the student approved all 20 labels and Stages 1–5 were each run live once; see `notes/M1_report.md` for measured results. Sections B/E below are the original drafts; the current reflections are in `notes/stage01.md`–`stage05.md`. Section C is still the to-do list.

## A. Confirm 20 Routing Labels

Reply with corrections by case ID, or confirm all labels. The labels use the requested taxonomy; ambiguous cases follow the primary requested outcome.

| ID | Request | Proposed label | Ambiguous | Why this label |
|---|---|---|---|---|
| R01 | Explain alert ALT-001. | `alert_explanation` | No | Explain one identified alert. |
| R02 | What is the severity of ALT-002? | `severity_analysis` | No | One alert's severity, not an aggregate. |
| R03 | How many critical alerts are in the dataset? | `alert_statistics` | No | Aggregate count. |
| R04 | Investigate ALT-003 and recommend what an analyst should do next. | `investigation` | Yes | Next investigative action is the primary outcome. |
| R05 | What does suspicious PowerShell execution generally mean? | `general` | No | General concept, no local record required. |
| R06 | Summarize the recorded indicators for ALT-008. | `alert_explanation` | No | Summarize one record. |
| R07 | Compare ALT-001 and ALT-006 by severity and tell me which one is higher priority. | `severity_analysis` | Yes | Severity comparison, not record counting. |
| R08 | Count open alerts grouped by severity. | `alert_statistics` | No | Grouped aggregate. |
| R09 | Correlate ALT-001 and ALT-016 and outline the next investigation steps. | `investigation` | Yes | Evidence correlation and next steps are primary. |
| R10 | What is a password spray attack, and why can it be hard to detect? | `general` | No | General security concept. |
| R11 | What does the status 'contained' mean for ALT-003? | `alert_explanation` | No | Explain a field on one identified record. |
| R12 | List all high and critical alerts grouped by host. | `alert_statistics` | Yes | Filtered/grouped dataset output, not severity assessment. |
| R13 | Does ALT-012 prove that data was exfiltrated? Investigate what evidence is missing. | `investigation` | Yes | Evidence assessment and follow-up are primary. |
| R14 | Which alerts are associated with hostname SYNTH-WS-014? | `alert_statistics` | No | Filter by host. |
| R15 | Define the difference between malware detection and suspicious file execution. | `general` | No | General terminology. |
| R16 | Explain the title and description of ALT-017 in plain language. | `alert_explanation` | No | Explain one record. |
| R17 | Is ALT-015 more severe than ALT-009, and what priority should an analyst assign? | `severity_analysis` | Yes | Compare severity and relative priority. |
| R18 | How many alerts are open, and which categories do they cover? | `alert_statistics` | No | Counts and grouped summary. |
| R19 | What evidence should analysts review before deciding that a login anomaly is malicious? | `general` | No | General guidance; no specific record is named. |
| R20 | Investigate ALT-005, explain the privilege change, and recommend evidence to collect next. | `investigation` | Yes | Investigation and follow-up evidence are primary. |

These labels were approved by the student; every `label_status` in `eval/routing.jsonl` is now `confirmed`.

## B. Official Stage Reflections

Draft answers below reflect the code and current evidence. They do not claim personal observations. Live-observation questions remain explicitly unobserved until the experiments run.

### Stage 1

1. **Rewrite one tool docstring badly on purpose. Does tool selection change?** The model uses tool names, argument schemas, and descriptions to choose tools and fill arguments. A vague or misleading docstring can cause missed or incorrect calls. This has not been experimentally tested; do not report an observed change without running a controlled comparison.
2. **What would happen if `messages` had no reducer?** The field would be replaced by the returned value, so returning only the AI reply would discard the user's message.
3. **Which five questions did the model get wrong, and why could it not know the answer?** Not yet observed: no live response has been recorded. The model cannot reliably answer local alert-record/count questions because Stage 1 passes no dataset and has no data tool. Fill this after reviewing actual outputs.
4. **User-requested: what does the reducer do?** It defines how node updates combine with existing state; `add_messages` appends messages and applies LangGraph's message-ID update behavior.
5. **User-requested: why can a model without tools not access private alert records?** Its weights are not a live connection to local files. It only sees the prompt and conversation supplied to it.

### Stage 2

1. **Which state fields does `review` read, and which does it write?** It reads `draft` and writes the final message to `messages`. It cannot verify unavailable alert records.
2. **Name one request where this fixed path is the wrong path.** A direct alert count or severity lookup should use deterministic data tools, not spend three model calls on a fixed workflow.
3. **User-requested: can `review` independently verify unavailable data?** No. It can critique clarity and unsupported wording but has no evidence source for facts absent from the prompt.

### Stage 3

1. **Why is structured output safer than asking the model to write the label?** A Pydantic `Literal` restricts values to the five supported labels, preventing arbitrary strings from becoming routes. It does not guarantee semantic correctness.
2. **Which requests belong to two intents, and what should the router do?** R04/R09/R13/R20 combine explanation and investigation; choose investigation because evidence gathering or next actions are primary. R07/R17 compare severities and belong to severity analysis. R12 is a filtered/grouped statistics request. The classifier should choose one primary intent under this rule.
3. **User-requested: how are ambiguous labels handled?** The classifier prompt defines a primary-outcome rule; the 20-case set contains examples. Accuracy remains unknown until the confirmed set is run.

### Stage 4

1. **Rewrite one tool docstring badly on purpose. Does tool selection change?** Tool selection can depend on names/descriptions/schema, so a vague docstring may affect selection or arguments. This has not been experimentally tested; do not report an observed change without running a controlled comparison.
2. **Why test tools without the LLM?** Deterministic tool tests isolate schema, lookup, and error-handling defects from model variability and API availability.
3. **What did the two-round request expose?** Stage 4 sends one model-selected tool batch to `ToolNode`, then goes to `final_answer` and ends. It cannot return the observation to the tool-choosing model for a second round.

### Stage 5

1. **Which single edge turned the workflow into an agent?** `tools → agent` returns tool observations to the model for another decision.
2. **What should happen when the step budget runs out mid-task?** Report the task as incomplete, avoid asserting a conclusion, and expose the limit error. The implementation returns an incomplete-run message and `error="recursion_limit"`.
3. **Is `recursion_limit` a cost control, a safety control, or both?** Both: it bounds graph/model/tool cycles and limits runaway work. It does not replace argument validation, tool authorization, or a separate monetary budget.
4. **User-requested: why does Stage 5 improve on Stage 4?** Stage 5 can read a tool result and select another tool; Stage 4 routes the first result to final answer. Controlled tests prove the loop structure, not live accuracy improvement.
5. **User-requested: how does the prebuilt agent compare?** `create_agent` builds a similar tools loop with less explicit graph wiring. The handwritten graph keeps the router and cycle visible. Live quality/cost differences are not yet measured.

## C. Student-Scored Experiment Fields

Live responses now exist for every stage. Review each raw JSON row and supply these values; leave a field unset if evidence is insufficient.

| Stage | Student input needed | Evidence file(s) |
|---|---|---|
| 1 | Correctness, unsupported claims, and observed separate-run memory behavior for each actual response | `eval/results/stage01_live_*.json` |
| 2 | Quality score 1–5 per answer for both versions; whether the trade-off is worth extra calls | `eval/results/stage02_live_*.json` |
| 3 | Labels confirmed (done). Review the 3 original-set errors (R05, R10, R19) | `eval/routing.jsonl`, `eval/results/stage03_live_*.json`, generated `.md` comparison |
| 4 | Task success for each request; decide whether S4-Q4 (ALT-003 "external communication") is an unsupported claim | `eval/results/stage04_live_20261015T173147Z.json` |
| 5 | Task success for each of ten requests per version (30 rows); M10 appears to fail for both loop agents | `eval/results/stage05_live_20261015T173344Z.json` |

Latency and token metadata are recorded when returned by the model. The Stage 3 structured classifier's token metadata may not be exposed, so that total is marked partial/unavailable rather than estimated. Tables can be regenerated without new model calls after adding ratings, e.g. `python scripts/run_experiments.py --summarize-file eval/results/stage02_live_YYYYMMDDTHHMMSSZ.json`.

## D. AI-Use Disclosure

Draft for confirmation:

> GitHub Copilot was used to inspect the course starter and tutorial; draft and modify application code, tests, experiment tooling, and documentation; and interpret local test output. AI assistance drafted the initial routing labels and reflection/report explanations. The student reviewed and will correct those drafts, personally score subjective results, and must be able to explain every submitted line. Deterministic tests were run locally. No live model results or experiment metrics were generated until API credentials were configured; no responses or measurements were fabricated.

Confirm that this accurately reflects your use before submitting.

## E. Five-Stage Defense Summary

1. **Stage 1: single call.** `START → model → END`; `add_messages` preserves the conversation. No tools means local alert facts are unavailable.
2. **Stage 2: fixed workflow.** `analyze → generate → review`; fields carry intermediate work and streaming exposes node order. Every request pays for the same path.
3. **Stage 3: router.** A Pydantic-constrained classifier chooses one of five intents through LangGraph conditional edges. Routing accuracy needs the confirmed labeled set.
4. **Stage 4: one tool round.** Bound read-only tools execute through `ToolNode`; a `ToolMessage` is followed by final answer. There is no return edge to the tool-choosing model.
5. **Stage 5: bounded ReAct.** The `tools → agent` edge lets the model use observations to choose further tools. A recursion limit bounds the loop; a prebuilt `create_agent` graph is included for comparison.
