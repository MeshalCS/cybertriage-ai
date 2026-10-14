# M1 Final Compliance Audit

Audit date: 2026-10-15
Scope: tutorial Stages 1–5 plus user-requested CyberTriage adaptations. `PASS` is used only where repository evidence exists. Public-source conflicts and local blockers are retained below.

| ID | Requirement | Source | Implemented | Tested | Evidence | Status | Remaining issue |
|---|---|---|---|---|---|---|---|
| R-01 | One terminal-first LangGraph app; synthetic local data; no real security systems, databases, containers, frontend, or multiple agents | Tutorial; user brief | Yes | Yes | `app/`, `data/alerts.json`, `README.md` | PASS | None for M1 scope |
| R-02 | Requirements audit created before implementation | User brief | Yes | Yes | `notes/requirements_audit.md` | PASS | None |
| R-03 | Configurable pinned stack, no key in code, `.env.example`, ignored `.env` | Tutorial; user brief | Yes | Yes | `requirements.txt`, `app/llm.py`, `.env.example`, `.gitignore` | PASS | Student must configure a private key locally |
| R-04 | Deterministic mocks; no fabricated live outputs when key is absent | User brief | Yes | Yes | `tests/test_stage01.py`–`test_stage05.py`; `eval/results/` | PASS | Live experiments remain blocked |
| R-05 | At least 20 synthetic records, required fields/categories/severities/hosts/statuses/reserved IPs and validated schema | User brief | Yes | Yes | `data/alerts.json`, `app/tools.py`, `tests/test_stage04.py` | PASS | None |
| R-06 | Stage 1 single-node graph, reducer, execution, diagram, tests, notes | Tutorial Stage 1; user brief | Yes | Yes | `app/graph.py`, `diagrams/stage01.mmd`, `tests/test_stage01.py`, `notes/stage01.md` | PASS | Live model response not measured; see R-07 |
| R-07 | Five-question Stage 1 experiment and separate-run memory test | Tutorial Stage 1; user brief | Planned | No live run | `eval/stage01_questions.json`, `eval/results/stage01.json` | BLOCKED | Configure API key; record actual responses and memory observation |
| R-08 | Stage 1 official and domain reflection answers | Tutorial Stage 1; user brief | Drafted | N/A | `notes/stage01.md` | NEEDS STUDENT REVIEW | Confirm actual observations and personal reflection |
| R-09 | Stage 2 sequential nodes, state propagation, streaming, diagram, tests | Tutorial Stage 2; user brief | Yes | Yes | `app/graph.py`, `tests/test_stage02.py`, `diagrams/stage02.mmd` | PASS | None for structural requirement |
| R-10 | Same ten Stage 1/2 inputs, quality rubric, latency/tokens and comparison | Tutorial Stage 2; user brief | Inputs/rubric ready | No live run | `eval/stage02_questions.json`, `eval/results/stage02.json` | BLOCKED | Configure key; rate answers and retain actual metadata |
| R-11 | Stage 2 reflection answers | Tutorial Stage 2; user brief | Drafted | N/A | `notes/stage02.md` | NEEDS STUDENT REVIEW | Confirm answers in own words |
| R-12 | Stage 3 structured five-intent graph routing and five answer branches | Tutorial Stage 3; user brief | Yes | Yes | `app/nodes.py`, `app/graph.py`, `tests/test_stage03.py`, `diagrams/stage03.mmd` | PASS | Uses requested cyber taxonomy as domain adaptation |
| R-13 | Twenty manually confirmed requests, accuracy/confusion table, original/revised comparison | Tutorial Stage 3; user brief | Draft set only | No live run | `eval/routing.jsonl`, `eval/results/stage03.json` | BLOCKED | Confirm all draft labels; configure key; run both classifier descriptions and record predictions/confusion |
| R-14 | Stage 3 official/domain reflections | Tutorial Stage 3; user brief | Drafted | N/A | `notes/stage03.md` | NEEDS STUDENT REVIEW | Student must confirm ambiguous-case rationale |
| R-15 | Three validated read-only Stage 4 tools, ToolNode, tools_condition, one round, ToolMessages | Tutorial Stage 4; user brief | Yes | Yes | `app/tools.py`, `app/graph.py`, `tests/test_stage04.py`, `diagrams/stage04.mmd` | PASS | None for structural requirement |
| R-16 | Stage 4 data prompts and multi-step limitation experiment | Tutorial Stage 4; user brief | Inputs ready | Mocked graph path only | `eval/stage04_requests.json`, `eval/results/stage04.json`, `tests/test_stage04.py` | BLOCKED | Live tool selection/limitation outcome not observed |
| R-17 | Stage 4 reflection answers | Tutorial Stage 4; user brief | Drafted | N/A | `notes/stage04.md` | NEEDS STUDENT REVIEW | Confirm answers in own words |
| R-18 | Stage 5 ReAct loop, two additional tools, bounded recursion and explicit failure | Tutorial Stage 5; user brief | Yes | Yes | `app/graph.py`, `app/tools.py`, `tests/test_stage05.py`, `diagrams/stage05.mmd` | PASS | No live model run |
| R-19 | `create_agent` comparison and both diagrams | Tutorial Stage 5; user brief | Yes | Compiles offline | `build_prebuilt_agent`, `tests/test_stage05.py`, `diagrams/stage05_prebuilt.mmd` | PASS | Live quality/cost comparison not measured |
| R-20 | Ten multi-step investigations, success rubric, sequential task, and comparison with Stage 4, handwritten Stage 5, and prebuilt `create_agent` | Tutorial Stage 5; user brief | Inputs/rubric ready | No live run | `eval/stage05_requests.json`, `eval/results/stage05.json`, `scripts/run_experiments.py` | BLOCKED | Configure key and review task outcomes; unnecessary live tool use unassessed |
| R-21 | Stage 5 reflection answers | Tutorial Stage 5; user brief | Drafted | N/A | `notes/stage05.md` | NEEDS STUDENT REVIEW | Confirm answers in own words |
| R-22 | Mocked tests for every stage and full `python -m pytest -v` | Tutorial; user brief | Yes | 24 passed, 0 failed | `tests/test_stage01.py`–`test_stage05.py`, `tests/test_experiment_metrics.py`; validator output | PASS | Tests are not live model tests |
| R-23 | Mermaid diagram for each stage and prebuilt comparison | Tutorial; user brief | Yes | Generated graph shapes checked | `diagrams/stage01.mmd`–`stage05.mmd`, `stage05_prebuilt.mmd` | PASS | None |
| R-24 | Five distinct stage commits/tags in historical order | Tutorial; user brief | Yes | Verified by validator | `git tag --list`; commits `83fafe7`, `ad464f3`, `de78120`, `7757631`, `269979d` | PASS | Tags are local; not pushed |
| R-25 | Private submission repo shared with instructor; no remote operations without permission | Tutorial; course repo; user brief | Private repo created; instructor invited | GitHub settings confirm private visibility and pending invite | `https://github.com/MeshalCS/cybertriage-ai`, local `submission` remote; public `origin` unchanged | BLOCKED | Instructor must accept invitation; user must approve any push; no push performed |
| R-26 | Reproducible actual raw result rows; no invented metrics | User brief | Harness and blocker manifests ready | No live experiments | `scripts/run_experiments.py`, `eval/results/` | BLOCKED | API key absent; no live result rows exist |
| R-27 | README install/config/run/tests/experiments/tags/diagrams/limitations | Tutorial; user brief | Yes | CLI and tests checked | `README.md` | PASS | None |
| R-28 | Per-stage notes with implementation, evidence, limitations, reflections | Tutorial; user brief | Yes | Content reviewed for evidence claims | `notes/stage01.md`–`stage05.md` | NEEDS STUDENT REVIEW | Personal reflections/observations need student confirmation |
| R-29 | Evidence-based technical report with results, limits, future work, references | User brief; course rubric | Drafted | Claims tied to current evidence | `notes/M1_report.md` | NEEDS STUDENT REVIEW | Review after completing live experiments and personal reflections |
| R-30 | Honest AI-use disclosure | Course policy; user brief | Drafted | N/A | `notes/ai_usage_disclosure.md` | NEEDS STUDENT REVIEW | Confirm it matches actual tool use |
| R-31 | Final audit with status per requirement | User brief | Yes | Evidence links included | `notes/M1_final_audit.md` | PASS | Update after manual steps/experiments |
| R-32 | Five-stage demo script, concepts, ten likely questions | User brief | Yes | Commands compile diagrams; tests support expected behavior | `notes/demo_guide.md` | NEEDS STUDENT REVIEW | Practice and confirm explanations in own words |
| R-33 | Final summary of files, tests, experiments, commits, blockers and readiness | User brief | Included in final response | N/A | Final response | PASS | Complete the manual actions listed below |

## Source conflicts and limits

- The public course repository says teams of 2–3, while the starter tutorial says the project is individual. The user confirmed that the individual-project instruction applies.
- Public project materials list a proposal deliverable; the user confirmed that the instructor cancelled M0 and its proposal for this work.
- Tutorial Stage 3's academic-advisor labels differ from the requested CyberTriage labels. The cyber labels are treated as the user's domain adaptation, not as official course labels.
- The tutorial video URL redirected to YouTube and no reliable transcript was available. It was not watched; video-derived requirements are not claimed.
- The public course rubric is high-level; no separate M1 point rubric was found in the inspected public sources. LMS/instructor updates could add requirements.
