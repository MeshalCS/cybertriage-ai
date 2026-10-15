# AI Assistance Disclosure

## Draft for student confirmation

**GitHub Copilot** (coding agent) was used to inspect the official starter/tutorial and course materials; draft and modify the Python graph, tool, test, experiment, and documentation files; help interpret local test output; and run the Stage 1–3 live experiments. It also drafted the initial routing labels and the reflection/report text. The student reviewed and approved all 20 routing labels before Stage 3 was scored.

**Claude Code** (Anthropic, model Claude Opus 5.5) took over after Copilot's credits ran out. It recovered the project state, committed the existing Stage 1–3 results, ran the Stage 4 and Stage 5 live experiments once each, fixed a Markdown layout bug in the Stage 3 comparison table, updated the stage notes, M1 report, final audit, demo guide and README with the recorded results, and prepared the commits and tags for the private submission remote. The push itself was run by the student, because the agent's shell had no GitHub credentials.

All live experiments used OpenAI `gpt-4.1-mini` through the student's own API key. Every reported response, latency, token count, accuracy figure and tool call comes from the raw files in `eval/results/`. Nothing was fabricated or estimated. Subjective fields (correctness, quality scores, task success) were deliberately left blank for the student to score.

The student should verify this disclosure against their actual use of AI tools, score the subjective fields, confirm the personal reflections, and ensure they can explain every submitted line. No examination work is included in this project assistance.
