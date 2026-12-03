# Agent evaluation: one-page result

| | |
|---|---|
| Agent and task | [fill in: one sentence] |
| System judged | `agent` |
| Sample | 250 cases in 50 groups, labelled by hand (fingerprint `7aa5cc84ff6adfec`) |
| Measured on | 2026-12-03 with kit 0.11.0 |

## 1. Does it beat a competitor that reads nothing?

- Dumb competitor (`firstmatch`): **75.2%** [68.4, 81.6]
- `agent`: **95.2%** [92.8, 97.2]
- Difference: **+20.0 points** [12.8, 27.6]: the interval is above zero.

## 2. The mistakes that cost

- Cases that matter in the sample: **25**
- Missed by `agent`: **1** (the system's answer was wrong (no 'acted' column))
- Ids to read one by one: X118

## 3. What was expected, written before looking

Locked: yes, 2026-12-03T06:29:01Z

| Expected | Observed | Verdict |
|---|---|---|
| accuracy >= 0.9 | 0.952 | confirmed |
| diff_vs_baseline >= 0.2 | 0.2 | confirmed |
| missed_costly <= 1 | 1 | confirmed |

## 4. Decision

**SHIP, AND RE-MEASURE ON CHANGE**

'agent' beats the dumb competitor and missed 1 of 25 cases that matter; the limit written in advance was 1.

## 5. Limits of this measurement

- [fill in: who labelled, how many annotators, agreement if measured]
- [fill in: period and source of the sample; what was excluded and why]
- [fill in: what would make you measure again]
