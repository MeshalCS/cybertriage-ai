# Stage 3: Conditional Routing

## Concept and implementation

A Pydantic model constrains classification to exactly `alert_explanation`, `severity_analysis`, `alert_statistics`, `investigation`, or `general`. The classifier is a graph node; `add_conditional_edges` selects one answer node, and every answer node reaches `END`. The app uses revised descriptions by default; `build_stage03_graph(descriptions=...)` allows an original-vs-revised comparison with the same wiring.

The classifier uses one primary intent. It does not yet have alert tools, so its answer nodes must not claim to have read private local records.

## Experiment

`eval/routing.jsonl` contains 20 draft-labeled requests spanning all five intents and several mixed-intent cases. Labels are explicitly marked `draft_student_review`; they must be reviewed and confirmed by the student before being represented as manually annotated. Original and revised definitions are in `app/nodes.py`.

`eval/results/stage03.json` records the missing-key blocker. No classifier predictions, accuracy, or confusion matrix are available. The result fields are `null`/empty rather than fabricated. Ambiguous cases use a primary-outcome policy: count/filter/group requests route to `alert_statistics`; severity comparisons route to `severity_analysis`; evidence correlation or requested next actions route to `investigation`; explaining one recorded event routes to `alert_explanation`; general concepts route to `general`.

## Test evidence

`tests/test_stage03.py`: 6 passed. Tests use a deterministic structured-output fake to verify all five branches and Pydantic rejection of an unknown label. These tests establish graph routing, not model classification accuracy.

## Reflections for student review

1. **Why is structured output safer than asking for a free-text label?** The Pydantic `Literal` limits valid outputs to the five known labels, so downstream routing cannot receive arbitrary prose or a typo as a route. It does not guarantee the selected valid label is semantically correct.
2. **Which requests belong to two intents, and what should the router do?** “Explain ALT-005 and recommend next evidence” overlaps explanation and investigation; choose investigation because actions/evidence gathering are the primary outcome. “Compare ALT-001 and ALT-006 by severity” references multiple alerts but is severity analysis, not a statistics request. The routing prompt states the primary-outcome policy; the manually drafted cases make this policy testable.
3. **What does the revised classifier description change?** It defines the difference between one-record explanation, per-alert severity assessment, dataset aggregation, multi-step investigation, and general concepts. Whether this improves accuracy is unmeasured until both prompts run against the reviewed set.

## Remaining work

Student review of all 20 labels and ambiguity rationales; configure credentials; run both classifier descriptions against the same set; compute actual accuracy and confusion table; record predictions and inspect errors. Review the drafted reflections before submission.
