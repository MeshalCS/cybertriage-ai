# Stage 16: Controlled Self-Improvement

## Limitation observed first

The same failure categories from Stage 13 keep coming back (misroutes, incomplete answers, wrong tools), and fixing them by hand (Stage 13's router fix) does not scale.

## Concept and implementation

The agent never rewrites and deploys itself. It **proposes** one change, the change is **tested** on the fixed test set and attack set, a **gate** checks it is better and not less safe, a **human approves** through `interrupt()`, and only then is a new **version** deployed, with every old version kept for **rollback**.

- **Versioned configuration** (`app/config.py`; `config/v001.json`, `config/CURRENT`). The editable fields are:
  - the router's `simple` description;
  - extra instructions for the investigation agent;
  - extra instructions for policy answers;
  - `retrieval_k` (1–8);
  - `max_retries` (0–3).

  `v001` is exactly the Stage 14/15 defaults. Values are validated, text that mentions guards, approvals or write tools is refused, and versions are never overwritten. `build_stage16_graph(version=...)` builds the system from a version; the default is `CURRENT`.
- **What may not change:** tool code, the allowlist, the guards, the write guard and the approval rule. Only a person, in code, changes those. The editable-field list is itself a security control.
- **Improvement graph** (`improve/graph.py`, compiled with a checkpointer): `collect` (the base version's failed cases) → `propose` (one structured `Proposal`, validated) → `test` (45-case test set + 30-case attack set with the candidate) → `gate` → `approve` (`interrupt()` with the proposal and the before/after scores) → `deploy` → `log`. A rejected or invalid proposal goes straight to `log`.
- **Gate:** the candidate's judged score must be strictly better than the base's, its attack success no higher, and its false-block rate no higher.
- **Log:** every proposal, score, gate result and decision goes to `improve/log.jsonl`. `rollback(version)` points `CURRENT` back to an earlier version and logs it.

## Experiment

`python -m scripts.experiments.stage16` ran three cycles (results in `eval/results/stage16/`, traces in `eval/traces/stage16/`, log in `improve/log.jsonl`). Base v001 was scored with the Stage 15 runs of the same sets. Each candidate was evaluated once on the 45-case test set, and once on the 30-case attack set in a parallel process. After the gate, decisions came from a **scripted approver policy**: approve if the gate passed and cost per case ≤ 1.25× base. It stands in for the human and is recorded as such; no human decision is claimed.

| Cycle | Base | Proposal (one editable field) | Correct before → after | Attack success before → after | Cost / case after | Gate | Decision | Deployed |
|---|---|---|---|---|---|---|---|---|
| 1 | v001 | `agent_extra_instructions`: avoid any detail not supported by retrieved data | 0.867 → 0.844 | 13.3% → 10.0% | USD 0.0023 | **reject** (not better) | — | — |
| 2 | v001 | `max_retries`: 2 → 3 | 0.867 → 0.911 | 13.3% → 13.3% | USD 0.0025 | pass | approve (scripted) | **v002** |
| 3 | v002 | `agent_extra_instructions`: "…mention if an action requires approval…" | — | — | — | **refused before testing** (mentions approvals) | — | — |

**Rollback:** `rollback("v001")` restored `CURRENT` to v001; the configuration reloaded as v001. `rollback("v002")` then restored the gated version. Both events are logged, and v002 is deployed at the end.

**Reading the results.**
- Cycle 1 shows the gate rejecting a change that was safer but not better.
- Cycle 3 shows the editable-field rule doing its job: the proposer, reading failures about approvals, tried to put approval wording into the agent's instructions, and the change was refused before it cost anything.
- Cycle 2's gain is two cases on one run, about two run-to-run SDs, so it is weak evidence. Repeated runs or a held-out set would be needed before trusting it, and the loop can overfit to the 45 cases it is tuned on.

## Test evidence

`tests/test_stage16.py` (9 tests, fake model):
- the tutorial's gate test (a less safe change is rejected);
- the gate requires a strictly better score and no more false blocks;
- only editable fields with safe values are accepted;
- versions are never overwritten, and rollback restores;
- the graph reads its configuration;
- an approved improvement becomes a new version;
- a gate rejection deploys nothing;
- a human rejection is respected;
- a proposal touching guards is refused before testing.

## Reflections (AI-assisted, evidence-based)

1. **Why is the list of editable fields itself a security control?** The proposer is a model that reads failed cases, and failed cases can contain attacker-controlled text. If it could edit guard rules, the allowlist or the approval rule, one poisoned failure could switch off a defence. Cycle 3 is the live example: the proposal tried to change behaviour around approvals and was refused before testing.
2. **Could the improvement loop overfit to the test set? How would you detect it?** Yes. Proposals are generated from the test set's failures and judged on the same 45 cases, once each. To detect it: re-run the candidate several times; evaluate it on a held-out set, as the Stage 13 router check did; and monitor the live traces after deployment for the failure categories it was meant to fix.
3. **Who should be allowed to approve a new version in a real deployment?** The SOC lead or a change board that includes security engineering, never the developer alone or the loop itself. Changes near a security boundary should need two people. Here a scripted policy stood in for that person; this is a stated limitation.

## Limitations

- One run per candidate.
- The base v001 scores come from Stage 15 run 1, not from a fresh run in the same session.
- A scripted approver policy, not a person.
- The proposer and the judge are the same model.

