# CyberTriage AI

CyberTriage AI is a terminal-first LangGraph project for investigating **synthetic** cybersecurity alerts. It grows through the course tutorial's stages, one capability at a time: a single model call (1), a sequential workflow (2), structured routing (3), tool use (4), a bounded ReAct loop (5), conversation memory (6), per-analyst long-term memory (7), retrieval over SOC policies (8), plan-execute-replan (9) and a hybrid architecture router (10). It does not connect to real SIEM/XDR systems, endpoints, or threat-intelligence services.

Every record in `data/alerts.json` and every policy in `data/policies/` is fictional training data for a fictional "CyberTriage Training SOC". Addresses use documentation-reserved ranges. The Pydantic schema and loader in `app/tools.py` validate fields, identifiers, timestamps, severities, statuses, dataset labelling and IP ranges.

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

`python run.py` starts an interactive session with the latest stage (10). Select any stage with `--stage`:

```bash
python run.py --stage 1 --question "Explain alert ALT-001"
python run.py --stage 2 --stream --question "What does a suspicious PowerShell alert mean?"
python run.py --stage 3 --question "How many critical alerts exist?"
python run.py --stage 4 --question "What is the severity of ALT-002?"
python run.py --stage 5 --question "Investigate ALT-001 and find related alerts"
python run.py --stage 8 --user analyst-a --question "Who can approve isolating a server?"
python run.py --stage 10 --user analyst-a
```

From Stage 6 the runner keeps a conversation thread. Checkpoints (and, from Stage 7, analyst profiles) are stored in `memory.db`, which git ignores; use `--in-memory` to keep them in RAM only. It prints the thread id; `--thread <id>` continues that conversation after a restart. Session commands: `/new` (new thread), `/state` (`graph.get_state(config).values`), `/history` (number of checkpoints), and from Stage 7 `/profile` and `/forget` (delete the stored profile). From Stage 7 the runner asks for an analyst ID at start-up (or takes `--user`).

Print a compiled Mermaid diagram with `python run.py --stage N --diagram` (subgraphs are expanded). The Stage 5 `create_agent` comparison: `python run.py --stage 5 --prebuilt --question "Explain ALT-001"`.

## Tests and validation

```bash
python -m pytest -q                                    # 96 deterministic tests, no API key needed
RUN_LIVE_TESTS=1 python -m pytest -m live -v           # 4 opt-in tests against the real model
python scripts/validate_project.py --milestone M2 --historical
python scripts/validate_m1.py                          # M1 validator (historical)
```

`validate_project.py` checks experiment inputs, evidence files, stage tags, that each historical stage builder is unchanged since its tag, that human-judged fields are still empty, secrets, and the API budget. With `--historical` it runs every stage tag's own test suite in a temporary git worktree.

## Experiments

```bash
python scripts/run_experiments.py --stage 8           # one live experiment, stages 1-10
```

Each run writes `eval/results/stageNN_live_<UTC>.json` (raw rows: inputs, answers, tool calls, per-call tokens, latency, errors) and a Markdown summary, updates the manifest `eval/results/stageNN.json`, and adds the measured cost to `eval/results/cost_ledger.json`. Do not re-run unless you mean to repeat a measurement. Method and threats to validity: `notes/experiment_methodology.md`.

Human judgements are never filled automatically. Build the review sheets and summarise them after filling them in:

```bash
python scripts/review.py build-sheets
python scripts/review.py summarize-stage08            # also summarize-stage09, summarize-stage10
```

## Stage history

Each stage tag points to the commit that completed that stage:

```bash
git tag --list                       # stage-01 ... stage-10
git show stage-07:app/graph.py
```

All stage builders remain in `app/graph.py` (`build_graph` for Stage 1, then `build_stage02_graph` … `build_stage10_graph`), so earlier architectures can still be run and compared. Diagrams are in `diagrams/`; the Stage 10 chart is in `notes/figures/`.

## Documentation

| Document | Content |
|---|---|
| `notes/M2_progress_note.md` | M2 milestone note: what was built, experiment tables, reflection drafts |
| `notes/M2_report.md` | Detailed M2 results |
| `notes/M2_final_audit.md` | Requirement-by-requirement status with evidence |
| `notes/M2_M3_requirements_matrix.md` | Stage 6–13 requirements traced to the tutorial |
| `notes/stage06.md` … `notes/stage10.md` | Per-stage implementation, experiment, tests, reflections, limitations |
| `notes/architecture_guide.md` | Every component, where it is and why |
| `notes/defence_qa_M2_M3.md` | Likely defence questions with draft answers |
| `notes/M2_student_review_packet.md` | What the student still has to review |
| `notes/M1_report.md`, `notes/M1_final_audit.md` | M1 (Stages 1–5) |
| `notes/ai_usage_disclosure.md` | AI-tool disclosure |

## Current evidence and limits

- M1 (Stages 1–5): live runs on 2026-10-15, summarised in `notes/M1_report.md`.
- M2 (Stages 6–10): live runs on 2026-11-09, one run per experiment, measured cost USD 0.29, summarised in `notes/M2_report.md`. Headline (Stage 10, 30 requests): automatic task success of direct 37%, workflow 87%, agent 90%, hybrid 93%, at USD 0.26 / 0.73 / 0.98 / 1.69 per 1,000 requests.
- Automatic checks are substring checks with known errors; groundedness (S8), plan completion (S9) and task-success confirmation (S10) await student review, as do M1's subjective fields, all reflections and the AI-use disclosure.
- `origin` is the public tutorial repository and is never pushed to. The private submission repository is `https://github.com/MeshalCS/cybertriage-ai` (remote `submission`).

The official stage instructions are in `tutorial/index.html`; course sources and requirement conflicts are recorded in `notes/requirements_audit.md` (M1) and `notes/M2_M3_requirements_matrix.md`.
