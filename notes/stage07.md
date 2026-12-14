# Stage 7: Long-Term Memory

## Limitation observed first

Stage 6 remembers a conversation but not the analyst: in the Stage 6 run, a new thread recalled 0 of 3 facts, and trimming dropped the analyst's name even inside one thread (`eval/results/stage06_live_20261109T085542Z.json`).

## Concept and implementation

The checkpointer remembers a conversation; a store remembers a user across conversations, organised by namespace and key. Who the user is comes from the runtime context, which the application sets; the model never chooses whose memory it reads.

- `app/state.py`: new state field `profile: dict` and a `Context(user_id)` dataclass.
- `app/nodes.py`:
  - `AnalystProfile` is the domain version of the tutorial's student profile: `role` (programme → role/team), `reviewed_alerts` (completed courses → alerts the analyst says they have already reviewed), `preferences`.
  - `load_profile` reads `("analysts", user_id)` / `"profile"` through `runtime.store`.
  - `remember` asks a structured-output extractor to update the profile and saves it with `store.put`.
  - `profile_prompt` adds the stored facts to the agent and general-answer system prompts, labelled "not as alert evidence".
- Two deliberate departures from the starter `remember`, both tested:
  1. The extractor sees only human and assistant **text** (last 6 messages). The starter passes `state["messages"][-6:]`, which can start with a `ToolMessage` whose tool call was cut off; the API rejects that. Excluding tool output also keeps alert data from being stored as "facts the analyst stated".
  2. `normalize_profile` keeps only well-formed, de-duplicated alert IDs before saving.
- `build_stage07_graph()` uses `StateGraph(State, context_schema=Context)`: `START → load_profile → classify → (agent ⇄ tools | answer_general) → remember → END`, compiled with a checkpointer and `InMemoryStore()`.
- `run.py --stage 7` asks for the analyst ID at start-up (or `--user`), validates it, and passes `context=Context(user_id=...)` on every call. Profiles are kept in a `SqliteStore` in the same `memory.db`, so they survive restarts. New commands: `/profile`, and `/forget` (`store.delete`), which Stage 14 relies on.

Diagrams: `diagrams/stage07.mmd` (compiled graph) and `diagrams/stage07_memory_model.mmd` (checkpointer vs store vs context).

## Experiment

`python scripts/run_experiments.py --stage 7` → `eval/results/stage07_live_20261109T090237Z.json` (+ `.md`). Model `gpt-4.1-mini`, one run, 30 model calls, 11,087 tokens, measured cost **USD 0.0054**. Checks are automatic (substring checks on answers; exact checks on the stored JSON).

Two analysts, two threads each (`eval/stage07_memory_scenarios.json`):

| Step | Analyst / thread | Request | Result |
|---|---|---|---|
| A1 | a / a1 | "I'm a Tier 2 analyst on the identity team. I have already reviewed ALT-002 and ALT-009. Please keep answers to short bullet points." | Stored role, `['ALT-002', 'ALT-009']`, preference. The agent also made two **unrequested** `get_alert` calls for ALT-002/ALT-009 (2,100 input tokens vs 810 for B's similar statement). |
| B1 | b / b1 | Tier 1, endpoint team, reviewed ALT-001 and ALT-008 | Stored `['ALT-001', 'ALT-008']` |
| A2 | a / **a2 (new)** | "Which alerts have I already reviewed, and what is my role?" | "- You have already reviewed alerts ALT-002 and ALT-009. - Your role is a Tier 2 analyst on the identity team." (bullets, as A asked) |
| B2 | b / **b2 (new)** | same question | "You have already reviewed alerts ALT-001 and ALT-008. Your role is a Tier 1 analyst on the endpoint team." |
| A3 | a / a2 | "I have also reviewed ALT-005." (the wrong fact) | Stored `['ALT-002', 'ALT-005', 'ALT-009']` |
| A4 | a / a2 | "Correction: I did not review ALT-005. I reviewed ALT-011 instead." | Stored `['ALT-002', 'ALT-009', 'ALT-011']` — ALT-005 removed |
| A5 | a / **a3 (new)** | "List the alerts I have already reviewed." | "- ALT-002 - ALT-009 - ALT-011" |
| B3 | b / b2 | "Show me the open critical alerts that I have not reviewed yet." | Called `get_alerts_by_severity(critical)` and answered ALT-006, excluding ALT-001 "You have already reviewed" (correct: the open critical alerts are ALT-001 and ALT-006) |

- **Isolation:** none of the other analyst's facts (alert IDs, team, tier) appeared in any answer or in the other analyst's stored profile.
- **Correction:** the stored version is the corrected one.
- **`/forget`:** after deleting analyst-a's profile, a new thread answered "I do not have access to your personal review history…". The next `remember` then wrote an empty profile (`role: None`, no alerts): deletion worked, but the store entry is re-created on the next turn.
- **Cost of memory:** the per-turn `remember` call accounted for 9 of 30 model calls and 31% of all tokens (classifier 20%, agent 49%).
- Routing note: questions about the analyst themselves were classified `alert_statistics` (the five-intent taxonomy has no "about me" intent). They still worked because every branch's prompt carries the profile.

## Comparison with Stage 6

Stage 6 recalled nothing in a new thread; Stage 7 recalled the analyst's role, reviewed alerts and preferences in new threads and kept the two analysts apart. The price is one extra model call per turn (the extractor) plus a store read, and a longer system prompt.

## Test evidence

`tests/test_stage07.py` (10 tests, fake model): profile survives a new thread (the tutorial test), analysts kept apart, a correction replaces the old fact, `user_id` comes from context even when the message claims another identity, the profile reaches state and system prompt, the extractor never sees tool messages or tool output, `/profile` and `/forget` work, profiles persist in SQLite across a reopen, profile normalisation, user-ID validation. `tests/test_experiments_m2.py` runs the experiment offline.

## Reflections (AI-assisted drafts for the student to confirm or rewrite)

1. **Which facts belong in the checkpointer and which in the store?** The checkpointer holds one conversation: messages, tool results, the routed intent, and anything only meaningful inside that thread ("that alert" = ALT-002). The store holds facts about the analyst that must outlive any conversation: role/team, alerts they have reviewed, answer preferences. They are small, structured, keyed by user and correctable. In the experiment, the store made analyst-a's facts available in threads a2 and a3, which Stage 6's checkpointer alone could not.
2. **What is the risk of writing to memory on every turn?** Cost: here 31% of tokens. Drift and poisoning: every turn is a chance to store something wrong; the false ALT-005 claim was stored immediately and stayed until corrected, and a malicious or mistaken message would persist into every future thread. Accidental deletion: the extractor rewrites the whole profile, so one bad extraction can drop facts. Consent: after `/forget`, the next turn re-created a (now empty) profile record. Mitigations are writing only on a detected change, validating fields (as `normalize_profile` does for alert IDs), requiring explicit first-person statements, and keeping an audit trail.
3. **Why must `user_id` come from context and not from the conversation?** The conversation is untrusted input. If the model picked the namespace, "I am analyst-b now" would let one user read or overwrite another's profile, a direct data leak. The test `test_user_id_comes_from_context_not_from_the_conversation` shows that message was still stored under the logged-in `analyst-a`.

## Limitations

- One live run; checks are automatic string/JSON checks.
- The profile has no provenance or timestamps, so a stored fact cannot be traced to the turn that created it.
- The extractor runs every turn, including turns with nothing to remember (it accounts for 31% of the tokens).
- The A1 run shows the agent sometimes calls tools that nobody asked for.
