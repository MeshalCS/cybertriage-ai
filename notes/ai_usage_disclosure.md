# AI Assistance Disclosure

## Draft for student confirmation

**GitHub Copilot** (coding agent) was used to inspect the official starter/tutorial and course materials; draft and modify the Python graph, tool, test, experiment, and documentation files; help interpret local test output; and run the Stage 1–3 live experiments. It also drafted the initial routing labels and the reflection/report text. The student reviewed and approved all 20 routing labels before Stage 3 was scored.

**Claude Code** (Anthropic, model Claude Opus 5.5) took over after Copilot's credits ran out. It recovered the project state, committed the existing Stage 1–3 results, ran the Stage 4 and Stage 5 live experiments once each, fixed a Markdown layout bug in the Stage 3 comparison table, updated the stage notes, M1 report, final audit, demo guide and README with the recorded results, and prepared the commits and tags for the private submission remote. The push itself was run by the student, because the agent's shell had no GitHub credentials.

All live experiments used OpenAI `gpt-4.1-mini` through the student's own API key. Every reported response, latency, token count, accuracy figure and tool call comes from the raw files in `eval/results/`. Nothing was fabricated or estimated. Subjective fields (correctness, quality scores, task success) were deliberately left blank for the student to score.

### M2 and M3 (from 2026-11-09)

**Claude Code** (Anthropic, model Claude Opus 5.5) continued the project under the student's direction. It read the official tutorial and course materials, wrote the requirements matrix, implemented Stages 6–10 (code, tests, diagrams), wrote the synthetic policy corpus in `data/policies/` and the experiment inputs in `eval/`, ran every M2 live experiment once with the student's OpenAI API key, analysed the raw results, and drafted the stage notes, M2 report, progress note, audit, architecture guide, defence Q&A and review packet. It also committed the work and created the `stage-06` … `stage-10` tags; the push to the private submission repository and its verification are recorded in `notes/M2_final_audit.md`. The reflection answers are AI drafts written from the recorded results; the student confirms or rewrites them. Groundedness, plan-completion and task-success review fields were left empty for the student. Measured API cost of the M2 experiments: USD 0.29 (`eval/results/cost_ledger.json`).

The student should verify this disclosure against their actual use of AI tools, score the subjective fields, confirm the personal reflections, and ensure they can explain every submitted line. No examination work is included in this project assistance.
