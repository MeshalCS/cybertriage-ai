# M3 Student Review Packet (Stages 11–13)

**Status 15 December 2026: you reviewed the AI-assisted suggestions and confirmed all of them; each item records that method.** An AI-assisted grading of the 20 Stage 13 answers, and an analysis of the judge's strictness, are kept separately in `eval/review/ai_assessment/`. They are labelled as not human judgements; do not copy them into your sheet as your own grades. The M1 and M2 review items are in their own packets (`notes/M1_student_review_packet.md`, `notes/M2_student_review_packet.md`).

**Technical status:** M3 implemented, tested, measured and tagged. **Academic status:** the items below are pending.

| # | What you do | Where | Time estimate |
|---|---|---|---|
| A | Confirm or rewrite the 8 reflection answers (AI-assisted drafts in your voice) | `notes/M3_progress_note.md` (longer versions in `notes/stage11.md` … `stage13.md`) | 30 min |
| B | **Grade 20 answers by hand (required by the tutorial)**, then compute judge agreement | `eval/review/stage13_hand_grading.json`, then `python scripts/review.py agreement-stage13` | 30–40 min |
| C | Optional: connect LangSmith and find one run in its UI (Stage 12 task) | `python scripts/check_langsmith.py` lists the three steps | 10 min |
| D | Confirm the AI-use disclosure covers M3 | `notes/ai_usage_disclosure.md` | 5 min |
| E | Practise the M3 demo | `notes/demo_guide.md` (M3 section) | 20 min |


## Fastest way to finish the review (about 1 hour in total)

```bash
python scripts/student_review.py stage13            # 20 answers, blind (about 15 min) - do this first
python scripts/student_review.py stage08            # 36 items; each shows a labelled AI suggestion (about 15 min)
python scripts/student_review.py stage09            # 16 items (about 10 min)
python scripts/student_review.py stage10 --priority # 29 priority items (about 10 min); drop --priority for all 120
python scripts/review.py finish                     # summaries, judge agreement, report and progress-note PDFs
```

Keys: `y` true, `n` false, `a` accept the AI suggestion after reading it (not offered for Stage 13), `s` skip, `q` save and quit. Each decision is saved at once with a timestamp and whether you saw the AI suggestion.

## A. Reflections (8)

- S11: Why must the node be safe to re-run? · Which of your tools need approval, and who decides that list? · What does the agent do after a rejection?
- S12: Which three numbers would you put on a production dashboard? · What must never be written to a trace log?
- S13: Which metric would you trust least, and why? · Did any fix improve one metric and hurt another? · Why run each version three times?

☐ Reflections confirmed or rewritten in my own words.

## B. Hand grading — how to do it without bias

1. Open `eval/review/stage13_hand_grading.json`. It holds 20 answers from run 1 of the Stage 3, 5, 10 and 12 versions (5 each, chosen at random with a fixed seed), each with its question and reference.
2. The judge's verdicts are **not** in this file. Do not look them up before you finish: grading blind is what makes the agreement number meaningful.
3. For each item, set `human_correct` to `true` only if the answer agrees with the reference on every fact the reference states. Extra *true* details from the data are fine; any wrong or invented fact makes it `false`. This is the rubric the judge was given.
4. Run `python scripts/review.py agreement-stage13`. It reports raw agreement, Cohen's kappa and the disagreements, and writes `eval/review/stage13_judge_agreement.json`.

The AI-assisted analysis (`eval/review/ai_assessment/stage13_judge_strictness_ai.json`, summarised in `notes/stage13.md`) found that the judge fails some correct answers that add true details not stated in the reference. Your grading tests that finding independently. Grade before you open the AI files. Afterwards you can compare with `eval/review/ai_assessment/stage13_hand_grading_ai.json`: the AI grading agreed with the judge on 19 of 20 items, and disagreed on stage10/A04.

☐ 20 answers graded; agreement computed. If you decide not to grade, the reports already state that only the AI-assisted check exists. Do not present it as yours.

## C. LangSmith (credential needed)

`LANGSMITH_API_KEY` is empty, so the tutorial's "find one of your runs in the LangSmith UI" is BLOCKED. JSONL tracing works without it. To complete it: create a free key at smith.langchain.com, set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in `.env` (never commit it), run `python run.py --stage 12 --in-memory --user analyst-a --question "Explain ALT-001"`, and find the run in project `mai580-agent`.

☐ Done, or ☐ left as a documented limitation.

## D. AI-use disclosure

☐ `notes/ai_usage_disclosure.md` accurately describes how AI tools were used in M3.
