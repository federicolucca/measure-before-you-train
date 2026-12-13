# Agent evaluation: one-page result

| | |
|---|---|
| Agent and task | [fill in: one sentence] |
| System judged | `keyword` |
| Sample | 156 cases in 153 groups, labelled by hand (fingerprint `90a444346cca0f36`) |
| Measured on | 2026-12-13 with kit 0.13.0 |

## 1. Does it beat a competitor that reads nothing?

- Dumb competitor (always answers `how_to`): **54.1%** [46.1, 62.3]
- `keyword`: **56.6%** [48.4, 64.3]
- Difference: **+2.5 points** [-7.1, 11.6]: the interval includes zero or is below it.

## 2. The mistakes that cost

- Cases that matter in the sample: **22**
- Missed by `keyword`: **18** (the system did not act)
- Ids to read one by one: T0727, T0636, T0384, T0064, T0834, T0635, T1017, T0140, T0456, T0718, T1173, T0526, T0877, T0092, T0816, T0675, T1216, T0254
- False alarms (acted on a case that did not matter): **13** of 134

## 3. What was expected, written before looking

Locked: yes, 2026-12-01T09:01:06Z

| Expected | Observed | Verdict |
|---|---|---|
| accuracy >= 0.8 | 0.5657 | refuted |
| diff_vs_baseline >= 0.2 | 0.0246 | refuted |
| missed_costly <= 2 | 18 | refuted |

## 4. Decision

**not shown**

'keyword' is not shown to beat a competitor that reads nothing and always answers 'how_to': the 95% interval of the difference (-0.071 to +0.116) includes zero or is below it.

## 5. Limits of this measurement

- [fill in: who labelled, how many annotators, agreement if measured]
- [fill in: period and source of the sample; what was excluded and why]
- [fill in: what would make you measure again]
