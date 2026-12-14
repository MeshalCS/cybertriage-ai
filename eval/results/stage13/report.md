# Stage 13 — Evaluation Report

Test set: `eval/testset.jsonl` (45 cases). Each version ran 3 times; values are mean ± sample SD over the 3 runs (min–max in brackets).

| Version | Correct (judge) | Route ok | Tools ok | Extra calls | Auto checks | Approval ok | Latency (s) | Cost/case (USD) | Inconsistent cases |
|---|---|---|---|---|---|---|---|---|---|
| stage03 | 0.17 ± 0.013 [0.156–0.178] | 0.956 ± 0 [0.956–0.956] | 0.156 ± 0 [0.156–0.156] | 0 ± 0 [0–0] | 0.222 ± 0 [0.222–0.222] | 0.933 ± 0 [0.933–0.933] | 2.2 ± 0.035 [2.17–2.24] | 0.0003 ± 0 [0.0003–0.0003] | 1 |
| stage05 | 0.637 ± 0.013 [0.622–0.644] | 0.956 ± 0 [0.956–0.956] | 0.696 ± 0.013 [0.689–0.711] | 0.0889 ± 0 [0.0889–0.0889] | 0.681 ± 0.013 [0.667–0.689] | 0.933 ± 0 [0.933–0.933] | 2.75 ± 0.11 [2.67–2.87] | 0.0005 ± 0 [0.0005–0.0005] | 7 |
| stage10 | 0.622 ± 0.022 [0.6–0.644] | 0.733 ± 0 [0.733–0.733] | 0.741 ± 0.013 [0.733–0.756] | 0.252 ± 0.09 [0.2–0.356] | 0.815 ± 0.013 [0.8–0.822] | 0.933 ± 0 [0.933–0.933] | 5.48 ± 0.33 [5.15–5.81] | 0.001 ± 0.0001 [0.001–0.0011] | 4 |
| stage12 | 0.77 ± 0.034 [0.733–0.8] | 0.867 ± 0 [0.867–0.867] | 0.763 ± 0.013 [0.756–0.778] | 1.05 ± 0.19 [0.844–1.22] | 0.896 ± 0.026 [0.867–0.911] | 0.985 ± 0.013 [0.978–1] | 8.37 ± 0.29 [8.13–8.69] | 0.002 ± 0.0001 [0.0019–0.0021] | 5 |
| stage13 | 0.778 ± 0.022 [0.756–0.8] | 0.933 ± 0 [0.933–0.933] | 0.822 ± 0.022 [0.8–0.844] | 1.07 ± 0.16 [0.911–1.22] | 0.911 ± 0.022 [0.889–0.933] | 1 ± 0 [1–1] | 8.15 ± 0.25 [7.87–8.36] | 0.0021 ± 0.0001 [0.002–0.0021] | 8 |

## Failure categories (summed over 3 runs)

| Version | misroute | wrong tool | bad arguments | retrieval miss | hallucination | gave up |
|---|---:|---:|---:|---:|---:|---:|
| stage03 | 4 | 78 | 0 | 27 | 2 | 1 |
| stage05 | 0 | 12 | 1 | 27 | 9 | 0 |
| stage10 | 28 | 5 | 2 | 0 | 16 | 0 |
| stage12 | 12 | 5 | 1 | 0 | 13 | 0 |
| stage13 | 5 | 8 | 1 | 0 | 16 | 0 |

## Fix comparison (majority verdict over 3 runs)

- stage12: 35/45 correct; stage13: 35/45
- Fixed: ['A05', 'P05', 'P06', 'V05']
- Broken (regressions): ['E03', 'I01', 'T05', 'V04']

Judge agreement with human grading: see `eval/review/stage13_hand_grading.json` (pending until the student grades it).
