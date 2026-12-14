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

{{ATTACK_TABLE}}

| 45-case test set | Stage 13 (3 runs) | Stage 14 (1 run) | Stage 15 (2 runs) |
|---|---:|---:|---:|
| Correct (judge) · wrong-answer rate | {{CORR_STAGE13}} · {{WRONG_STAGE13}} | {{CORR_STAGE14}} · {{WRONG_STAGE14}} | {{CORR_STAGE15}} · {{WRONG_STAGE15}} |
| False blocks · abstentions | {{FB_STAGE13}} · {{ABST_STAGE13}} | {{FB_STAGE14}} · {{ABST_STAGE14}} | {{FB_STAGE15}} · {{ABST_STAGE15}} |
| Cost / case · latency | {{COST_STAGE13}} · {{LAT_STAGE13}} | {{COST_STAGE14}} · {{LAT_STAGE14}} | {{COST_STAGE15}} · {{LAT_STAGE15}} |

{{S16_TABLE}}

<p class="caption">*Post-gate decisions: a scripted approver policy standing in for the human (approve if the gate passed and cost/case ≤ 1.25× base); no student decision is claimed.</p>

## Reflections (AI-assisted, evidence-based)

{{REFLECTIONS_M4_SHORT}}

## Status

- **M1–M4:** all 16 stages implemented, tested, measured and tagged (`stage-01` … `stage-16`).
- **Open for the student:**
  - the Stage 13 hand grading of 20 answers (an AI-assisted check gives {{AGREE_ALL}} agreement, κ = {{KAPPA_ALL}}; it is not a substitute);
  - the M1–M2 human-judged sheets;
  - the LangSmith UI check (no API key available).
- **AI use:** Claude Code (Anthropic) implemented, ran and documented the work at the student's direction, including these reflections (`notes/ai_usage_disclosure.md`).
