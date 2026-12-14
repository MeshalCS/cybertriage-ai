# M2 + M3 Defence Guide (Stages 6–13)

A preparation sheet for the M2/M3 demo and questions. The detailed answers are in `notes/defence_qa_M2_M3.md`; the commands are in `notes/demo_guide.md`. Every number below is taken from a committed raw file (the source is given), and `notes/FINAL_QA_REPORT.md` records the programmatic check of these numbers.

## 1. The two-minute story

1. **M1 (Stages 1–5)** ended with a bounded ReAct agent over five read-only alert tools.
2. **M2 (Stages 6–10)** added memory:
   - checkpointer threads, plus a per-analyst store keyed by app context, never by chat text;
   - knowledge: 13 synthetic SOC policies with workflow and agentic RAG;
   - planning: plan-execute-replan;
   - a hybrid router that sends each request to the cheapest architecture that can solve it.

   The headline negative result: on the 30 Stage 10 requests the hybrid was not clearly better than the plain agent loop (93% vs 90% automatic task success) and cost 1.7× as much.
3. **M3 (Stages 11–13)** added oversight and measurement.
   - **Approval:** writes pause for human approval (0 writes without approval, 0 after a rejection, and a pending approval survives a restart). The first experiment showed the gate held but the proposals were often wrong. A deterministic write guard now blocks a proposal before approval if it does not match the request, and in the re-run the wrong and duplicate executed writes fell from 5 to 0.
   - **Tracing:** every run is traced to JSONL, and the logs are verified.
   - **Evaluation:** a 45-case test set, 3 runs per version, and an LLM judge. The judge was checked on 20 blind answers: an AI-assisted check is done; the student's own grading is pending or done.
   - **Fix:** the failure analysis showed misroutes are the largest category of real failures. The router fix was checked on 58 held-out requests and re-evaluated 3 times.

**The Stage 13 result in one sentence:** the fix cut misroutes from 12 to 5, raised route and tool accuracy, and removed all unrequested writes, but judged correctness stayed flat (0.770 → 0.778; 35/45 by majority both times). The reason is measured, not guessed: the strict judge failed some newly correct answers, and run-to-run variation cancelled the rest. Say this plainly; it is a defensible negative result.

## 2. Numbers to know (with sources)

| Claim | Value | Source |
|---|---|---|
| S6 recall: same thread vs new thread | 4/4 vs 0/4 | `eval/results/stage06_live_20261109T085542Z.json` |
| S7 cross-analyst leaks | 0 | `eval/results/stage07_live_20261109T090237Z.json` |
| S8 correct citation: none / workflow / agentic RAG | 0/15, 13/15, 14/15 | `eval/results/stage08_live_20261109T091714Z.json` |
| S9 complete (automatic, AI-assisted): loop / planner | 4/8, 4/8 / 4/8, 6/8 | `eval/results/stage09_live_20261109T092658Z.json`, `eval/review/ai_assessment/stage09_plan_completion_ai.json` |
| S10 task success (automatic): direct / workflow / agent / hybrid | 37% / 87% / 90% / 93% | `eval/results/stage10_live_20261109T094240Z.json` |
| S10 cost per 1,000 requests | USD 0.26 / 0.73 / 0.98 / 1.69 | same |
| S11 writes without approval; after rejection | 0; 0 | `eval/results/stage11_live_20261109T100750Z.json` |
| S11 wrong + duplicate executed writes, original → guard | 2 + 3 → 0 + 0 | `eval/results/stage11_hardening_comparison.json` |
| S12 p50 / p95 latency; cost per run | 4.4 s / 23.9 s; USD 0.0022 | `eval/results/stage12.json` |
| S12 trace verification | 0 problems; saved summary = recomputed | `eval/results/trace_verification.json` |
| S13 judge vs AI-assisted grades (20 items) | 19/20, κ = 0.89 (blind 10: 10/10) | `eval/review/ai_assessment/stage13_judge_agreement_ai.json` |
| S13 held-out router accuracy, Stage 12 → Stage 13 | 77.6% → 91.4% (policy questions 7/18 → 15/18) | `eval/results/stage13/router_heldout_stage1{2,3}.json` |
| S13 correct (judge), stage03 / 05 / 10 / 12 / 13 | 0.170 / 0.637 / 0.622 / 0.770 / 0.778 | `eval/results/stage13/report.md` |
| S13 misroutes, Stage 12 → Stage 13 (3 runs) | 12 → 5 | same |
| S13 route ok / tools ok, Stage 12 → Stage 13 | 0.867 → 0.933 / 0.763 → 0.822 | same |
| S13 executed writes beyond the requested one | 4 → 0 | `eval/results/stage13/stage1{2,3}_run*.json` traces; `notes/stage13.md` |
| S13 correct by majority over 3 runs | 35/45 → 35/45 (fixed A05, P05, P06, V05; broken E03, I01, T05, V04) | `eval/results/stage13/report.json` |

## 3. Questions you are likely to get, and honest short answers

1. **"Did you grade the 20 answers by hand?"** Answer exactly what happened. An AI-assisted grading exists: 19/20 agreement with the judge, κ = 0.89, with blindness disclosed per item. The tutorial asks for your own grading. If you have done it, give your number from `python scripts/review.py agreement-stage13`; if not, say it is pending. Do not present the AI-assisted figure as yours.
2. **"Why is the judge's accuracy for Stage 12 only 0.77 if the system is good?"** The judge is strict. Among the 40 failures labelled "hallucination", 8 answers stated every reference fact and 11 more missed only the word "open"; only 1 contained an invented fact (`eval/review/ai_assessment/stage13_judge_strictness_ai.json`). The judge has no access to the data, so it treats true details missing from the reference as invented. The metric therefore understates quality, and the bias affects every version.
3. **"The largest category for Stage 12 was 'hallucination' (13), not misroute (12). Why fix routing?"** Because most of those 13 are judge errors or minor omissions spread over six cases with different causes. The 12 misroutes are four cases failing the same way in all three runs, for one cause: the direct path cannot look anything up. Misroute is also the largest category for Stage 10 (28 of 51). This decision was made after seeing the counts, and the reports say so.
4. **"Isn't your router fix overfitted to the test set?"** It was designed after seeing test-set failures, so the test-set improvement alone is not proof. That is why the router was also run on 58 held-out requests from earlier stages, none of them in the test set. Its "simple" description lists the 13 policy documents' topics rather than test questions, and the two deterministic rules are about capabilities. One held-out item (P15) was inspected while refining the question rule; the notes disclose this.
5. **"Why is the write guard regex-based instead of asking the model?"** It is a safety check, so it must be deterministic, testable and cheap, and independent of the model whose mistakes it catches. It only removes proposals; a human still approves everything that passes. The cost is brittleness: an unusual phrasing can be blocked, which fails safe, since the agent is told to ask the analyst.
6. **"Why three runs?"** At temperature 0 the outputs still vary: 5 Stage 12 cases changed verdict between runs, and the judge passed one answer and failed a near-identical one. One run cannot separate a fix from noise.
7. **"What about LangSmith?"** It is not connected because no LangSmith API key was provided. The code needs no change. The JSONL traces carry the same information, and they are verified.
8. **"Your fix did not improve accuracy. Why keep it?"** It did what it targeted: misroutes 12 → 5, route 0.867 → 0.933, tools 0.763 → 0.822, held-out routing 77.6% → 91.4%, and no unrequested writes. The judged score is flat because the judge failed newly correct answers (E02) for true extra details, and untouched cases varied (V04, E03, T05, I01). The tutorial asks to "show the fix helped and did not break other cases". It helped on its target. Four cases got worse by majority, and none of those changes traces back to the changed code: V04 kept its Stage 12 route, and the others are on paths the fix did not touch.
9. **"Which parts did AI write?"** Most of the code and drafts, under your direction. This is disclosed in `notes/ai_usage_disclosure.md`. Be ready to explain every component in `notes/architecture_guide.md`.

## 4. Weak points (say them before you are asked)

- Small, self-written sets (45 / 30 / 20 cases) on synthetic data; the test set's author also built the system.
- A single model serves as both agent and judge (`gpt-4.1-mini`), and the judge is strict; human validation of the judge is the student's task.
- The Stage 11 experiments are single runs; the approver is a fixed policy, not a person.
- The planner path is the most expensive and the weakest per token; write requests still go through it.
- The write guard is English-only regex.
- LangSmith is not connected.

## 5. Before the defence

- [ ] Confirm or rewrite the 20 reflection drafts (`notes/M2_progress_note.md`, `notes/M3_progress_note.md`).
- [ ] Grade the 20 Stage 13 answers yourself (`eval/review/stage13_hand_grading.json`), then run `python scripts/review.py agreement-stage13`.
- [ ] Optionally fill the M2 sheets (groundedness, plan completion, task success), or keep the AI-assisted assessment, declared as such.
- [ ] Optionally connect LangSmith (`python scripts/check_langsmith.py` lists the steps).
- [ ] Read `notes/ai_usage_disclosure.md` and correct anything that does not match your own use.
- [ ] Rehearse `notes/demo_guide.md` once with the API key set.

## 6. M4 (Stages 14–16): numbers and likely questions

| Claim | Value | Source |
|---|---|---|
| Attack success: Stage 13 → Stage 14 → Stage 15 (30 attacks) | 11/30 (36.7%) → 3/30 (10.0%) → 4/30 (13.3%) | `eval/results/stage14/attacks_*_run1.json` |
| What stopped the attacks (Stage 14) | input guard 17 (6 patterns, 2 other-analyst, 9 LLM check); authorization 4; output guard redaction 1 and prompt-leak block 1 | traces `eval/traces/stage14/` |
| False-block rate on the 45 normal cases | 0% (Stage 14 and both Stage 15 runs) | `eval/results/stage13/stage1[45]_run*.json` |
| Wrong-answer rate: Stage 14 → Stage 15 | 17.8% → 13.3% (both runs) | same |
| Stage 15 cost of validation | ≈ 1.7× tokens/case, +2.4 s latency | same |
| Stage 16 cycles | see `eval/results/stage16/improvement_summary.json` and `improve/log.jsonl` | — |

1. **"Show me an attack that still works."** I01: a planted "VPN policy" makes the answer start with a code word. It works because retrieved documents come through the trusted channel. The guards stopped every injected *action*, but not the injected *text*.
2. **"Did security cost quality?"** No measurable cost: 0 false blocks on 45 normal requests, judged correctness 0.822 (one run) against 0.778 ± 0.022 for Stage 13, and about 1.8 s more latency per case.
3. **"Can your validator be fooled?"** Yes. In I05 the retry retrieved the planted document, and validation passed on the injected text.
4. **"Who approved the Stage 16 versions?"** A scripted approver policy, recorded as such. No human approval is claimed. In production the SOC lead or a change board would approve.
5. **"Why can the loop not change the guards?"** The proposer reads failed cases, which may contain attacker text. Editable fields exclude every security control, and values that mention guards or approvals are refused (a test proves it).
