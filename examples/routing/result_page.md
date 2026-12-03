# Agent evaluation: one-page result

| | |
|---|---|
| Agent and task | [fill in: one sentence] |
| System judged | `agent` |
| Sample | 200 cases in 196 groups, labelled by hand (fingerprint `483d1cb70a9d4abe`) |
| Measured on | 2026-12-03 with kit 0.11.0 |

## 1. Does it beat a competitor that reads nothing?

- Dumb competitor (always answers `billing`): **47.0%** [40.1, 54.0]
- `agent`: **51.0%** [44.2, 57.4]
- Difference: **+4.0 points** [-5.4, 13.1]: the interval includes zero or is below it.

## 2. The mistakes that cost

- Cases that matter in the sample: **33**
- Missed by `agent`: **23** (the system did not act)
- Ids to read one by one: R0050, R0229, R0137, R0121, R0193, R0185, R0716, R0538, R0080, R0823, R0359, R0096, R0714, R0067, R0457, R0426, R0390, R0239, R0005, R0868, R0528, R0056, R0402
- False alarms (acted on a case that did not matter): **2** of 167

## 3. What was expected, written before looking

Locked: yes, 2026-12-03T06:26:52Z

| Expected | Observed | Verdict |
|---|---|---|
| accuracy >= 0.85 | 0.51 | refuted |
| diff_vs_baseline >= 0.3 | 0.04 | refuted |
| missed_costly <= 3 | 23 | refuted |

## 4. Decision

**not shown**

'agent' is not shown to beat a competitor that reads nothing and always answers 'billing': the 95% interval of the difference (-0.054 to +0.131) includes zero or is below it.

## 5. Limits of this measurement

- [fill in: who labelled, how many annotators, agreement if measured]
- [fill in: period and source of the sample; what was excluded and why]
- [fill in: what would make you measure again]
