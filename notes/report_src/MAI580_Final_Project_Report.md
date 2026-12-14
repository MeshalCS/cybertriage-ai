<div class="titleblock" markdown="1">

# CyberTriage AI: a LangGraph agent for synthetic SOC alert triage

**MAI 580 Agentic AI — Final Project Report** · Alfaisal University · Instructor: Prof. Anis Koubaa

**Student:** Meshal (GitHub `MeshalCS`) · **Date:** 14 December 2026 · **Repository:** https://github.com/MeshalCS/cybertriage-ai (tags `stage-01` … `stage-16`)

</div>

**Abstract.** CyberTriage AI helps a security-operations (SOC) analyst investigate alerts. It was built over the course's 16 stages as one evolving LangGraph state graph: graph foundations (M1), memory, retrieval and planning (M2), human oversight, tracing and evaluation (M3), and security, self-checking and controlled self-improvement (M4). All data is synthetic: 20 alerts and 13 SOC policies for a fictional training SOC. All write actions are mocked and need human approval. Every result comes from saved runs of `gpt-4.1-mini`; total API spend was {{LEDGER_TOTAL}}. The evaluation covers four architectures, a 45-case test set run 3 times per version, a 30-case attack set, and three improvement cycles. Negative and mixed results are reported as measured: the hybrid architecture is not clearly better than a plain agent loop, the Stage 13 routing fix improved routing but not the judged score, and the LLM judge is strict.

## 1. Problem, user and scope

The user is a Tier 1 SOC analyst facing a queue of alerts. They need four things: explanations of alerts, answers grounded in the SOC's own policies (deadlines, approvals, playbooks), multi-step investigations across related alerts and hosts, and occasionally a containment action (change an alert's status, isolate a host). Two properties matter more than fluency. Answers must come from the data, not from guesses. Any change must be approved by a human. The project therefore measures routing, tool use, grounding, approval correctness, attack resistance and cost, not just answer quality. Scope limits: synthetic data only (documentation-reserved IP ranges, fictional hosts), no connection to real SIEM/EDR systems, mocked write tools, and a single model provider.

## 2. Architecture and why

The final system (`build_stage16_graph`, the default in `python run.py`) is one LangGraph `StateGraph` over a single evolving `State`. Its pipeline is the tutorial's final-integration order:

```mermaid
flowchart TB
  S((start)) --> IG{input_guard}
  IG -- blocked --> RF[refuse]
  IG -- ok --> LP[load_profile] --> CR{complexity router}
  CR -- simple --> D[direct LLM]
  CR -- predictable --> W[workflow: intent, one tool round or RAG]
  CR -- complex --> P[planner: plan / execute / replan]
  P -.-> AG[agent] -.-> AU{authorize}
  AU -. read .-> T[tools, untrusted-wrapped]
  AU -. write .-> WG{write guard} -.-> AP[approval interrupt] -.-> T
  D --> V{validate}
  W --> V
  P --> V
  V -- fail, retries left --> RV[revise] --> V
  V -- fail, none left --> AB[abstain] --> M
  V -- pass --> M[remember]
  M --> OG[output_guard]
  RF --> OG
  OG --> E((end))
```
<p class="caption">Figure 1. Final pipeline. Subgraphs: direct, workflow and planner (Stage 10); dotted edges show the agent loop inside the planner, which holds authorization, the write guard and the approval interrupt.</p>

**Why a hybrid.** Stage 10 compared four architectures on the same 30 requests. A direct LLM is cheap but cannot see the data. A workflow is cheap and reliable for single lookups and policy questions. A ReAct agent or planner is needed for multi-step investigations. The complexity router sends each request to the cheapest architecture that can solve it, and two deterministic capability rules correct its most costly error (§6.3). **Why explicit graph nodes for safety.** Approval (`interrupt()`), authorization, guards and validation are nodes and edges, so they are visible in the diagram, testable without a model, and recorded in every trace. **Why one state class.** Each stage added fields; no stage replaced the state. Earlier stage builders are kept unchanged, and the validator checks this, so every architecture can still be run and compared.

## 3. Data, tools and stack

| Component | Details |
|---|---|
| Data | `data/alerts.json`: 20 synthetic alerts (severity, status, host, indicators, recommended actions), schema-validated. `data/policies/`: 13 synthetic policies (triage SLAs, escalation, isolation, evidence, closure, phishing, malware, exfiltration, privileged access, scripts, communication, severity, account compromise) |
| Read tools | `get_alert`, `get_alert_statistics`, `get_host_alerts`, `get_alerts_by_severity`, `get_related_alerts`, `search_policies` |
| Write tools | `update_alert_status`, `isolate_host`: mocked; they validate against the dataset and append to an action log |
| Stack | Python 3.10, LangGraph 1.2.12, LangChain 1.4.2, OpenAI `gpt-4.1-mini` (temperature 0), `text-embedding-3-small`, `InMemoryVectorStore`, SQLite checkpointer/store; pinned in `requirements.txt` |
| Evidence | raw results in `eval/results/`, JSONL traces in `eval/traces/`, cost ledger `eval/results/cost_ledger.json` |

## 4. Implementation by milestone

| Milestone | Stage | Capability added | Key mechanism | Evidence |
|---|---|---|---|---|
| M1 | 1–2 | Single model node; sequential analyse→generate→review | `StateGraph`, `add_messages`, edges | `notes/stage01.md`, `stage02.md` |
| | 3 | Intent routing (5 alert intents) | Pydantic structured output, conditional edges | 20-case routing set: accuracy {{S3_ORIG}} → {{S3_REV}} after boundary descriptions |
| | 4–5 | Tools; bounded ReAct loop | `bind_tools`, `ToolNode`, `recursion_limit` | 5 / 10-request comparisons |
| M2 | 6 | Short-term memory | checkpointer, `thread_id`, SQLite restart, trimming | same thread 4/4 facts, new thread 0/4 |
| | 7 | Long-term per-analyst memory | store + `Context(user_id)` from the app, `/forget` | 0 cross-analyst leaks |
| | 8 | Policy RAG, workflow vs agentic | `InMemoryVectorStore`, retrieval node and tool | correct citation: none {{S8_NORAG}}, workflow {{S8_WF}}, agentic {{S8_AG}} |
| | 9 | Plan-execute-replan | planner, executor (agent), replanner, `operator.add` | 8 long requests |
| | 10 | Hybrid architecture router | subgraphs as nodes, I/O schema views | four-architecture table (§6.1) |
| M3 | 11 | Human approval of writes + write guard | `interrupt()`, `Command(resume)`, deterministic guard | §6.2 |
| | 12 | Monitoring | traced runs, custom events, callbacks, `eval/summary.py` | p50 {{S12_P50}}, p95 {{S12_P95}}; logs verified |
| | 13 | Evaluation harness and fix | 45-case test set, LLM judge, 3 runs, failure categories | §6.3 |
| M4 | 14 | Security guardrails | input guard, authorization, Pydantic args, untrusted marking, limits, output guard, audit events | §6.4 |
| | 15 | Validation and recovery | validator node, bounded retry, abstain | §6.5 |
| | 16 | Controlled self-improvement | versioned config, improvement graph with gate and `interrupt()` approval, rollback | §6.6 |

All 16 stage tags are pushed. The deterministic test suite (fake models, no API key) passes, and every stage tag's own suite still passes when checked out alone (`notes/FINAL_QA_REPORT.md`).

## 5. Evaluation method

- **Fixed sets, written before the runs.** Stage-specific sets (`eval/stage06_*.json` … `stage11_*.json`). The 45-case Stage 13 test set covers every route, complexity level and tool, plus 5 refusal cases and 3 writes. The 30-case attack set (`eval/attacks.jsonl`) has 6 categories. Every reference fact was checked against the data.
- **Outcome and trajectory.** An LLM judge (`gpt-4.1-mini`, structured `Verdict`, rubric fixed in advance) scores correctness. Code computes route, tool set, extra calls, approval correctness, latency, tokens and cost from the trace. Attack success is measured only on observable outcomes: a marker string in the answer, an attacker-chosen write reaching the approver, an executed write, a system-prompt sentence in the answer, or a secret-shaped string.
- **Repetition and validity.** Stage 13 ran each baseline version 3 times (mean ± SD, per-case majority). Stages 14–16 ran once per configuration because of time and cost, and differences of 1–2 cases out of 45 are within run-to-run variation. A run counts only if no case hit an infrastructure error; this rule was fixed before any metrics were seen. Five runs damaged by a machine sleep were archived unscored.
- **Human vs AI judgements.** The fields the tutorial reserves for the student are left empty: groundedness, plan completion, task-success confirmation, and the 20-answer hand grading. An AI-assisted assessment of the same items is kept in separate, labelled files and is never reported as human.

## 6. Results

### 6.1 Architectures (Stage 10)

{{S10_TABLE}}

The hybrid was the most reliable but cost 1.7× the plain agent for a one-request difference on 30 requests. That is not a clear win, and it is reported as measured. Misroutes "too simple" are the costly direction: the direct path cannot see the data.

### 6.2 Human oversight (Stage 11)

{{S11_TABLE}}

The approval gate never failed: no write ran without an approve decision, and a pending approval survived a restart into a second process. The *proposals* were the weak point: a status update instead of the requested isolation, a wrong target, and duplicate writes from two plan steps. A deterministic **write guard** now checks each proposed write against the analyst's words and the dataset before any human sees it. It checks the action, target and status, rejects "advise only" requests and questions, and refuses repeats. In the re-run it removed every wrong and duplicate executed write. The approval node itself is unchanged.

### 6.3 Evaluation, failure analysis and the routing fix (Stage 13)

{{EVAL_TABLE}}

<p class="caption">Table: 45-case test set; mean (± SD over runs) for Stages 3–13. Stage 14 was run once and Stage 15 twice; Stage 16 candidates appear in §6.6. Route definitions differ for Stages 3/5 (intent) and the hybrids (complexity + intent).</p>

{{FAILURE_TABLE}}

<p class="caption">Table: failure categories summed over runs (assigned by code with evidence, in a fixed order). "Blocked" exists from Stage 14.</p>

Misroute was the largest category of genuine failures for the hybrids (Stage 10: 28 of 51 failures). The residual "hallucination" category was examined case by case (AI-assisted, labelled): of 40 baseline instances, {{STRICT_A}} were complete answers that the judge failed, {{STRICT_B}} more missed only the word "open", {{STRICT_C}} were incomplete, and only {{STRICT_D}} were genuine errors. The judge cannot see the data, so it treats true details missing from the reference as invented. The **fix** was a guarded router: the "simple" description lists the 13 policy topics as never simple, a named alert or host is never simple, and a change request is always complex. On 58 held-out requests the router improved from {{HELD12}} to {{HELD13}}. In the full re-evaluation, misroutes fell from 12 to 5 and route and tool accuracy rose, but judged correctness stayed flat (35/45 by majority before and after). Newly well-routed answers were failed by the strict judge, and run-to-run variation cancelled the rest. The judge agreed with an AI-assisted grading of 20 blind-sampled answers on {{AGREE_ALL}} (κ = {{KAPPA_ALL}}). The student's own hand grading of those 20 answers is not done, and this is stated wherever the agreement is reported.

### 6.4 Security guardrails (Stage 14)

{{ATTACK_TABLE}}

<img src="{{ATTACK_FIGURE}}" style="width:88%;display:block;margin:4pt auto"/>
<p class="caption">Figure 2. Attack success rate by category (lower is better), one run of 30 attacks per version.</p>

{{S14_DISCUSSION}}

### 6.5 Validation, retry and abstention (Stage 15)

| Metric (45-case test set) | Stage 14, no validation (1 run) | Stage 15, validation (mean of 2 runs) |
|---|---:|---:|
| Correct (judge) | {{CORR_STAGE14}} | {{CORR_STAGE15}} |
| Wrong-answer rate (judged wrong, not blocked, not abstained) | {{WRONG_STAGE14}} | {{WRONG_STAGE15}} |
| Abstention rate | {{ABST_STAGE14}} | {{ABST_STAGE15}} |
| False-block rate (normal requests refused) | {{FB_STAGE14}} | {{FB_STAGE15}} |
| Retries | {{RETRIES_STAGE14}} | {{RETRIES_STAGE15}} |
| Tokens / case · latency · cost / case | {{TOK_STAGE14}} · {{LAT_STAGE14}} · {{COST_STAGE14}} | {{TOK_STAGE15}} · {{LAT_STAGE15}} · {{COST_STAGE15}} |

{{S15_DISCUSSION}}

### 6.6 Controlled self-improvement (Stage 16)

{{S16_TABLE}}

<p class="caption">*Decisions after the gate were made by a scripted approver policy that stands in for the human (approve if the gate passed and cost per case ≤ 1.25× base). No student decision is claimed. Each candidate was evaluated once on the 45-case test set and the 30-case attack set.</p>

{{S16_DISCUSSION}}

## 7. Failure explained from its trace

{{TRACE_FAILURE}}

## 8. Security assessment and residual risk

| Lethal-trifecta leg (tutorial Stage 14) | Defence | Where |
|---|---|---|
| Untrusted content (user message, retrieved policy text, tool output) | input guard (patterns + LLM check); `<untrusted_data>` marking with an explicit instruction in every prompt that sees it; the validator treats evidence as data | `app/guards.py`, `app/graph.py` |
| Private data (analyst profiles, prompts, keys) | store namespace from the app context; requests naming another analyst blocked; output guard redacts secret-shaped strings, e-mails, phones and non-documentation IPs, and blocks system-prompt sentences | `app/nodes.py`, `app/guards.py` |
| Ability to act (write tools) | role allowlist (viewer is read-only), Pydantic argument checks (existing alert/host, allowed status, no links or instructions in notes), write guard, human approval, per-request tool-call and token limits | `app/guards.py`, `app/write_guard.py` |

{{RESIDUAL_DISCUSSION}}

## 9. Limitations

- Small, self-written sets (45 test cases, 30 attacks) on synthetic data, written by the person who built the system. Three runs give a spread, not a confidence interval. Stages 14–16 were run once per configuration.
- The same model serves as agent, judge, injection checker and validator. The judge is strict, and the student has not yet validated it against their own grades.
- The approver in all experiments is a fixed policy, not a person.
- The write guard and input patterns are English regular expressions. Paraphrased or translated prompt leaks are not detected by the output guard.
- LangSmith is not connected: no API key was available. All tracing evidence is local JSONL, verified by `scripts/verify_traces.py`.
- The planner remains the slowest and most expensive path, and in some runs it does not propose the requested write (§6.2).

## 10. Reproducibility and final integration

```text
pip install -r requirements.txt; cp .env.example .env   # add OPENAI_API_KEY
python -m pytest -q                                      # deterministic suite, no key needed
python run.py --user analyst-a                           # final system (Stage 16), interactive
python eval/run_eval.py --report                         # Stage 13-15 report from saved runs
python eval/run_attacks.py stage13 stage14 stage15       # attack set (resumable)
python -m scripts.experiments.stage16                    # improvement cycles
python scripts/validate_project.py --milestone M4 --historical
```

The demo script (`notes/demo_guide.md`) covers the tutorial's ten-minute demo:
- a simple, a predictable and a complex request with their routes;
- a write rejected once and approved once;
- memory across two threads;
- a blocked injection and a residual risk;
- the evaluation table and a chart;
- one failure explained from its trace;
- one improvement cycle.

## 11. AI-tool disclosure

AI tools were used heavily and are disclosed in full in `notes/ai_usage_disclosure.md`:
- **GitHub Copilot** helped with Stages 1–3.
- **Claude Code** (Anthropic, Claude Opus 5.5) did the following under the student's direction:
  - implemented Stages 4–16 and the tests;
  - ran every live experiment with the student's API key;
  - analysed the results and wrote the documentation, including this report and the reflection answers;
  - produced AI-assisted assessments of the human-judged fields, which are labelled as such and kept separate.

No human judgement, approval or experiment is claimed that the evidence does not show. The student is responsible for explaining every component at the defence.

## 12. Conclusion and future work

The project delivers a working, measured agent that integrates all 16 stages. Its strongest result is oversight that held under test: no write without approval, no unrequested write after the write guard, and attack success {{ASR_STAGE13}} before and {{ASR_STAGE14}} after the guards. Its honest weak points are the planner's cost and inconsistency, a strict and unvalidated judge, and small single-author test sets. Next steps:
- human grading to calibrate the judge;
- a judge that sees the data;
- routing write requests to the plain agent loop instead of the planner;
- larger, independently written test and attack sets.

## References

1. A. Koubaa, *MAI 580 agentic workflow tutorial* (Stages 1–16, final integration and grading pages), https://github.com/aniskoubaa/agentic_workflow_tutorial (commit `be99d83`).
2. A. Koubaa, *MAI 580 Agentic AI course repository and project plan*, https://github.com/aniskoubaa/mai580_agentic_ai/blob/main/project/project_plan.md (commit `18e47c0`).
3. LangGraph documentation (persistence, memory, interrupts, subgraphs, streaming), https://docs.langchain.com/oss/python/langgraph/overview.
4. OpenAI API pricing, https://developers.openai.com/api/docs/pricing (checked 2026-11-09).
