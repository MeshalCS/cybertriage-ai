# M1 Final Compliance Audit

Audit date: 2026-10-15 (updated after the live Stage 1–5 runs)
Scope: tutorial Stages 1–5 plus user-requested CyberTriage adaptations. `PASS` is used only where repository evidence exists. `NEEDS STUDENT REVIEW` marks items whose technical evidence exists but which need the student's own judgment, scoring, or confirmation.

Live raw evidence (model `gpt-4.1-mini`, one run each):

| Stage | Raw result file | Rows | Errors |
|---|---|---:|---:|
| 1 | `eval/results/stage01_live_20261015T170449Z.json` | 5 questions + memory test | 0 |
| 2 | `eval/results/stage02_live_20261015T171056Z.json` | 20 (10 × 2 versions) | 0 |
| 3 | `eval/results/stage03_live_20261015T171151Z.json` | 40 (20 × 2 description sets) | 0 |
| 4 | `eval/results/stage04_live_20261015T173147Z.json` | 5 | 0 |
| 5 | `eval/results/stage05_live_20261015T173344Z.json` | 30 (10 × 3 versions) | 0 |

| ID | Requirement | Status | Evidence | Remaining issue |
|---|---|---|---|---|
| R-01 | One terminal-first LangGraph app; synthetic local data; no real security systems, DBs, containers, frontend, or multiple agents | PASS | `app/`, `run.py`, `data/alerts.json`, `README.md` | None |
| R-02 | Requirements audit created before implementation | PASS | `notes/requirements_audit.md` (dated before Stage 1 commit `83fafe7`) | None |
| R-03 | Configurable pinned stack, no key in code, `.env.example`, ignored `.env` | PASS | `requirements.txt`, `app/llm.py`, `.env.example`; `git check-ignore .env` → `.gitignore:1`; `.env` not in `git ls-files` | None |
| R-04 | Deterministic mocks; no fabricated live outputs | PASS | `tests/` use fake models; all live numbers come from the raw files above | None |
| R-05 | ≥20 synthetic records, required fields, validated schema, reserved IPs | PASS | `data/alerts.json` (20 records), `app/tools.py` Pydantic models, `tests/test_stage04.py`; validator: "PASS dataset schema: 20 synthetic records" | None |
| R-06 | Stage 1 single-node graph, reducer, diagram, tests, notes | PASS | `app/graph.py`, `diagrams/stage01.mmd`, `tests/test_stage01.py` (2 passed), `notes/stage01.md` | None |
| R-07 | Five Stage 1 questions, actual responses, separate-run memory test, observed limitations | PASS (correctness scoring: NEEDS STUDENT REVIEW) | Stage 1 raw file: 5 actual responses, 880 tokens, mean 2.395 s; memory test: "Hello Sara!" then "You haven't given me a name." | Student fills `correctness` / `unsupported_claims` per row. Memory-test token usage was not preserved (documented, not estimated) |
| R-08 | Stage 1 reflections | NEEDS STUDENT REVIEW | `notes/stage01.md`, now with observed results | Confirm in own words |
| R-09 | Stage 2 sequential nodes, state propagation, streaming, diagram, tests | PASS | `app/graph.py`, `tests/test_stage02.py` (2 passed), `diagrams/stage02.mmd` | None |
| R-10 | Same ten inputs on Stage 1/2; latency; tokens; quality rubric fields | PASS (quality scores: NEEDS STUDENT REVIEW) | Stage 2 raw file: Stage 1 2.135 s / 1,976 tokens vs Stage 2 4.312 s / 5,155 tokens; rubric in `eval/stage02_questions.json`; `quality_score` fields present (null) | Student assigns 1–5 scores, then runs `--summarize-file` |
| R-11 | Stage 2 reflections | NEEDS STUDENT REVIEW | `notes/stage02.md` | Confirm in own words |
| R-12 | Stage 3 structured five-intent routing | PASS | `app/nodes.py`, `app/graph.py`, `tests/test_stage03.py` (6 passed), `diagrams/stage03.mmd` | Cyber taxonomy is a documented domain adaptation |
| R-13 | 20 approved labels, predictions, accuracy, confusion matrix, original vs revised | PASS | `eval/routing.jsonl` (20 × `confirmed`); Stage 3 raw file: original 17/20 (0.85), revised 20/20 (1.00); matrices in `stage03_live_20261015T171151Z.md` | Report notes the revised set was tuned on the same 20 cases |
| R-14 | Stage 3 reflections | NEEDS STUDENT REVIEW | `notes/stage03.md` | Confirm ambiguity rationale |
| R-15 | ≥3 typed read-only tools, ≥15 records, ToolNode, tools_condition, one round | PASS | `app/tools.py`, `app/graph.py`, `tests/test_stage04.py` (5 passed), `diagrams/stage04.mmd` | None |
| R-16 | Stage 4 live tool-call evidence and one-round limitation experiment | PASS (task success: NEEDS STUDENT REVIEW) | Stage 4 raw file: 5 tool calls with arguments; 4/4 expected single-lookup tools selected; S4-MULTI called only `get_alert` and ended with "Next, I will search…" | Student rates `task_success`; check S4-Q4 possible unsupported claim |
| R-17 | Stage 4 reflections | NEEDS STUDENT REVIEW | `notes/stage04.md` | Confirm in own words |
| R-18 | Stage 5 ReAct loop, ≥5 tools, recursion limit, handled `GraphRecursionError` | PASS | `app/graph.py` (`build_stage05_graph`, `invoke_stage05`), 5 tools in `app/tools.py`, `tests/test_stage05.py` (4 passed incl. `test_recursion_limit_returns_explicit_failure`), `diagrams/stage05.mmd` | No live run hit the limit (limit = 12); handling is evidenced by the controlled test |
| R-19 | `create_agent` comparison, both diagrams | PASS | `build_prebuilt_agent`, `diagrams/stage05_prebuilt.mmd`, live results in Stage 5 raw file | None |
| R-20 | Ten multi-step requests; Stage 4 vs Stage 5; handwritten vs `create_agent`; unnecessary calls | PASS (task success: NEEDS STUDENT REVIEW) | Stage 5 raw file: expected-tool-set match 1/10 (Stage 4), 6/10 (Stage 5), 6/10 (`create_agent`); tool calls 13/20/21; mean latency 3.671/3.891/3.019 s; deviations from plan recorded per row | Student rates `task_success` per row (30 rows) |
| R-21 | Stage 5 reflections | NEEDS STUDENT REVIEW | `notes/stage05.md` | Confirm in own words |
| R-22 | Tests for every stage; full pytest run | PASS | `.venv/bin/python -m pytest -v`: 29 passed, 0 failed | Tests are not live-model tests (by design) |
| R-23 | Mermaid diagram per stage + prebuilt | PASS | `diagrams/stage01.mmd`–`stage05.mmd`, `stage05_prebuilt.mmd` | None |
| R-24 | Five distinct stage tags | PASS | `stage-01`→`83fafe7`, `stage-02`→`ad464f3`, `stage-03`→`de78120`, `stage-04`→`7757631`, `stage-05`→`269979d`; validator PASS | None |
| R-25 | Private submission repo shared with instructor | NEEDS STUDENT REVIEW | Verified 2026-10-15: `https://github.com/MeshalCS/cybertriage-ai` is private (GitHub API `private: true`; anonymous API → 404); remote `main` and all five tags match local; `aniskoubaa` invitation exists (write) and is **pending acceptance**; `origin` never pushed | Technical submission complete. Only the instructor's acceptance remains (not a student action unless asked to re-send) |
| R-26 | Reproducible raw result rows; no invented metrics | PASS | Five timestamped raw files with input, response, tool calls, latency, token status, error, timestamp, model | Classifier token usage is marked partial, not estimated |
| R-27 | README | PASS | `README.md` (install, run, tests, experiments, tags, diagrams, current evidence) | None |
| R-28 | Per-stage notes | NEEDS STUDENT REVIEW | `notes/stage01.md`–`stage05.md` updated with live results | Personal reflections need confirmation |
| R-29 | Evidence-based M1 report | NEEDS STUDENT REVIEW | `notes/M1_report.md` (all figures from raw files) | Student review before submission |
| R-30 | Honest AI-use disclosure | NEEDS STUDENT REVIEW | `notes/ai_usage_disclosure.md` (GitHub Copilot + Claude Code) | Confirm it matches actual use |
| R-31 | Final audit with status per requirement | PASS | This file | None |
| R-32 | Demo guide | NEEDS STUDENT REVIEW | `notes/demo_guide.md` | Practise the demo |
| R-33 | Final summary of files, tests, experiments, tags, gaps | PASS | Final hand-off message and this file | None |

**Totals:** 23 PASS (4 of them with a student-scored sub-field), 10 NEEDS STUDENT REVIEW, 0 FAIL, 0 BLOCKED.

## Items requiring the student's personal academic review

All evidence and blank score fields are collected in `notes/M1_student_review_packet.md`.

1. Stage 1: `correctness` and `unsupported_claims` for S1-Q1–Q5 (`stage01_live_*.json`).
2. Stage 2: `quality_score` (1–5 rubric) for all 20 rows, then `python scripts/run_experiments.py --summarize-file eval/results/stage02_live_20261015T171056Z.json`.
3. Stage 4: `task_success` for 5 rows; decide whether S4-Q4's "communication with external host" statement is an unsupported claim.
4. Stage 5: `task_success` for 30 rows (M10 in both loop agents appears to be a failure; confirm).
5. Reflections in `notes/stage01.md`–`stage05.md`: rewrite or confirm in your own words.
6. `notes/ai_usage_disclosure.md`: confirm accuracy.
7. Instructor invitation is pending acceptance (sent with write access); no action needed unless the instructor reports a problem.
8. Practise `notes/demo_guide.md`.

## Source conflicts and limits

- The public course repository says teams of 2–3, while the starter tutorial says the project is individual. The user confirmed that the individual-project instruction applies.
- Public project materials list a proposal deliverable; the user confirmed that the instructor cancelled M0 and its proposal for this work.
- Tutorial Stage 3's academic-advisor labels differ from the CyberTriage labels. The cyber labels are a domain adaptation, not official course labels.
- The tutorial video was not watched (no reliable transcript); video-derived requirements are not claimed.
- No separate M1 point rubric was found in the inspected public sources; LMS/instructor updates could add requirements.
