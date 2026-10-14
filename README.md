# CyberTriage AI

CyberTriage AI is a terminal-first LangGraph project for investigating **synthetic** cybersecurity alerts. It grows through the course tutorial's Stages 1–5: a single model call, a sequential workflow, structured routing, one-round tool use, and a bounded ReAct loop. It does not connect to real SIEM/XDR systems, endpoints, or threat-intelligence services.

Every record in `data/alerts.json` is fictional training data. Addresses use documentation-reserved ranges. The Pydantic schema and loader in `app/tools.py` validate fields, identifiers, timestamps, severities, statuses, dataset labeling, and IP ranges.

## Install

Python 3.11 is recommended; Python 3.10 is supported by the starter and works with these pinned dependencies.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Set `OPENAI_API_KEY` in `.env` for live model requests. `OPENAI_MODEL` defaults to `gpt-4.1-mini`. Do not commit `.env`. Graph compilation and deterministic tests work without credentials; live experiments do not.

## Run

Run an interactive Stage 5 session:

```bash
python run.py
```

Select a stage and provide one request:

```bash
python run.py --stage 1 --question "Explain alert ALT-001"
python run.py --stage 2 --stream --question "What does a suspicious PowerShell alert mean?"
python run.py --stage 3 --question "How many critical alerts exist?"
python run.py --stage 4 --question "What is the severity of ALT-002?"
python run.py --stage 5 --question "Investigate ALT-001 and find related alerts"
```

Print compiled Mermaid diagrams with `python run.py --stage 4 --diagram`. The prebuilt comparison can be run with `python run.py --stage 5 --prebuilt --question "Explain ALT-001"`; its diagram can be printed with `--diagram --prebuilt`.

## Tests and experiments

```bash
python -m pytest -v
python scripts/validate_m1.py
```

After configuring credentials, run one live experiment at a time:

```bash
python scripts/run_experiments.py --stage 1
```

Use stages `1` through `5`. Raw live runs are written to timestamped JSON files in `eval/results/`. Stage 3 scoring requires manually reviewing every request label and changing its `label_status` to `confirmed`. Subjective quality/task-success fields remain for student review. No results are inferred when usage metadata is missing.

## Stage history

Each stage tag points to its own implementation commit:

```bash
git tag --list
git show stage-04:app/graph.py
```

Architecture diagrams are in `diagrams/`; the handwritten Stage 5 graph is separate from `diagrams/stage05_prebuilt.mmd`, which shows the `create_agent` comparison. Stage builders remain in `app/graph.py` so earlier workflows can be tested independently.

## Current evidence and limits

- The deterministic suite currently covers graph routing, state updates, tools, sequential tool rounds, recursion failure, and prebuilt-agent compilation.
- Live model experiments are blocked until `OPENAI_API_KEY` is configured. Existing result manifests explicitly record this; they contain no fabricated responses or scores.
- Routing labels are draft annotations pending student confirmation. Reflections and AI-use disclosure also require student review.
- Stage 4 executes one tool round. Stage 5 can loop, but only up to its configured recursion limit.
- This clone's `origin` is the public tutorial repository. A private submission repository and instructor access have not been configured; do not push to the starter remote.

The official stage instructions are in `tutorial/index.html`. Course policy and project rubric are linked in `notes/requirements_audit.md`.
