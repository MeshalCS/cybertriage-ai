# M1 Report: CyberTriage AI

**Milestone:** Tutorial Stages 1–5
**Prepared:** 2026-10-15
**Project format:** Individual, per the user's confirmation of the instructor's latest instruction. M0/proposal cancelled per user's confirmation.
**Model for all live runs:** `gpt-4.1-mini` (OpenAI), one run per experiment, 2026-10-15 UTC.

## Objective and problem

CyberTriage AI is a terminal-first investigation assistant for explaining and triaging cybersecurity alerts. Analysts need concise context, deterministic record retrieval, and bounded follow-up investigation. This M1 implementation uses a local synthetic corpus only; it does not connect to operational security infrastructure.

## Use case and architecture

An analyst can ask about an alert ID, severity, alert counts, a host, or a multi-step investigation. One progressively developed LangGraph application demonstrates the tutorial sequence: a single LLM node; a fixed analyze/generate/review workflow; a Pydantic intent router; a one-round tool workflow; and a handwritten ReAct loop. The Stage 5 comparison uses LangChain `create_agent` without replacing the handwritten graph. Stage-specific builders in `app/graph.py` preserve earlier architectures so they can be run side by side, and each stage has its own Git tag.

| Stage | Graph | Key LangGraph mechanism |
|---|---|---|
| 1 | `START → model → END` | `StateGraph`, `TypedDict` state, `add_messages` reducer |
| 2 | `START → analyze → generate → review → END` | Ordinary edges, extra state fields (`analysis`, `draft`), streaming |
| 3 | `START → classify → {5 answer nodes} → END` | Pydantic structured output, `add_conditional_edges` |
| 4 | `classify → tool_agent → tools → final_answer → END` | `@tool`, `bind_tools`, `ToolNode`, `tools_condition`; one tool round |
| 5 | `classify → agent ⇄ tools`, `agent → END` | ReAct loop (`tools → agent` edge), `recursion_limit`, `GraphRecursionError` handling; `create_agent` comparison |

Diagrams: `diagrams/stage01.mmd`–`stage05.mmd`, `diagrams/stage05_prebuilt.mmd`.

## Technology and dataset

The installed environment uses Python 3.10.0, LangGraph 1.2.12, LangChain 1.4.2, LangChain Core 1.6.5, LangChain OpenAI 1.6.6, Pydantic 2.14.1, pytest 9.1.1, python-dotenv 1.2.4, and langgraph-checkpoint-sqlite 3.1.1. Dependencies are pinned in `requirements.txt`; model creation is lazy and uses `OPENAI_MODEL`/`OPENAI_API_KEY` from the environment.

`data/alerts.json` has 20 clearly labeled synthetic alerts and Pydantic validation. The fixture covers eight categories and four severity levels (critical 4, high 8, medium 5, low 3), multiple statuses and hosts, documentation-reserved IP ranges, and shared indicators for deterministic relationship tests. These records are fabricated training examples, not SOC data.

Five read-only tools: `get_alert`, `get_alert_statistics`, `get_host_alerts` (Stage 4), plus `get_alerts_by_severity`, `get_related_alerts` (Stage 5).

## Experimental method

`scripts/run_experiments.py --stage N` runs each experiment once against the live model and writes a timestamped raw file (`eval/results/stageNN_live_<UTC>.json`) plus a Markdown summary. Every row stores the input, actual response, tool calls with arguments, latency, token metadata (with a completeness status), and error. `eval/results/stageNN.json` points to the latest raw file. Subjective fields (correctness, quality score, task success) are left `null` for student review and are **not** reported as measured here.

Token caveat: the Stage 3 structured-output classifier does not expose usage metadata in this setup. Any graph that includes the classifier (Stage 3, 4, 5-handwritten) therefore has *partial* token totals; the figures below are labelled "excl. classifier". Stage 1, Stage 2 and `create_agent` totals are complete.

## Stage-by-stage results

### Stage 1 — single LLM node (`stage01_live_20261015T170449Z.json`)

| Metric | Value |
|---|---|
| Questions | 5 |
| Mean latency | 2.395 s |
| Total tokens (5 questions) | 880 |

- Q1 (general PowerShell concept) received a long, general answer (615 tokens, 7.41 s).
- Q2–Q5 (ALT-001, ALT-002, a local critical-alert count, ALT-003) all received clarification requests (e.g. "Could you please specify the context or system where you encountered the alert 'ALT-001'?"). The model did not invent alert facts, but it could not answer any data-dependent question because no data path exists.
- Separate-run memory test: the first invocation replied "Hello Sara! How can I assist you today?"; a fresh invocation replied "You haven't given me a name." No cross-run memory, as expected without a checkpointer. Token usage for these two calls was not preserved in the original record (latencies 1.134 s and 0.769 s).

### Stage 2 — sequential workflow vs Stage 1 (`stage02_live_20261015T171056Z.json`)

Same ten inputs on both graphs:

| Version | Cases | Mean latency (s) | Total tokens | Model calls per request | Mean quality (1–5) |
|---|---:|---:|---:|---:|---|
| Stage 1 | 10 | 2.135 | 1,976 | 1 | pending student review |
| Stage 2 | 10 | 4.312 | 5,155 | 3 | pending student review |

Stage 2 roughly doubled latency (×2.02) and used ×2.61 the tokens. Neither stage has data access, so the extra review step cannot make data-dependent answers grounded; whether it improves quality is left to the student's 1–5 rubric scores.

### Stage 3 — conditional routing (`stage03_live_20261015T171151Z.json`)

20 student-confirmed labels (`eval/routing.jsonl`, all `label_status: confirmed`), 8 marked ambiguous. Classifier-only graph, run once with each description set:

| Description set | Accuracy | Correct / 20 | Mean classifier latency |
|---|---:|---:|---:|
| Original (one-line descriptions) | 0.85 | 17 | 0.787 s |
| Revised (boundary-defining descriptions) | 1.00 | 20 | 0.812 s |

All three original-set errors were `general` requests misrouted: R05 ("What does suspicious PowerShell execution generally mean?") and R10 (password spray) → `alert_explanation`; R19 (evidence before calling a login anomaly malicious) → `investigation`. The revised descriptions explicitly define `general` as "does not require a specific local alert record", which corrected all three. All 8 ambiguous cases were classified as labelled under both description sets.

Confusion matrices: `eval/results/stage03_live_20261015T171151Z.md`.

Caveat: the revised descriptions were written by looking at the same 20-case set they are evaluated on, and each version ran only once. 100% on n = 20 shows the revision fixed the observed confusion; it is not evidence of general routing accuracy.

### Stage 4 — one tool round (`stage04_live_20261015T173147Z.json`)

| Metric | Value |
|---|---|
| Requests | 5 (4 single-lookup + 1 sequential) |
| Mean latency | 3.641 s |
| Tool calls | 5 |
| Expected tool selected (single-lookup requests) | 4 / 4 |
| Tokens (excl. classifier) | 2,697 |

- S4-Q1–Q3 returned record-grounded answers (ALT-001 details, ALT-002 = high, 4 critical alerts), unlike Stage 1, which could not answer these.
- **One-round limitation observed (S4-MULTI):** the model called `get_alert(ALT-001)`, then the graph ended with "Next, I will search for other alerts on the same host 'SYNTH-WS-001'…". The second lookup never happened because `tools → final_answer → END` gives the model no second decision.
- S4-Q4 (ALT-003 external communication): the answer stated the alert "involved communication … to external destination IP 203.0.113.52". The record has a `destination_ip` field but describes a quarantined antivirus signature match; the expected answer was "not established". **Flagged for student review as a possible unsupported claim.**

### Stage 5 — ReAct loop vs Stage 4 vs `create_agent` (`stage05_live_20261015T173344Z.json`)

Ten multi-step requests (all require two sequential tool rounds), run once on each version, recursion limit 12:

| Version | Mean latency (s) | Tool calls | Matched expected tool set | Deviations from expected plan* | Errors / recursion-limit hits | Tokens |
|---|---:|---:|---:|---:|---:|---:|
| Stage 4 graph | 3.671 | 13 | 1 / 10 | 2 extra, 9 missing | 0 / 0 | 6,792 (excl. classifier) |
| Stage 5 handwritten | 3.891 | 20 | 6 / 10 | 3 extra, 3 missing | 0 / 0 | 14,169 (excl. classifier) |
| `create_agent` | 3.019 | 21 | 6 / 10 | 4 extra, 3 missing | 0 / 0 | 13,663 (complete) |

\* "Expected tool set" is the author's planned tool list in `eval/stage05_requests.json`. A deviation is not automatically an error. For example, M03 compares two alerts, so two `get_alert` calls are reasonable. Task success per the rubric is **pending student review**.

Observations from the recorded traces:
- Stage 4 often stopped after the first lookup and announced a follow-up it could not perform (M01: "Next, I will use the hostname SYNTH-WS-001 to find other alerts"; M08: "Now, I will list those 4 critical alert records…").
- The Stage 5 handwritten agent performed the planned second lookup on M01, M02, M05, M07, M08 and M09. M04 used one call (`get_alerts_by_severity`) and correctly reported 3 open high-severity alerts, matching the dataset.
- **M10 failed in both loop agents:** both passed the identity hostname `SYNTH-ID-001` as an `alert_id`, received the tool's format-validation error, and asked the user for a valid alert ID instead of trying `get_host_alerts`. The Stage 4 graph happened to call `get_host_alerts` in the same batch and answered.
- Handwritten Stage 5 vs `create_agent`: same 6/10 tool-set match and similar tool counts; `create_agent` was 0.87 s faster on average. Its graph has no classifier step, which accounts for at least part of that difference. Token totals are not directly comparable (classifier usage is missing from the handwritten total).
- No live run reached the recursion limit. Limit handling is evidenced by the deterministic test `test_recursion_limit_returns_explicit_failure`, which forces an always-call-tools model and checks that `invoke_stage05` returns an explicit incomplete-run message with `error="recursion_limit"`.

## Tests

`.venv/bin/python -m pytest -v`: **29 passed, 0 failed**. The tests use fake models or structural graph checks (no live API calls): Stage 1 (2), Stage 2 (2), Stage 3 (6), Stage 4 (5), Stage 5 (4), experiment metrics (5) and runner orchestration (5). `scripts/validate_m1.py` validates the dataset, routing set, experiment inputs, evidence files, stage tags and historical architectures, then runs the suite.

## Limitations

- **Single run per experiment.** Model outputs are nondeterministic. Accuracy, latency and tool-choice figures are one sample each, with no variance estimate.
- **Small evaluation sets** (5/10/20/5/10 cases), authored by the same person (with AI assistance) who designed the system. The Stage 3 revision was tuned on its own test set.
- **Partial token accounting** for graphs with the structured classifier.
- **Subjective metrics not yet scored:** Stage 1 correctness, Stage 2 quality, Stage 4/5 task success await student review.
- Stage 1–3 cannot ground alert facts; Stage 4 cannot make a second tool decision; Stage 5 is bounded by its recursion budget and, as M10 shows, does not reliably recover from a tool-argument error.
- The Stage 2 review node can critique wording but cannot verify data it never receives.
- No conversation memory, retrieval, guardrails, observability, or real infrastructure are in M1 scope.

## Future work

If the course continues beyond M1: conversation memory (checkpointer) and evidence-grounded retrieval; better tool-error recovery (e.g. argument hints in tool errors or prompts that suggest alternative tools); repeated runs for variance and a held-out routing set; planning/architecture selection; tracing and oversight; then security testing. Any operational integration would require separate approval, access controls, privacy review, and authorised real evaluation data.

## AI assistance and references

See `notes/ai_usage_disclosure.md`. The student must review this report, score the subjective fields, confirm reflections, and be able to explain the submitted implementation.

References:
- [Official stage-by-stage tutorial](https://github.com/aniskoubaa/agentic_workflow_tutorial/blob/main/tutorial/index.html)
- [MAI 580 project instructions](https://github.com/aniskoubaa/mai580_agentic_ai/blob/main/project/README.md)
- [MAI 580 project rubric](https://github.com/aniskoubaa/mai580_agentic_ai/blob/main/project/rubric.md)
- [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api)
- [LangChain tools](https://docs.langchain.com/oss/python/langchain/tools)
- [LangChain agents](https://docs.langchain.com/oss/python/langchain/agents)

The instructor video could not be reliably accessed or transcribed during this work and has not been watched; see `notes/requirements_audit.md`.
