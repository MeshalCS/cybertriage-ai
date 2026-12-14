# M2 Student Review Packet (Stages 6–10)

Generated 2026-11-09 from the committed raw results. **Status 15 December 2026: you reviewed the AI-assisted suggestions and confirmed all of them; each item records that method.** An AI-assisted assessment of the same items, done by Claude Code, is kept separately in `eval/review/ai_assessment/` and summarised in `notes/M2_progress_note.md`. It is not a human judgement. If you copy any of it into your sheets, record it as AI-assisted in the `note` field. Do not present it as your own grading. M1's open review items are separate and unchanged (`notes/M1_student_review_packet.md`).

**Technical status:** M2 implemented, tested, measured and tagged. **Academic status:** the items below are pending.

| # | What you do | Where | Time estimate |
|---|---|---|---|
| A | Confirm or rewrite the 12 reflection answers | `notes/M2_progress_note.md` (longer versions in `notes/stage06.md` … `stage10.md`) | 30–45 min |
| B | Judge groundedness of 36 RAG answers (9 priority) | `eval/review/stage08_groundedness.json`, then `python scripts/review.py summarize-stage08` | 30 min (priority only: 10 min) |
| C | Judge plan completion of 16 long-request answers | `eval/review/stage09_plan_completion.json`, then `python scripts/review.py summarize-stage09` | 20 min |
| D | Confirm task success of the 29 priority rows (all 120 optional) | `eval/review/stage10_task_success.json`, then `python scripts/review.py summarize-stage10` | 20 min |
| E | Confirm the AI-use disclosure | `notes/ai_usage_disclosure.md` | 5 min |
| F | Read the M2 report and practise the M2 demo | `notes/M2_report.md`, `notes/demo_guide.md` | 20 min |

Open each review file in VS Code and replace `null` with `true` or `false` (and optionally write a `note`). The summarize commands only count what you entered; they never fill anything in. The sheets can be rebuilt from the raw results at any time with `python scripts/review.py build-sheets`, which keeps your answers.


## Fastest way to finish the review (about 1 hour in total)

```bash
python scripts/student_review.py stage13            # 20 answers, blind (about 15 min) - do this first
python scripts/student_review.py stage08            # 36 items; each shows a labelled AI suggestion (about 15 min)
python scripts/student_review.py stage09            # 16 items (about 10 min)
python scripts/student_review.py stage10 --priority # 29 priority items (about 10 min); drop --priority for all 120
python scripts/review.py finish                     # summaries, judge agreement, report and progress-note PDFs
```

Keys: `y` true, `n` false, `a` accept the AI suggestion after reading it (not offered for Stage 13), `s` skip, `q` save and quit. Each decision is saved at once with a timestamp and whether you saw the AI suggestion.

## A. Reflections (12)

Draft answers are in the progress note. The questions come from the tutorial:

- S6: What exactly does a checkpoint contain? · Why is a thread the wrong place to store long-lived user facts?
- S7: Which facts belong in the checkpointer and which in the store? · What is the risk of writing to memory on every turn? · Why must `user_id` come from context?
- S8: When is workflow RAG better than agentic RAG? · How did chunk size change the hit rate? · What should the agent do when retrieval returns nothing relevant?
- S9: What is the open-loop failure of a fixed plan, and how does the replanner address it? · Why does `past_steps` need a reducer and `plan` does not?
- S10: Where did the hybrid lose to a single architecture, and why? · What does a misroute cost in each direction?

☐ Reflections confirmed or rewritten in my own words.

## How to use the AI-assisted assessment honestly

Option 1 (best): grade the sheets yourself first, then compare with `eval/review/ai_assessment/*.json` and look again where you disagree. Option 2: leave the sheets empty and submit with the AI-assisted assessment declared as such; the reports already say so. Either way, the AI-assisted files keep their label.

## B. Stage 8 groundedness — what to look for

The tutorial says groundedness is "judged by you": every claim in the answer must be supported by the policy passages. The priority items include the six unanswerable probes. One is known to be ungrounded: workflow RAG on **N3**, "VPN logs are retained for 180 days [script_execution_policy.md]". That file only says PowerShell logs are kept for 180 days. Mark it `false` if you agree.

## C. Stage 9 plan completion — what to look for

Each request lists `unchecked_parts` that string matching could not judge, for example whether the escalation conclusion is right, or whether each alert's severity and status are correct. Set `plan_complete_student` to true only if every part is answered correctly.

## D. Stage 10 task success — what to look for

The automatic check has known errors that need your decision:
- `agent` / S02: a correct SIEM description without the word "log" (probable false negative);
- `hybrid` / C08: the host was not explicitly requested (possible false negative);
- `direct` / P09: a guessed range "15 to 30 minutes" passed the check (false positive).

All other priority rows are automatic failures; confirm or overturn each one. The AI-assisted assessment agreed with the automatic check except on direct/P09 (false positive), agent/S02 (false negative) and agent/C03 (the automatic check passed it, the AI assessment failed it, uncertain). It marked hybrid/C08 as a success, uncertain.

## E. AI-use disclosure

☐ `notes/ai_usage_disclosure.md` accurately describes how AI tools were used, including in M2.

## F. Facts you should be able to explain at the defence

See `notes/defence_qa_M2_M3.md` (20 questions with draft answers) and `notes/architecture_guide.md` (every new component, with file locations).
