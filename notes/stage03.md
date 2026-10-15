# Stage 3: Conditional Routing

## Concept and implementation

A Pydantic model constrains classification to exactly `alert_explanation`, `severity_analysis`, `alert_statistics`, `investigation`, or `general`. The classifier is a graph node; `add_conditional_edges` selects one answer node, and every answer node reaches `END`. The app uses revised descriptions by default; `build_stage03_graph(descriptions=...)` allows an original-vs-revised comparison with the same wiring.

The classifier uses one primary intent. It does not yet have alert tools, so its answer nodes must not claim to have read private local records.

## Experiment

`eval/routing.jsonl` contains 20 requests spanning all five intents (8 marked ambiguous). All labels were approved by the student (`label_status: confirmed`). Original and revised definitions are in `app/nodes.py`. A classifier-only graph (`build_stage03_classifier_graph`) was run once live per description set. Raw results: `eval/results/stage03_live_20261015T171151Z.json`; confusion matrices: the matching `.md` file.

| Description set | Accuracy | Correct / 20 | Mean latency |
|---|---:|---:|---:|
| Original | 0.85 | 17 | 0.787 s |
| Revised | 1.00 | 20 | 0.812 s |

Original-set errors were all `general` requests: R05 and R10 → `alert_explanation`, R19 → `investigation`. The revised `general` description ("does not require a specific local alert record") fixed all three. All 8 ambiguous cases were classified as labelled by both sets. Caveat: the revision was written with the same 20 cases in view and each set ran once, so 100% is not a generalisation claim. Classifier token usage is not exposed by structured output and is marked partial.

Ambiguous cases use a primary-outcome policy: count/filter/group requests route to `alert_statistics`; severity comparisons route to `severity_analysis`; evidence correlation or requested next actions route to `investigation`; explaining one recorded event routes to `alert_explanation`; general concepts route to `general`.

## Test evidence

`tests/test_stage03.py`: 6 passed. Tests use a deterministic structured-output fake to verify all five branches and Pydantic rejection of an unknown label. These tests establish graph routing, not model classification accuracy.

## Reflections for student review

1. **Why is structured output safer than asking for a free-text label?** The Pydantic `Literal` limits valid outputs to the five known labels, so downstream routing cannot receive arbitrary prose or a typo as a route. It does not guarantee the selected valid label is semantically correct.
2. **Which requests belong to two intents, and what should the router do?** “Explain ALT-005 and recommend next evidence” overlaps explanation and investigation; choose investigation because actions/evidence gathering are the primary outcome. “Compare ALT-001 and ALT-006 by severity” references multiple alerts but is severity analysis, not a statistics request. The routing prompt states the primary-outcome policy; the manually drafted cases make this policy testable.
3. **What does the revised classifier description change?** It defines the difference between one-record explanation, per-alert severity assessment, dataset aggregation, multi-step investigation, and general concepts. In the live run it raised accuracy from 17/20 to 20/20, by fixing three `general` requests that the one-line descriptions had sent to `alert_explanation`/`investigation`.

## Remaining work

Student: review the three original-set errors and the ambiguity rationales; confirm reflections.
