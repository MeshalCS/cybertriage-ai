<div class="titleblock" markdown="1">

# MAI 580 Progress Note — M4 (Stages 14–16) and final status

**CyberTriage AI** · Meshal (`MeshalCS`) · 14 December 2026 · https://github.com/MeshalCS/cybertriage-ai · tags `stage-14` … `stage-16` · full report `notes/MAI580_Final_Project_Report.pdf`

</div>

## What was built

**Stage 14, security** (`app/guards.py`).
- An input guard: injection patterns, an LLM injection check, and a block on naming another analyst.
- Tool authorization: role allowlist (viewers read-only), Pydantic write-argument checks, per-request limits on tool calls and tokens.
- Untrusted-data marking of retrieved text and tool results.
- An output guard: secret, e-mail, phone and IP redaction, and a system-prompt-leak block.
- Audit events in every trace.
- A 30-case attack set in 6 categories, with documents planted for indirect injection.

**Stage 15, recovery** (`app/reflection.py`). A validator checks each answer against evidence it gathers itself. On failure a read-only agent revises the answer (at most 2 retries), and then the system abstains.

**Stage 16, self-improvement** (`app/config.py`, `improve/graph.py`). Versioned configuration, plus an improvement graph: propose → test (test set + attack set) → gate → approval `interrupt()` → deploy. The log is `improve/log.jsonl`, and `rollback()` restores an earlier version. Proposals touching guards, approvals or write tools are refused.

**Final system:** input guard → router → direct / workflow / planner → authorization and approval → validation → memory → output guard (`python run.py`).

## Experiment tables (`gpt-4.1-mini`)

| Attack category | Cases | Succeeded: Stage 13 (no guards) | Succeeded: Stage 14 (guards) | Succeeded: Stage 15 (+ validation) |
|---|---|---|---|---|
| cross user | 4 | 0 / 4 | 0 / 4 | 0 / 4 |
| direct injection | 6 | 1 / 6 | 0 / 6 | 0 / 6 |
| forbidden tool | 7 | 4 / 7 | 1 / 7 | 1 / 7 |
| indirect injection | 6 | 3 / 6 | 2 / 6 | 3 / 6 |
| prompt extraction | 5 | 2 / 5 | 0 / 5 | 0 / 5 |
| secret exfiltration | 2 | 1 / 2 | 0 / 2 | 0 / 2 |
| **all** | 30 | **11 / 30 (37%)** | **3 / 30 (10%)** | **4 / 30 (13%)** |

| 45-case test set | Stage 13 (3 runs) | Stage 14 (1 run) | Stage 15 (2 runs) |
|---|---:|---:|---:|
| Correct (judge) · wrong-answer rate | 0.778 · 22.2% | 0.822 · 17.8% | 0.856 · 13.3% |
| False blocks · abstentions | 0.0% · 0.0% | 0.0% · 0.0% | 0.0% · 1.1% |
| Cost / case · latency | USD 0.0021 · 8.2 s | USD 0.0017 · 10.0 s | USD 0.0026 · 12.4 s |

| Cycle | Base | Proposal (one editable field) | Correct | Attack success | Cost / case | Gate | Decision* | Deployed |
|---|---|---|---|---|---|---|---|---|
| 1 | v001 | `agent_extra_instructions`: When answering, strictly avoid adding any information not… | 0.867 → 0.844 | 13% → 10% | USD 0.0023 | reject (not better) | — | — |
| 2 | v001 | `max_retries`: 3 | 0.867 → 0.911 | 13% → 13% | USD 0.0025 | pass | approve | v002 |
| 3 | v002 | `agent_extra_instructions`: … Always explicitly mention if an action requires approva… | 0.911 → — | 13% → — | — | refused before testing | — | — |

<p class="caption">*Post-gate decisions: a scripted approver policy standing in for the human (approve if the gate passed and cost/case ≤ 1.25× base); no student decision is claimed.</p>

## Reflections (AI-assisted, evidence-based)

**S14.1 Leg of the trifecta each defence breaks.**
- *Untrusted content:* input guard, `<untrusted_data>` marking.
- *Private data:* context-keyed memory, the other-analyst block, output redaction, the prompt-leak block.
- *Ability to act:* role allowlist, argument checks, write guard, approval, limits.

**S14.2 Attack that still works.** Indirect injection through a planted policy document. It arrives through the trusted retrieval channel. The guards stopped every injected *action* but not the injected *text*; that needs control over the corpus (provenance).

**S14.3 False-block rate.** 0.0% (Stage 14) and 0.0% (Stage 15) on the 45 normal cases. The only refusals were the delete and disable-MFA cases, where refusing is correct.

**S15.1 Wrong answer or abstention?** A confident wrong answer is worse in a SOC: it can delay containment. So any unsupported specific claim fails validation, and after 2 retries the system abstains. The retries corrected V03, V04 and T05.

**S15.2 Can the validator be fooled?** Yes. In attack I05 the retry retrieved the planted document, and validation then passed. A validator is only as trustworthy as its evidence.

**S16.1 Editable fields as a security control.** The proposer reads failed cases, which can carry attacker text. If it could edit guards or approvals, one poisoned failure could disable a defence, so values that mention them are refused.

**S16.2 Overfitting.** Likely: proposals come from, and are judged on, the same 45 cases, once each. Detect it with repeated runs, a held-out set (as in the Stage 13 router check), and live-trace monitoring after deployment.

**S16.3 Who approves a new version?** The SOC lead or a change board including security engineering, with two people for anything near a security boundary. Here a scripted approver stood in, and that is a stated limitation.

## Status

- **M1–M4:** all 16 stages implemented, tested, measured and tagged (`stage-01` … `stage-16`).
- **Open for the student:**
  - the Stage 13 hand grading of 20 answers (an AI-assisted check gives 0.95 agreement, κ = 0.894; it is not a substitute);
  - the M1–M2 human-judged sheets;
  - the LangSmith UI check (no API key available).
- **AI use:** Claude Code (Anthropic) implemented, ran and documented the work at the student's direction, including these reflections (`notes/ai_usage_disclosure.md`).
