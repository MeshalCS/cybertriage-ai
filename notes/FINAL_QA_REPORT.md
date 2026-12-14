# Final QA Report

Run on 2026-12-14T18:45:39+00:00 at commit `61f5fed` (before the final documentation commit) with `python scripts/final_qa.py`; machine-readable results: `eval/results/final_qa_summary.json`, `eval/results/validation_M4.json`, `eval/results/pytest_junit.xml`, `eval/results/number_check.json`, `eval/results/trace_verification.json`. No model calls are made by any gate.

| Gate | Command | Result |
|---|---|---|
| Deterministic test suite | `python -m pytest -q` | **219 passed**, 4 skipped (opt-in live tests), 0 failed, 0 errors |
| M1 validator | `python scripts/validate_m1.py` | PASS ({'PASS': 8, 'READY': 1, 'NEEDS': 1}) |
| Project validator, M4, with every stage tag's own suite | `python scripts/validate_project.py --milestone M4 --historical` | PASS: {'PASS': 81, 'FAIL': 0, 'NEEDS STUDENT REVIEW': 4, 'BLOCKED': 1} |
| Trace verification (JSON validity, token sums, no secrets or raw user ids, saved summary = recomputed) | `python scripts/verify_traces.py` | PASS |
| Numbers quoted in the notes = raw artefacts | `python scripts/check_numbers.py` | 43 / 43 claims hold |
| Secret scan of tracked and new files; `.env` ignored and untracked | `scripts/final_qa.py` | PASS (340 files) |
| Notes: no placeholders, no banned completion claims | `scripts/final_qa.py` | PASS |

## Validator items that are not PASS (by design)

| Status | Check | Why |
|---|---|---|
| NEEDS STUDENT REVIEW | Stage 8 review sheet stage08_groundedness.json | student's own groundedness judgements (AI-assisted assessment kept separately) |
| NEEDS STUDENT REVIEW | Stage 9 review sheet stage09_plan_completion.json | student's own plan-completion judgements (AI-assisted assessment kept separately) |
| NEEDS STUDENT REVIEW | Stage 10 review sheet stage10_task_success.json | student's own task-success confirmations (AI-assisted assessment kept separately) |
| NEEDS STUDENT REVIEW | Stage 13 judge validation (hand grading of 20 answers) | the tutorial's hand grading of 20 answers is the student's task |
| BLOCKED | Stage 12 LangSmith tracing | no LangSmith API key is available; no LangSmith run is claimed |

## Other facts verified

- All 16 stage tags exist, are distinct and in order. Each tag `stage-NN` (6–16) contains its own stage builder and not the next one, and each historical builder is unchanged since its tag.
- Earlier tests keep passing: every stage tag's own suite passes when checked out alone (`--historical`).
- API spend: USD 2.55 measured plus USD 0.17 labelled upper-bound estimate = USD 2.72, below the USD 5 approval threshold.
- Security and privacy audit before public release: `notes/SECURITY_AUDIT_PUBLIC_RELEASE.md`.
