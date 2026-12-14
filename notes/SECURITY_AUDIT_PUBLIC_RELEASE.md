# Security and Privacy Audit before Public Release

Repository `MeshalCS/cybertriage-ai`, audited on 14 December 2026 before its visibility was changed from private to public at the student's instruction (the instructor's submission e-mail accepts a public repository). Secret values were never printed: every scan reports counts or file names only. The final pre-push re-scan is recorded in `notes/FINAL_SUBMISSION_AUDIT.md`.

## Scope and method

| Check | Method | Result |
|---|---|---|
| Secrets in the full git history | `git log --all -p` searched for OpenAI keys (`sk-…`, `sk-proj-…`), LangSmith keys (`lsv2_…`), GitHub tokens (`ghp_…`, `github_pat_…`), AWS keys (`AKIA…`), private-key headers, Slack tokens, and `OPENAI_API_KEY=` / `LANGSMITH_API_KEY=` with a value | **0 real credentials**; one dummy test string (below) |
| The real API key | the key value from the local `.env` searched for, as a fixed string, in every tracked and untracked file and in the full history (not printed) | **0 occurrences** |
| `.env` | `git log --all --full-history -- .env`; `.gitignore` | never committed; ignored (`.env`, `.venv/`, `*.db`, `var/`, `eval/traces.jsonl`) |
| `.env.example` | content check | placeholders only (empty values) |
| Sensitive file types ever tracked | all paths ever tracked, matched against `.env`, `*.db`, sqlite, secret, credential, `.pem`, `.key`, `id_rsa`, `var/`, token | none (matches were `.env.example` and two memory diagrams, which are harmless) |
| Personal data | the student's e-mail address searched in files and history; commit identities listed | not present; commits use a local machine identity (`meshal@…local`) and the instructor's starter commits |
| Local paths | files containing `/Users/meshal` | one pytest log (`eval/results/live_tests_M2_*.txt`) shows the local project path; it reveals a username only, so it was kept |
| Data | `data/alerts.json`, `data/policies/`, `eval/attack_data/` | synthetic, labelled as synthetic, documentation-reserved IP ranges, fictional hosts and e-mail domains (`example.invalid`) |
| Traces and results | `scripts/verify_traces.py` (no secret-shaped strings, no raw user ids; user ids are hashed) | 0 problems |
| Dependencies | `requirements.txt`, `requirements-docs.txt` | pinned public packages; no private indexes |

**Finding (not a credential):** the Stage 14 redaction test briefly contained the dummy string `sk-` followed by the lower-case alphabet (commit `d14bcbd`). It was used to check that the output guard redacts key-shaped text. It is not a real key and grants no access. The final QA scan flagged it, so the test now builds the string at runtime and no secret-shaped literal remains in the tree. History was not rewritten: nothing sensitive was exposed, and the project's history is preserved.

Dedicated scanners (gitleaks, trufflehog) are not installed on this machine, so the history scan used the explicit patterns above. A pattern scan can miss unusual secret formats; no such formats are used in this project.

## Decision

No secret, credential, private document or personal data was found. The repository was cleared for public release. Since the history contains no secrets, no history rewrite or key rotation was needed. If a key is ever exposed later, rotate it at the provider first, then remove it from history.
