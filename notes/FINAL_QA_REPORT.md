# Final QA Report

Run on 2026-12-14T21:24:16+00:00 at commit `bd1d845` with `python scripts/final_qa.py`. Machine-readable results: `eval/results/final_qa_summary.json`, `eval/results/validation_M4.json`, `eval/results/pytest_junit.xml`, `eval/results/number_check.json`, `eval/results/trace_verification.json`. No gate makes a model call.

| Gate | Command | Result |
|---|---|---|
| Deterministic test suite | `python -m pytest -q` | **224 passed**, 4 skipped (opt-in live tests), 0 failed, 0 errors |
| M1 validator | `python scripts/validate_m1.py` | PASS |
| Project validator, M4, with every stage tag's own suite | `python scripts/validate_project.py --milestone M4 --historical` | PASS: {'PASS': 81, 'FAIL': 0, 'NEEDS STUDENT REVIEW': 4, 'BLOCKED': 1} |
| Trace verification | `python scripts/verify_traces.py` | PASS |
| Numbers quoted in the notes = raw artefacts | `python scripts/check_numbers.py` | 43 / 43 |
| Secret scan; `.env` ignored and untracked | `scripts/final_qa.py` | PASS (345 files) |
| Notes: no placeholders, no banned completion claims | `scripts/final_qa.py` | PASS |

## Validator items that are not PASS

| Status | Check | Why |
|---|---|---|
| NEEDS STUDENT REVIEW | Stage 8 review sheet stage08_groundedness.json | student's own groundedness judgements; every item carries a labelled AI-assisted suggestion |
| NEEDS STUDENT REVIEW | Stage 9 review sheet stage09_plan_completion.json | student's own plan-completion judgements; every item carries a labelled AI-assisted suggestion |
| NEEDS STUDENT REVIEW | Stage 10 review sheet stage10_task_success.json | student's own task-success confirmations; every item carries a labelled AI-assisted suggestion |
| NEEDS STUDENT REVIEW | Stage 13 judge validation (hand grading of 20 answers) | the tutorial's blind hand grading of 20 answers is the student's task (`scripts/student_review.py stage13`) |
| BLOCKED | Stage 12 LangSmith tracing | no LangSmith API key is available; `scripts/check_langsmith.py --verify` completes it once a key is set |

## Other facts verified

- All 16 stage tags exist, are distinct and in order. Each `stage-NN` (6–16) contains its own stage builder and not the next one, and each historical builder is unchanged since its tag.
- Earlier tests keep passing: every stage tag's own suite passes when checked out alone.
- API spend: USD 2.72 including a labelled USD 0.17 estimate, below the USD 5 threshold.
- Security and privacy audit before public release: `notes/SECURITY_AUDIT_PUBLIC_RELEASE.md`.
