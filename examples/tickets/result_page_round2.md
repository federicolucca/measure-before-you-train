# Agent evaluation: one-page result

| | |
|---|---|
| Agent and task | [fill in: one sentence] |
| System judged | `keyword_v2` |
| Sample | 150 cases in 145 groups, labelled by hand (fingerprint `ab14fb4cafc43b05`) |
| Measured on | 2026-12-13 with kit 0.13.0 |

## 1. Does it beat a competitor that reads nothing?

- Dumb competitor (always answers `how_to`): **56.0%** [47.7, 64.4]
- `keyword_v2`: **92.7%** [88.4, 96.6]
- Difference: **+36.7 points** [26.5, 47.0]: the interval is above zero.

## 2. The mistakes that cost

- Cases that matter in the sample: **19**
- Missed by `keyword_v2`: **1** (the system did not act)
- Ids to read one by one: T0040
- False alarms (acted on a case that did not matter): **0** of 131

## 3. What was expected, written before looking

Locked: yes, 2026-12-01T09:01:37Z

| Expected | Observed | Verdict |
|---|---|---|
| accuracy >= 0.8 | 0.9267 | confirmed |
| diff_vs_baseline >= 0.2 | 0.3667 | confirmed |
| missed_costly <= 2 | 1 | confirmed |

## 4. Decision

**SHIP, AND RE-MEASURE ON CHANGE**

'keyword_v2' beats the dumb competitor and missed 1 of 19 cases that matter; the limit written in advance was 2.

## 5. Limits of this measurement

- [fill in: who labelled, how many annotators, agreement if measured]
- [fill in: period and source of the sample; what was excluded and why]
- [fill in: what would make you measure again]
