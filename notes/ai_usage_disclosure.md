# AI Assistance Disclosure

## Draft for student confirmation

**GitHub Copilot** (coding agent) was used to inspect the official starter/tutorial and course materials; draft and modify the Python graph, tool, test, experiment, and documentation files; help interpret local test output; and run the Stage 1–3 live experiments. It also drafted the initial routing labels and the reflection/report text. The student reviewed and approved all 20 routing labels before Stage 3 was scored.

**Claude Code** (Anthropic, model Claude Opus 5.5) took over after Copilot's credits ran out. It recovered the project state, committed the existing Stage 1–3 results, ran the Stage 4 and Stage 5 live experiments once each, fixed a Markdown layout bug in the Stage 3 comparison table, updated the stage notes, M1 report, final audit, demo guide and README with the recorded results, and prepared the commits and tags for the private submission remote. The push itself was run by the student, because the agent's shell had no GitHub credentials.

All live experiments used OpenAI `gpt-4.1-mini` through the student's own API key. Every reported response, latency, token count, accuracy figure and tool call comes from the raw files in `eval/results/`. Nothing was fabricated or estimated. Subjective fields (correctness, quality scores, task success) were deliberately left blank for the student to score.

### M2 and M3 (from 2026-11-09)

**M2 (Stages 6–10).**

**Claude Code** (Anthropic, model Claude Opus 5.5) continued the project under the student's direction. It read the official tutorial and course materials, wrote the requirements matrix, implemented Stages 6–10 (code, tests, diagrams), wrote the synthetic policy corpus in `data/policies/` and the experiment inputs in `eval/`, ran every M2 live experiment once with the student's OpenAI API key, analysed the raw results, and drafted the stage notes, M2 report, progress note, audit, architecture guide, defence Q&A and review packet. It also committed the work and created the `stage-06` … `stage-10` tags; the push to the private submission repository and its verification are recorded in `notes/M2_final_audit.md`. The reflection answers are AI drafts written from the recorded results; the student confirms or rewrites them. Groundedness, plan-completion and task-success review fields were left empty for the student (see the AI-assisted assessments below). Measured API cost of the M2 experiments: USD 0.29 (`eval/results/cost_ledger.json`).

**M3 (Stages 11–13), same tool and model.** Claude Code:
- implemented Stages 11–13 (approval interrupt, mocked write tools, tracing, the evaluation harness and the 45-case test set) with tests and diagrams;
- ran every M3 live experiment with the student's OpenAI API key: Stage 11 (original and hardened), Stage 12, the Stage 13 evaluation (5 versions × 3 runs), and the held-out router check;
- analysed the raw results and made the follow-up changes: the Stage 11 write guard and the Stage 13 router fix;
- drafted the stage notes, M3 report, progress note, audits, defence guide, QA report and this disclosure;
- committed, tagged and pushed the work to the private submission repository, as recorded in `notes/FINAL_M2_M3_SUBMISSION_AUDIT.md`.

The first Stage 13 attempt lost the network during the Mac's sleep. Claude Code archived those runs unscored, as documented in `eval/results/stage13/invalid_infrastructure/README.md`, and re-ran them.

**AI-assisted assessments (not human judgements).** Claude Code also graded every human-judged item, to give the student a checked starting point:
- the Stage 8 groundedness sheet (36 answers), the Stage 9 plan-completion sheet (16) and the Stage 10 task-success sheet (120);
- the 20-answer Stage 13 judge-validation sheet;
- the judge-strictness analysis of the 40 "hallucination" failures.

These assessments are in `eval/review/ai_assessment/`, each labelled "AI-ASSISTED ASSESSMENT, NOT A HUMAN JUDGEMENT", with a reason per item and uncertain items marked. On 15 December 2026 the student reviewed these suggestions and confirmed all of them; the sheets in `eval/review/` record each value as a confirmed AI suggestion (`review_method`), and the Stage 13 grades as confirmed AI grades, not a blind independent grading. For the 20-answer sheet, 10 items were graded blind; for the other 10 the assessor had already seen the judge's verdicts, and this is recorded per item. Agreement between Claude Code and the `gpt-4.1-mini` judge is agreement between two AI systems, not a human validation of the judge. The confirmed Stage 13 grades are therefore not an independent human validation of the judge.

**Reflections.** Every M2 and M3 reflection answer is an AI-assisted draft in the first person, written from the recorded results for the student to confirm or rewrite. The drafts state views; they do not claim that the student personally ran an experiment or graded an answer.

**M4 (Stages 14–16) and the final submission, 14 December 2026, same tool and model.** Claude Code:
- implemented the security guardrails, the attack set and harness, the validation and recovery loop, the versioned configuration, the improvement graph and rollback, with tests and diagrams;
- ran the Stage 14–16 experiments with the student's OpenAI API key (attack sets, test-set runs, three improvement cycles);
- wrote the stage notes, the final report and progress note (and their PDFs), and the final audits;
- ran the security audit before the repository was made public, then committed, tagged and pushed the work and changed the repository's visibility as the student instructed.

In the Stage 16 experiment, the improvement graph's human-approval `interrupt()` was answered by a scripted approver policy that is documented in the results. It is not presented as a decision of the student. The M4 reflection answers are AI-assisted and evidence-based, like those of M2 and M3.

The student should verify this disclosure against their actual use of AI tools, score the subjective fields, confirm the personal reflections, and ensure they can explain every submitted line. No examination work is included in this project assistance.
