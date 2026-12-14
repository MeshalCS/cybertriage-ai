# CyberTriage AI

CyberTriage AI is a terminal-first LangGraph project for investigating **synthetic** cybersecurity alerts. It grows through the course tutorial's stages, one capability at a time: a single model call (1), a sequential workflow (2), structured routing (3), tool use (4), a bounded ReAct loop (5), conversation memory (6), per-analyst long-term memory (7), retrieval over SOC policies (8), plan-execute-replan (9), a hybrid architecture router (10), human approval of write actions with a deterministic write guard (11), run tracing (12), a repeatable evaluation harness that drove a router fix (13), security guardrails measured with an attack set (14), answer validation with bounded retry and abstention (15), and controlled self-improvement with versioned configuration, a gate, human approval and rollback (16). It does not connect to real SIEM/XDR systems, endpoints, or threat-intelligence services.

Every record in `data/alerts.json` and every policy in `data/policies/` is fictional training data for a fictional "CyberTriage Training SOC". Addresses use documentation-reserved ranges. The Pydantic schema and loader in `app/tools.py` validate fields, identifiers, timestamps, severities, statuses, dataset labelling and IP ranges.

## Submission (MAI 580)

- **Final report (PDF):** [`notes/MAI580_Final_Project_Report.pdf`](notes/MAI580_Final_Project_Report.pdf) — https://github.com/MeshalCS/cybertriage-ai/blob/main/notes/MAI580_Final_Project_Report.pdf
- **Progress note, M4 and final status (PDF):** [`notes/MAI580_Final_Progress_Note.pdf`](notes/MAI580_Final_Progress_Note.pdf) — https://github.com/MeshalCS/cybertriage-ai/blob/main/notes/MAI580_Final_Progress_Note.pdf
- **Earlier milestone notes:** `notes/M1_report.md`, `notes/M2_progress_note.md`, `notes/M3_progress_note.md`
- **Stage tags:** `stage-01` … `stage-16`; final audit `notes/FINAL_SUBMISSION_AUDIT.md`; QA `notes/FINAL_QA_REPORT.md`

## Install

Python 3.11 is recommended; Python 3.10 is supported by the starter and works with these pinned dependencies.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
chmod 600 .env
```

Open `.env` in VS Code and set `OPENAI_API_KEY` locally; do not paste it into chat or commit `.env`. `OPENAI_MODEL` defaults to `gpt-4.1-mini`. Graph compilation and the deterministic tests work without credentials; live runs and experiments do not.

## Run

`python run.py` starts an interactive session with the final integrated system (Stage 16: input guard → router → direct / workflow / planner → authorization and approval → validation → memory → output guard). Select any earlier stage with `--stage`:

```bash
python run.py --stage 1 --question "Explain alert ALT-001"
python run.py --stage 2 --stream --question "What does a suspicious PowerShell alert mean?"
python run.py --stage 3 --question "How many critical alerts exist?"
python run.py --stage 4 --question "What is the severity of ALT-002?"
python run.py --stage 5 --question "Investigate ALT-001 and find related alerts"
python run.py --stage 8 --user analyst-a --question "Who can approve isolating a server?"
python run.py --stage 10 --user analyst-a
python run.py --stage 12 --in-memory --user analyst-a      # approvals + tracing
python run.py --stage 13 --in-memory --user analyst-a      # write guard + fixed router
python run.py --in-memory --user analyst-a                 # final system (Stage 16)
python run.py --in-memory --user guest --role viewer       # Stage 14: a read-only user
```

From Stage 6 the runner keeps a conversation thread. Checkpoints (and, from Stage 7, analyst profiles) are stored in `memory.db`, which git ignores; use `--in-memory` to keep them in RAM only. It prints the thread id; `--thread <id>` continues that conversation after a restart. Session commands: `/new` (new thread), `/state` (`graph.get_state(config).values`), `/history` (number of checkpoints), and from Stage 7 `/profile` and `/forget` (delete the stored profile). From Stage 7 the runner asks for an analyst ID at start-up (or takes `--user`).

From Stage 11, a write request (for example "Set ALT-004 to investigating with the note 'under review'.") pauses for approval. In the Stage 13 system a deterministic write guard first rejects proposals that do not match the request (wrong action, target or status; repeats; advice-only requests) and tells the agent why; the approval prompt then shows the original request next to the proposed call. the runner shows the exact tool call and asks `approve`, `reject` (with a reason) or `edit` (new JSON arguments). Writes are mocked: they validate against the dataset and append to `var/mock_actions.jsonl` (ignored by git); nothing else changes. A pending approval survives a restart: run again with `--thread <id>`. From Stage 12 every run is traced to `eval/traces.jsonl` (ignored by git) and a one-line trace summary is printed; `python eval/summary.py [log]` summarises a log.

Print a compiled Mermaid diagram with `python run.py --stage N --diagram` (subgraphs are expanded). The Stage 5 `create_agent` comparison: `python run.py --stage 5 --prebuilt --question "Explain ALT-001"`.

## Tests and validation

```bash
python -m pytest -q                                    # deterministic suite (fake models), no API key needed
RUN_LIVE_TESTS=1 python -m pytest -m live -v           # 4 opt-in tests against the real model
python scripts/validate_project.py --milestone M3 --historical
python scripts/verify_traces.py                        # Stage 12 trace logs: valid and consistent
python scripts/check_numbers.py                        # numbers quoted in the notes = raw artefacts
python scripts/final_qa.py                             # all of the above, summary in eval/results/final_qa_summary.json
python scripts/validate_m1.py                          # M1 validator (historical)
```

`validate_project.py` checks experiment inputs, evidence files, stage tags, that each historical stage builder is unchanged since its tag, that human-judged fields are still empty, secrets, and the API budget. With `--historical` it runs every stage tag's own test suite in a temporary git worktree.

## Experiments

```bash
python scripts/run_experiments.py --stage 8           # one live experiment, stages 1-13
python eval/run_eval.py                               # Stage 13: 45 cases x versions x 3 runs (resumable)
python eval/run_eval.py --report                      # rebuild the Stage 13 report without model calls
python -m scripts.experiments.stage11 --hardened      # Stage 11 experiment with the write guard
python -m scripts.experiments.router_heldout stage12 stage13   # router alone on 58 held-out requests
python eval/run_attacks.py stage13 stage14 stage15   # Stage 14 attack set (30 cases), before and after the guards
python -m scripts.experiments.stage16                # Stage 16: three improvement cycles, gate, approval, rollback
python scripts/build_final_report.py && python scripts/build_pdf.py notes/MAI580_Final_Project_Report.md notes/MAI580_Final_Progress_Note.md
```

The Stage 13 harness retries a case after an API or network failure (20/60/180 s) and aborts the run without saving it if the failure persists, so saved runs never contain outages; on macOS run long evaluations under `caffeinate -i -s`.

Each run writes `eval/results/stageNN_live_<UTC>.json` (raw rows: inputs, answers, tool calls, per-call tokens, latency, errors) and a Markdown summary, updates the manifest `eval/results/stageNN.json`, and adds the measured cost to `eval/results/cost_ledger.json`. Do not re-run unless you mean to repeat a measurement. Method and threats to validity: `notes/experiment_methodology.md`.

Human judgements are never filled automatically. An AI-assisted assessment of the same items (labelled, not a human judgement) is kept separately in `eval/review/ai_assessment/`. Build the review sheets and summarise them after filling them in:

```bash
python scripts/review.py build-sheets
python scripts/review.py summarize-stage08            # also summarize-stage09, summarize-stage10
python scripts/review.py agreement-stage13            # judge vs your 20 hand grades (agreement-stage13-ai: vs the AI-assisted grades)
python scripts/student_review.py stage13             # one item at a time (stage08/09/10 show a labelled AI suggestion; stage13 is blind)
python scripts/review.py finish                       # after reviewing: summaries, agreement, report PDFs
```

## Stage history

Each stage tag points to the commit that completed that stage:

```bash
git tag --list                       # stage-01 ... stage-13
git show stage-07:app/graph.py
```

All stage builders remain in `app/graph.py` (`build_graph` for Stage 1, then `build_stage02_graph` … `build_stage13_graph`), so earlier architectures can still be run and compared. Diagrams are in `diagrams/`; the Stage 10 chart is in `notes/figures/`.

## Documentation

| Document | Content |
|---|---|
| **`notes/MAI580_Final_Project_Report.pdf`** (source `.md`) | **Final report** (≤ 12 pages): architecture, evaluation, security, self-improvement, limitations, AI disclosure |
| **`notes/MAI580_Final_Progress_Note.pdf`** (source `.md`) | **M4 progress note** and the status of every milestone |
| `notes/M2_progress_note.md`, `notes/M3_progress_note.md` | Milestone notes: what was built, experiment tables, reflections |
| `notes/M2_report.md`, `notes/M3_report.md` | Detailed M2 and M3 results |
| `notes/M2_final_audit.md`, `notes/M3_final_audit.md` | Requirement-by-requirement status with evidence |
| `notes/FINAL_SUBMISSION_AUDIT.md` | Final submission audit: every requirement (M1–M4), its source, evidence and status; release record |
| `notes/SECURITY_AUDIT_PUBLIC_RELEASE.md` | Secret and privacy audit done before the repository was made public |
| `notes/MASTER_M2_M3_REQUIREMENTS_AUDIT.md`, `notes/MASTER_M2_M3_DELIVERABLE_MATRIX.md`, `notes/MASTER_M2_M3_EXECUTION_LOG.md` | Requirements audit, deliverables, and what was done when |
| `notes/FINAL_QA_REPORT.md` | Tests, validators, trace verification, number check, secret scan |
| `notes/M2_M3_requirements_matrix.md` | Stage 6–13 requirements traced to the tutorial |
| `notes/stage01.md` … `notes/stage16.md` | Per-stage implementation, experiment, tests, reflections, limitations |
| `notes/architecture_guide.md` | Every component, where it is and why |
| `notes/M2_M3_DEFENCE_GUIDE.md`, `notes/defence_qa_M2_M3.md` | Defence preparation and likely questions with draft answers |
| `notes/M2_student_review_packet.md`, `notes/M3_student_review_packet.md` | What the student still has to review |
| `notes/M1_report.md`, `notes/M1_final_audit.md` | M1 (Stages 1–5) |
| `notes/ai_usage_disclosure.md` | AI-tool disclosure |

## Current evidence and limits

- M1 (Stages 1–5): live runs on 2026-10-15, summarised in `notes/M1_report.md`.
- M2 (Stages 6–10): live runs on 2026-11-09, one run per experiment, measured cost USD 0.29, summarised in `notes/M2_report.md`. Headline (Stage 10, 30 requests): automatic task success of direct 37%, workflow 87%, agent 90%, hybrid 93%, at USD 0.26 / 0.73 / 0.98 / 1.69 per 1,000 requests.
- M3 (Stages 11–13), 2026-11-09:
  - **Stage 11:** 0 writes without approval and 0 after a rejection. The write guard cut wrong and duplicate executed writes from 5 to 0 in the re-run.
  - **Stage 12:** traces verified; p95 23.9 s.
  - **Stage 13:** 45 cases × 3 runs × 5 versions. The router fix cut misroutes from 12 to 5 (held-out routing 77.6% → 91.4%) and removed all unrequested writes, but judged correctness stayed flat (0.770 → 0.778). See `notes/M3_report.md`.
- M4 (Stages 14–16), 2026-12-14:
  - **Stage 14:** attack success on 30 attacks fell from 11/30 (Stage 13, no guards) to 3/30, with 0 false blocks on the 45 normal cases. The residual risk is indirect injection through planted documents.
  - **Stage 15:** validation lowered the wrong-answer rate from 17.8% to 13.3%, at about 1.7× the tokens per case.
  - **Stage 16:** three improvement cycles with a gate, approval `interrupt()` and rollback (`improve/log.jsonl`).

  See `notes/MAI580_Final_Project_Report.pdf`.
- Automatic checks are substring checks with known errors. The human-judged fields are still empty: S8 groundedness, S9 plan completion, S10 task success, and the S13 hand grading of 20 answers. AI-assisted assessments of the same items exist in `eval/review/ai_assessment/` and are not human judgements. M1's subjective fields, the reflections (AI-assisted drafts) and the AI-use disclosure also await the student. LangSmith is not connected (no key).
- `origin` is the instructor's public tutorial repository and is never pushed to. The submission repository is `https://github.com/MeshalCS/cybertriage-ai` (remote `submission`, public since 14 December 2026).

The official stage instructions are in `tutorial/index.html`; course sources and requirement conflicts are recorded in `notes/requirements_audit.md` (M1) and `notes/M2_M3_requirements_matrix.md`.
