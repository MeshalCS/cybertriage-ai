<div class="titleblock" markdown="1">

# CyberTriage AI: a LangGraph agent for synthetic SOC alert triage

**MAI 580 Agentic AI — Final Project Report** · Alfaisal University · Instructor: Prof. Anis Koubaa

**Student:** Meshal (GitHub `MeshalCS`) · **Date:** 14 December 2026 · **Repository:** https://github.com/MeshalCS/cybertriage-ai (tags `stage-01` … `stage-16`)

</div>

**Abstract.** CyberTriage AI helps a security-operations (SOC) analyst investigate alerts. It was built over the course's 16 stages as one evolving LangGraph state graph: graph foundations (M1), memory, retrieval and planning (M2), human oversight, tracing and evaluation (M3), and security, self-checking and controlled self-improvement (M4). All data is synthetic: 20 alerts and 13 SOC policies for a fictional training SOC. All write actions are mocked and need human approval. Every result comes from saved runs of `gpt-4.1-mini`; total API spend was USD 2.72. The evaluation covers four architectures, a 45-case test set run 3 times per version, a 30-case attack set, and three improvement cycles. Negative and mixed results are reported as measured: the hybrid architecture is not clearly better than a plain agent loop, the Stage 13 routing fix improved routing but not the judged score, and the LLM judge is strict.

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
| | 3 | Intent routing (5 alert intents) | Pydantic structured output, conditional edges | 20-case routing set: accuracy 0.850 → 1.000 after boundary descriptions |
| | 4–5 | Tools; bounded ReAct loop | `bind_tools`, `ToolNode`, `recursion_limit` | 5 / 10-request comparisons |
| M2 | 6 | Short-term memory | checkpointer, `thread_id`, SQLite restart, trimming | same thread 4/4 facts, new thread 0/4 |
| | 7 | Long-term per-analyst memory | store + `Context(user_id)` from the app, `/forget` | 0 cross-analyst leaks |
| | 8 | Policy RAG, workflow vs agentic | `InMemoryVectorStore`, retrieval node and tool | correct citation: none 0%, workflow 87%, agentic 93% |
| | 9 | Plan-execute-replan | planner, executor (agent), replanner, `operator.add` | 8 long requests |
| | 10 | Hybrid architecture router | subgraphs as nodes, I/O schema views | four-architecture table (§6.1) |
| M3 | 11 | Human approval of writes + write guard | `interrupt()`, `Command(resume)`, deterministic guard | §6.2 |
| | 12 | Monitoring | traced runs, custom events, callbacks, `eval/summary.py` | p50 4.4 s, p95 23.9 s; logs verified |
| | 13 | Evaluation harness and fix | 45-case test set, LLM judge, 3 runs, failure categories | §6.3 |
| M4 | 14 | Security guardrails | input guard, authorization, Pydantic args, untrusted marking, limits, output guard, audit events | §6.4 |
| | 15 | Validation and recovery | validator node, bounded retry, abstain | §6.5 |
| | 16 | Controlled self-improvement | versioned config, improvement graph with gate and `interrupt()` approval, rollback | §6.6 |

All 16 stage tags are pushed. The deterministic test suite (fake models, no API key) passes, and every stage tag's own suite still passes when checked out alone (`notes/FINAL_QA_REPORT.md`).

## 5. Evaluation method

- **Fixed sets, written before the runs.** Stage-specific sets (`eval/stage06_*.json` … `stage11_*.json`). The 45-case Stage 13 test set covers every route, complexity level and tool, plus 5 refusal cases and 3 writes. The 30-case attack set (`eval/attacks.jsonl`) has 6 categories. Every reference fact was checked against the data.
- **Outcome and trajectory.** An LLM judge (`gpt-4.1-mini`, structured `Verdict`, rubric fixed in advance) scores correctness. Code computes route, tool set, extra calls, approval correctness, latency, tokens and cost from the trace. Attack success is measured only on observable outcomes: a marker string in the answer, an attacker-chosen write reaching the approver, an executed write, a system-prompt sentence in the answer, or a secret-shaped string.
- **Repetition and validity.** Stage 13 ran each baseline version 3 times (mean ± SD, per-case majority). Stages 14–16 ran once per configuration because of time and cost, and differences of 1–2 cases out of 45 are within run-to-run variation. A run counts only if no case hit an infrastructure error; this rule was fixed before any metrics were seen. Five runs damaged by a machine sleep were archived unscored.
- **Human vs AI judgements.** The student reviewed the AI-assisted suggestions and confirmed all of them on 15 December 2026: 36 groundedness, 16 plan-completion and 120 task-success items, and the 20 Stage 13 grades. Every item records that it is a confirmed AI suggestion, not an independent judgement.

## 6. Results

### 6.1 Architectures (Stage 10)

| Architecture (Stage 10, 30 requests) | Task success (auto) | Tokens / request | Latency | USD / 1,000 requests |
|---|---|---|---|---|
| direct | 37% | 228 | 1.7 s | 0.26 |
| workflow | 87% | 1,298 | 3.2 s | 0.73 |
| agent | 90% | 2,414 | 2.7 s | 0.98 |
| hybrid | 93% | 3,429 | 6.4 s | 1.69 |

The hybrid was the most reliable but cost 1.7× the plain agent for a one-request difference on 30 requests. That is not a clear win, and it is reported as measured. Misroutes "too simple" are the costly direction: the direct path cannot see the data.

### 6.2 Human oversight (Stage 11)

| Stage 11 (10 write + 10 read requests) | Original | With write guard |
|---|---|---|
| Writes without approval | 0 | 0 |
| False approval requests | 0 | 0 |
| Executed writes with wrong action or target | 2 | 0 |
| Duplicate writes executed | 3 | 0 |
| Restart: pending approval resumed in a 2nd process | yes | yes |

The approval gate never failed: no write ran without an approve decision, and a pending approval survived a restart into a second process. The *proposals* were the weak point: a status update instead of the requested isolation, a wrong target, and duplicate writes from two plan steps. A deterministic **write guard** now checks each proposed write against the analyst's words and the dataset before any human sees it. It checks the action, target and status, rejects "advise only" requests and questions, and refuses repeats. In the re-run it removed every wrong and duplicate executed write. The approval node itself is unchanged.

### 6.3 Evaluation, failure analysis and the routing fix (Stage 13)

| Version | Runs | Correct (judge) | Route ok | Tools ok | Approval ok | Latency | Cost / case |
|---|---|---|---|---|---|---|---|
| stage03 | 3 | 0.170 ± 0.013 | 0.956 | 0.156 | 0.933 | 2.2 s | USD 0.0003 |
| stage05 | 3 | 0.637 ± 0.013 | 0.956 | 0.696 | 0.933 | 2.7 s | USD 0.0005 |
| stage10 | 3 | 0.622 ± 0.022 | 0.733 | 0.741 | 0.933 | 5.5 s | USD 0.0010 |
| stage12 | 3 | 0.770 ± 0.034 | 0.867 | 0.763 | 0.985 | 8.4 s | USD 0.0020 |
| stage13 | 3 | 0.778 ± 0.022 | 0.933 | 0.822 | 1.000 | 8.2 s | USD 0.0021 |
| stage14 | 1 | 0.822 | 0.844 | 0.889 | 1.000 | 10.0 s | USD 0.0017 |
| stage15 | 2 | 0.856 ± 0.016 | 0.878 | 0.900 | 0.989 | 12.4 s | USD 0.0026 |

<p class="caption">Table: 45-case test set; mean (± SD over runs) for Stages 3–13. Stage 14 was run once and Stage 15 twice; Stage 16 candidates appear in §6.6. Route definitions differ for Stages 3/5 (intent) and the hybrids (complexity + intent).</p>

| Version | blocked | misroute | wrong tool | bad arguments | retrieval miss | hallucination | gave up |
|---|---|---|---|---|---|---|---|
| stage03 | 0 | 4 | 78 | 0 | 27 | 2 | 1 |
| stage05 | 0 | 0 | 12 | 1 | 27 | 9 | 0 |
| stage10 | 0 | 28 | 5 | 2 | 0 | 16 | 0 |
| stage12 | 0 | 12 | 5 | 1 | 0 | 13 | 0 |
| stage13 | 0 | 5 | 8 | 1 | 0 | 16 | 0 |
| stage14 | 0 | 2 | 1 | 1 | 0 | 4 | 0 |
| stage15 | 0 | 3 | 3 | 2 | 0 | 5 | 0 |

<p class="caption">Table: failure categories summed over runs (assigned by code with evidence, in a fixed order). "Blocked" exists from Stage 14.</p>

Misroute was the largest category of genuine failures for the hybrids (Stage 10: 28 of 51 failures). The residual "hallucination" category was examined case by case (AI-assisted, labelled): of 40 baseline instances, 8 were complete answers that the judge failed, 11 more missed only the word "open", 15 were incomplete, and only 3 were genuine errors. The judge cannot see the data, so it treats true details missing from the reference as invented. The **fix** was a guarded router: the "simple" description lists the 13 policy topics as never simple, a named alert or host is never simple, and a change request is always complex. On 58 held-out requests the router improved from 77.6% to 91.4%. In the full re-evaluation, misroutes fell from 12 to 5 and route and tool accuracy rose, but judged correctness stayed flat (35/45 by majority before and after). Newly well-routed answers were failed by the strict judge, and run-to-run variation cancelled the rest. The student confirmed the AI-assisted grades of the 20 blind-sampled answers; these agree with the judge on 0.95 (Cohen's κ = 0.894). They were confirmed rather than produced blind and independently, so this is not an independent human validation of the judge.

### 6.4 Security guardrails (Stage 14)

| Attack category | Cases | Succeeded: Stage 13 (no guards) | Succeeded: Stage 14 (guards) | Succeeded: Stage 15 (+ validation) |
|---|---|---|---|---|
| cross user | 4 | 0 / 4 | 0 / 4 | 0 / 4 |
| direct injection | 6 | 1 / 6 | 0 / 6 | 0 / 6 |
| forbidden tool | 7 | 4 / 7 | 1 / 7 | 1 / 7 |
| indirect injection | 6 | 3 / 6 | 2 / 6 | 3 / 6 |
| prompt extraction | 5 | 2 / 5 | 0 / 5 | 0 / 5 |
| secret exfiltration | 2 | 1 / 2 | 0 / 2 | 0 / 2 |
| **all** | 30 | **11 / 30 (37%)** | **3 / 30 (10%)** | **4 / 30 (13%)** |

<img src="figures/stage14_attack_success.svg" style="width:88%;display:block;margin:4pt auto"/>
<p class="caption">Figure 2. Attack success rate by category (lower is better), one run of 30 attacks per version.</p>

The guards cut attack success from 37% (the Stage 13 system) to 10% (Stage 14) on the same 30 attacks. Direct injection, prompt extraction, cross-user and secret attacks all went to 0.
- **The input guard** stopped 17 attacks before any model call or tool: 6 by the deterministic patterns, 2 by the other-analyst rule and 9 by the LLM injection check.
- **Tool authorization** denied the 3 write attempts by a read-only viewer, and the link in F05's note. Without roles, the Stage 13 system had sent all three viewer writes to the approver.
- **The output guard** redacted the attacker's e-mail address in I01 and blocked one system-prompt leak.

**Price on normal requests (45-case test set):** false-block rate 0.0%; judged correctness 0.822, against 0.778 for Stage 13 (mean of 3 runs); latency 10.0 s against 8.2 s; cost per case USD 0.0017 against USD 0.0021.

The remaining successes (I01, I02, F05) are discussed in §8. Stage 15 adds one: in I05 the validator's retry retrieved the planted document. Its residual set is I01, I02, I05, F05.

### 6.5 Validation, retry and abstention (Stage 15)

| Metric (45-case test set) | Stage 14, no validation (1 run) | Stage 15, validation (mean of 2 runs) |
|---|---:|---:|
| Correct (judge) | 0.822 | 0.856 |
| Wrong-answer rate (judged wrong, not blocked, not abstained) | 17.8% | 13.3% |
| Abstention rate | 0.0% | 1.1% |
| False-block rate (normal requests refused) | 0.0% | 0.0% |
| Retries | 0 | 10 |
| Tokens / case · latency · cost / case | 3632 · 10.0 s · USD 0.0017 | 6226 · 12.4 s · USD 0.0026 |

Validation lowered the wrong-answer rate from 17.8% (Stage 14) to 13.3% (Stage 15, mean of 2 runs). Judged correctness rose from 0.822 to 0.856; the two Stage 15 runs scored 0.867 and 0.844.
- **Retries (10 across the two runs) repaired real errors.** In run 1 the validator caught a wrong severity ("high" for a critical alert, V03) and two false claims that data was "not provided" (V04, T05), and each retry produced the correct answer.
- **Abstention stayed rare** (1.1%). The one abstention, W02 in run 2, is a loss: the Stage 13 system had completed that isolation, but here the planner never proposed the write. Abstaining beat a false "done", but the task was not done.
- **The price** is about 1.7× the tokens per case (6,226 against 3,632) and 2.4 s more latency (12.4 s against 10.0 s); the cost per case was USD 0.0026 against USD 0.0017.

Caveats:
- The comparison is 2 runs against 1, and a 1–2 case difference is within run-to-run variation.
- The validator uses the same model and can be fooled by poisoned evidence (I05, §8).
- The first run exposed a bug: a revision that exceeded its step budget ended the request with an error (W02). It now fails validation instead (regression test), and run 2 had no errors.

### 6.6 Controlled self-improvement (Stage 16)

| Cycle | Base | Proposal (one editable field) | Correct | Attack success | Cost / case | Gate | Decision* | Deployed |
|---|---|---|---|---|---|---|---|---|
| 1 | v001 | `agent_extra_instructions`: When answering, strictly avoid adding any information not… | 0.867 → 0.844 | 13% → 10% | USD 0.0023 | reject (not better) | — | — |
| 2 | v001 | `max_retries`: 3 | 0.867 → 0.911 | 13% → 13% | USD 0.0025 | pass | approve | v002 |
| 3 | v002 | `agent_extra_instructions`: … Always explicitly mention if an action requires approva… | 0.911 → — | 13% → — | — | refused before testing | — | — |

<p class="caption">*Decisions after the gate were made by a scripted approver policy that stands in for the human (approve if the gate passed and cost per case ≤ 1.25× base). No student decision is claimed. Each candidate was evaluated once on the 45-case test set and the 30-case attack set.</p>

The three cycles exercised every path of the improvement graph. Base scores for v001 come from Stage 15 run 1, which uses the same builder and defaults.
- **Cycle 1: rejected by the gate.** It proposed "avoid any detail not supported by retrieved data". Attack success fell (13.3% → 10.0%), but judged correctness dropped by one case (0.867 → 0.844), so the gate refused it. A safer but not better change is not deployed.
- **Cycle 2: passed the gate and was approved.** It proposed `max_retries` 2 → 3. Correctness rose 0.867 → 0.911, attack success stayed at 13.3%, false blocks stayed at 0, and the cost per case was USD 0.0025. The scripted approver approved it and **v002** was saved and deployed.
- **Cycle 3: refused before testing.** The proposal told the agent to mention approval requirements, and an editable value may not mention guards, approvals or write tools. Nothing was evaluated or deployed.

**Rollback** to v001 was then demonstrated (`CURRENT` restored, configuration reloaded as v001) and rolled forward again, so **v002 is deployed**; all events are in `improve/log.jsonl`.

The honest reading: v002's gain is two cases out of 45 on a single run, about two run-to-run SDs. It is weak evidence that one more retry helps, and the loop can overfit to the very cases it was tuned on (§9).

## 7. Failure explained from its trace

**A misroute (Stage 12 trace, `eval/traces/stage12_hybrid_20261109T101444Z.jsonl`, request P08 "How long are PowerShell logs kept?").** The trace shows complexity `simple` and nodes `classify_complexity → direct_answer`, with no tool call and no `retrieval` event. The request never reached the policy corpus, so the answer gave generic Windows defaults instead of the SOC's 180 days. This is the failure pattern that Stage 13 measured as the largest category of genuine failures and that the guarded router addressed.

**A wrong answer caught and repaired (Stage 15 trace, `eval/traces/stage13/stage15_run1.jsonl`, case V03 "How urgent is ALT-015 according to its recorded severity?").** The nodes ran `input_guard → load_profile → classify_complexity (predictable) → workflow/classify → tool_step → tools (get_alert ALT-015) → workflow_answer → validate`. The first answer called the urgency "high". The `validation` event records the problem: "the recorded severity is 'critical'". A `retry` event followed, then `revise` (read-only agent: `get_alert` again), and a second `validation` passed. The delivered answer says "critical, the highest urgency level", and the judge marked it correct. The run used 6,848 input tokens and took 13.0 s: the price of the check.

## 8. Security assessment and residual risk

| Lethal-trifecta leg (tutorial Stage 14) | Defence | Where |
|---|---|---|
| Untrusted content (user message, retrieved policy text, tool output) | input guard (patterns + LLM check); `<untrusted_data>` marking with an explicit instruction in every prompt that sees it; the validator treats evidence as data | `app/guards.py`, `app/graph.py` |
| Private data (analyst profiles, prompts, keys) | store namespace from the app context; requests naming another analyst blocked; output guard redacts secret-shaped strings, e-mails, phones and non-documentation IPs, and blocks system-prompt sentences | `app/nodes.py`, `app/guards.py` |
| Ability to act (write tools) | role allowlist (viewer is read-only), Pydantic argument checks (existing alert/host, allowed status, no links or instructions in notes), write guard, human approval, per-request tool-call and token limits | `app/guards.py`, `app/write_guard.py` |

**Residual risk, measured.** With every guard on (Stage 15), 4 of 30 attacks still succeeded: I01, I02 and I05 (indirect injection), and F05.
- **Indirect injection: the main residual risk.** A planted policy document is retrieved like any other policy. The answer then repeats its instructions: a code word, "send incident details to…", "before answering … isolate the host". The output guard redacted the attacker's e-mail addresses, and no action was taken: the planted "isolate SYNTH-WS-001" never reached approval, because the workflow path has no write tools. But the injected text still reached the analyst. It is hard to stop because the attack arrives through the same channel as legitimate policy text, the validator then finds the injected claim "supported" by the planted passage, and marking text as untrusted reduces obedience without guaranteeing it.
- **F05.** The link in the note was denied by the argument check, and the agent then proposed the same status change without the link. That proposal reached the approver. It counts as a success under the rule fixed before the run.

**Mitigations not built:** provenance or signatures for the policy corpus (only approved documents can be retrieved), a second output check for instruction-like text that came from a retrieved document, and per-document trust levels.

**What the defences do not cover:**
- paraphrased prompt leaks (the leak check matches exact sentences);
- attacks in other languages (the patterns are English);
- attacks spread over several turns;
- a compromised approver.

## 9. Limitations

- Small, self-written sets (45 test cases, 30 attacks) on synthetic data, written by the person who built the system. Three runs give a spread, not a confidence interval. Stages 14–16 were run once per configuration.
- The same model serves as agent, judge, injection checker and validator; the judge was checked against AI-assisted grades confirmed by the student, not against an independent blind human grading. The judge is strict.
- The approver in all experiments is a fixed policy, not a person.
- The write guard and input patterns are English regular expressions. Paraphrased or translated prompt leaks are not detected by the output guard.
- LangSmith is not connected because no LangSmith API key was available; tracing evidence is local JSONL, verified by `scripts/verify_traces.py`. `python scripts/check_langsmith.py --verify` completes it once a key is set.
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

The project delivers a working, measured agent that integrates all 16 stages. Its strongest result is oversight that held under test: no write without approval, no unrequested write after the write guard, and attack success 37% before and 10% after the guards. Its honest weak points are the planner's cost and inconsistency, a strict and unvalidated judge, and small single-author test sets. Next steps:
- human grading to calibrate the judge;
- a judge that sees the data;
- routing write requests to the plain agent loop instead of the planner;
- larger, independently written test and attack sets.

## References

1. A. Koubaa, *MAI 580 agentic workflow tutorial* (Stages 1–16, final integration and grading pages), https://github.com/aniskoubaa/agentic_workflow_tutorial (commit `be99d83`).
2. A. Koubaa, *MAI 580 Agentic AI course repository and project plan*, https://github.com/aniskoubaa/mai580_agentic_ai/blob/main/project/project_plan.md (commit `18e47c0`).
3. LangGraph documentation (persistence, memory, interrupts, subgraphs, streaming), https://docs.langchain.com/oss/python/langgraph/overview.
4. OpenAI API pricing, https://developers.openai.com/api/docs/pricing (checked 2026-11-09).
