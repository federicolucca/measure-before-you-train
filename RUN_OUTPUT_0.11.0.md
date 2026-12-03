# Run output, kit 0.11.0

Every command below was run from the repository root, in the order shown, and the output is pasted verbatim (nothing edited, nothing rounded again).
Only numbers printed here may be used in the book. Data is SYNTHETIC. Intervals are 95% bootstrap intervals (2,000 resamples, seed 0) resampling whole groups.

Python 3.12.10. Files written by the commands are in `examples/routing/` and `examples/extraction/`.


## Chapter 10: routing (`examples/routing/`)


### Step 0. Build the synthetic data

```
$ python examples/routing/build_example.py
production_log.csv: 893 tickets in 720 threads
labels.csv: 200 cases; second_annotator.csv: 80 cases
[exit code 0]
```


### Step 1. How precise can 200 cases be?

```
$ python -m mbyt margin 50 100 200 400
How far the true value can be from what you measure (95%, Wilson interval).
 cases   measured 50%   measured 80%   measured 95%
    50          ±13.4          ±10.9           ±6.6
   100           ±9.6           ±7.8           ±4.5
   200           ±6.9           ±5.5           ±3.1
   400           ±4.9           ±3.9           ±2.2
Points, not per cent of the value. Two systems closer than this are not shown to differ.
[exit code 0]
```


### Step 2. Draw the sample to label (the same 200 cases as `labels.csv`)

```
$ python -m mbyt sample examples/routing/production_log.csv -n 200 --seed 7 -o examples/routing/to_label.csv
200 cases out of 893 written to examples/routing/to_label.csv (seed 7).
Fill in 'label' and 'matters' by hand. Do not look at the pred.* columns while you do it.
[exit code 0]
```


### Step 3. Lock the expectations, written before any result

```
$ python -m mbyt lock examples/routing/expectations.json
Locked expectations.json at 2026-12-03T06:26:52Z (sha256 6b7b53e40f12...).
Commit both files now, before you open the results. The commit is your proof of the date.
[exit code 0]
```


### Step 4. Labelling: agreement with a second annotator on 80 cases

```
$ python -m mbyt agree examples/routing/labels.csv examples/routing/second_annotator.csv --disagreements examples/routing/disagreements.csv
80 cases labelled by all 2 annotators (column 'label').
  labels vs second_annotator: same label on 72 (90.0%). Cohen's kappa: 0.86 [0.76, 0.94]
  Cases with at least one disagreement: 8
  Written to examples/routing/disagreements.csv: read them together and fix the rules, not the labels one by one.
[exit code 0]
```


### Step 5. Measure: agent against always answering the most common queue

```
$ python -m mbyt measure examples/routing/labels.csv --expect examples/routing/expectations.json -o examples/routing/results.json --page examples/routing/result_page.md
Sample: 200 cases in 196 groups, fingerprint 483d1cb70a9d4abe
Classes: billing 47%, technical 21%, shipping 12%, account 10%, other 10%

system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: always billing      47.0%  [40.1, 54.0]   
agent                     51.0%  [44.2, 57.4]       +4.0  [-5.4, 13.1]    23 of 33             2 of 167

Expectations for 'agent': locked at 2026-12-03T06:26:52Z, unchanged since the lock.
  E1   accuracy >= 0.85                 observed 0.51: refuted
  E2   diff_vs_baseline >= 0.3          observed 0.04: refuted
  E3   missed_costly <= 3               observed 23: refuted

DECISION: not shown
  'agent' is not shown to beat a competitor that reads nothing and always answers 'billing': the 95% interval of the difference (-0.054 to +0.131) includes zero or is below it.

Results written to examples/routing/results.json
One-page result written to examples/routing/result_page.md
[exit code 0]
```


### Step 6. More dumb competitors (memory competitor keyed on channel)

```
$ python -m mbyt dumb examples/routing/labels.csv --key channel -o examples/routing/with_dumb.csv
Added to examples/routing/with_dumb.csv: pred.dumb_majority, pred.dumb_random, pred.dumb_memory
Now run: python -m mbyt measure examples/routing/with_dumb.csv
[exit code 0]
```

```
$ python -m mbyt measure examples/routing/with_dumb.csv --expect examples/routing/expectations.json
Sample: 200 cases in 196 groups, fingerprint 483d1cb70a9d4abe
Classes: billing 47%, technical 21%, shipping 12%, account 10%, other 10%

system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: always billing      47.0%  [40.1, 54.0]   
agent                     51.0%  [44.2, 57.4]       +4.0  [-5.4, 13.1]    23 of 33             2 of 167
dumb_majority             47.0%  [40.1, 54.0]       +0.0  [0.0, 0.0]      0 of 33              
dumb_random               19.0%  [13.6, 24.4]      -28.0  [-37.0, -18.3]  29 of 33             
dumb_memory               27.5%  [21.0, 33.8]      -19.5  [-27.1, -12.2]  19 of 33             

Expectations for 'agent': locked at 2026-12-03T06:26:52Z, unchanged since the lock.
  E1   accuracy >= 0.85                 observed 0.51: refuted
  E2   diff_vs_baseline >= 0.3          observed 0.04: refuted
  E3   missed_costly <= 3               observed 23: refuted

DECISION: not shown
  'agent' is not shown to beat a competitor that reads nothing and always answers 'billing': the 95% interval of the difference (-0.054 to +0.131) includes zero or is below it.
[exit code 0]
```


### Step 7. A competitor that reads the text, trained on the labels (TF-IDF + logistic regression)

```
$ python -m mbyt baseline examples/routing/with_dumb.csv -o examples/routing/with_baselines.csv
Added to examples/routing/with_baselines.csv: pred.tfidf_lr, conf.tfidf_lr, score.tfidf_lr, acted.tfidf_lr
Each answer comes from a model trained on the other 4 folds; groups are never split.
Now run: python -m mbyt measure examples/routing/with_baselines.csv
[exit code 0]
```

```
$ python -m mbyt measure examples/routing/with_baselines.csv --expect examples/routing/expectations.json -o examples/routing/results_with_competitors.json
Sample: 200 cases in 196 groups, fingerprint 483d1cb70a9d4abe
Classes: billing 47%, technical 21%, shipping 12%, account 10%, other 10%

system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: always billing      47.0%  [40.1, 54.0]   
agent                     51.0%  [44.2, 57.4]       +4.0  [-5.4, 13.1]    23 of 33             2 of 167
dumb_majority             47.0%  [40.1, 54.0]       +0.0  [0.0, 0.0]      0 of 33              
dumb_random               19.0%  [13.6, 24.4]      -28.0  [-37.0, -18.3]  29 of 33             
dumb_memory               27.5%  [21.0, 33.8]      -19.5  [-27.1, -12.2]  19 of 33             
tfidf_lr                  98.0%  [96.0, 99.5]      +51.0  [44.0, 57.5]    0 of 33              0 of 167

Expectations for 'agent': locked at 2026-12-03T06:26:52Z, unchanged since the lock.
  E1   accuracy >= 0.85                 observed 0.51: refuted
  E2   diff_vs_baseline >= 0.3          observed 0.04: refuted
  E3   missed_costly <= 3               observed 23: refuted

DECISION: not shown
  'agent' is not shown to beat a competitor that reads nothing and always answers 'billing': the 95% interval of the difference (-0.054 to +0.131) includes zero or is below it.

Results written to examples/routing/results_with_competitors.json
[exit code 0]
```


### Step 8. Compare, choose when to act for the written cost, confidence, stability, how many labels

```
$ python -m mbyt compare examples/routing/results.json examples/routing/results_with_competitors.json
system                  accuracy before    after  missed before  after
agent                             51.0%    51.0%             23     23
dumb_majority                       n/a    47.0%            n/a      0
dumb_memory                         n/a    27.5%            n/a     19
dumb_random                         n/a    19.0%            n/a     29
tfidf_lr                            n/a    98.0%            n/a      0

Decision before: not shown
Decision after:  not shown
[exit code 0]
```

```
$ python -m mbyt threshold examples/routing/labels.csv --system agent --cost-miss 20 --cost-alarm 1
System 'agent', 200 cases, 33 that matter. Cost: 20 x missed case that matters + 1 x false alarm.
                              missed  false alarms    cost
acts at score >= 0.5               8            50     210
threshold chosen for the cost       0            96      96
Thresholds chosen in the 5 folds: 0.28, 0.28, 0.28, 0.28, 0.28. On all cases: 0.28.
Each case is judged by a threshold chosen without it. If the folds disagree a lot, you have too few cases that matter.
[exit code 0]
```

```
$ python -m mbyt calibration examples/routing/labels.csv --system agent
System 'agent', 200 cases. Accuracy 51.0%, mean confidence 86.1%.
confidence      cases    says  is right
0.7 to 0.8         33   75.9%     51.5%
0.8 to 0.9        102   84.5%     49.0%
0.9 to 1.0         65   93.9%     53.8%
Expected calibration error: 35.1 points.
Mean confidence when right: 86.5%; when wrong: 85.7%.
If the two are close, the confidence cannot be used to decide when to hand a case to a person.
[exit code 0]
```

```
$ python -m mbyt stability examples/routing/labels.csv --system agent
System 'agent', 200 cases asked twice. Same answer on 175 (87.5%) [82.2, 91.4].
Accuracy of the first answers 51.0%, of the second 47.5%.
Changed: R0332, R0549, R0060, R0072, R0585, R0307, R0814, R0185, R0799, R0460, R0624, R0876, R0776, R0712, R0486, R0714, R0173, R0626, R0401, R0141 ...
A difference between two versions smaller than the share of answers that change by themselves is not a difference.
[exit code 0]
```

```
$ python -m mbyt curve examples/routing/labels.csv --sizes 25 50 100 150
TF-IDF + logistic regression, 10 random splits by group, 30% of the groups held out each time.
 labels  accuracy   lowest  highest   floor
     25     69.6%    60.7%    75.4%   48.4%
     50     85.2%    78.0%    93.4%   48.4%
    100     95.8%    86.7%   100.0%   48.4%
Floor: always the most common label of the training cases. When the curve stops rising, more labels of the same kind buy little.
[exit code 0]
```


### The one-page result written by step 5 (`examples/routing/result_page.md`)

```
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
```


## Chapter 11: extraction (`examples/extraction/`)


### Step 0. Build the synthetic data

```
$ python examples/extraction/build_example.py
documents.csv: 50 documents; labels.csv: 250 rows (document x field)
[exit code 0]
```


### Step 1. How precise can a field be? (50 documents per field; 250 rows overall, in 50 groups)

```
$ python -m mbyt margin 50 250
How far the true value can be from what you measure (95%, Wilson interval).
 cases   measured 50%   measured 80%   measured 95%
    50          ±13.4          ±10.9           ±6.6
   250           ±6.2           ±4.9           ±2.8
Points, not per cent of the value. Two systems closer than this are not shown to differ.
[exit code 0]
```


### Step 2. Lock the expectations

```
$ python -m mbyt lock examples/extraction/expectations.json
Locked expectations.json at 2026-12-03T06:29:01Z (sha256 12305211d384...).
Commit both files now, before you open the results. The commit is your proof of the date.
[exit code 0]
```


### Step 3. Measure overall and per field. The competitor is the regular-expression rule `firstmatch` (`--vs firstmatch`)

```
$ python -m mbyt measure examples/extraction/labels.csv --vs firstmatch --by field --expect examples/extraction/expectations.json -o examples/extraction/results.json --page examples/extraction/result_page.md
Sample: 250 cases in 50 groups, fingerprint 7aa5cc84ff6adfec
Classes: GB123456789 6%, Alder & Finch Ltd 6%, IT04567890123 4%, Brightwell Office Supplies 4%, IT07654321098 3%, Delta Print S.r.l. 3%, DE298765432 3%, Cobalt Logistics GmbH 3%, and 154 more (most common first)

system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: firstmatch          75.2%  [68.4, 81.6]   
agent                     95.2%  [92.8, 97.2]      +20.0  [12.8, 27.6]    1 of 25              
firstmatch                75.2%  [68.4, 81.6]       +0.0  [0.0, 0.0]      1 of 25              

Expectations for 'agent': locked at 2026-12-03T06:29:01Z, unchanged since the lock.
  E1   accuracy >= 0.9                  observed 0.952: confirmed
  E2   diff_vs_baseline >= 0.2          observed 0.2: confirmed
  E3   missed_costly <= 1               observed 1: confirmed

DECISION: SHIP, AND RE-MEASURE ON CHANGE
  'agent' beats the dumb competitor and missed 1 of 25 cases that matter; the limit written in advance was 1.

By field: accuracy of each system inside each value, 95% intervals (groups resampled).
field              cases  system                 accuracy  95% interval     vs dumb  95% interval   
date                  50  dumb: firstmatch          48.0%  [34.0, 60.0]   
                          agent                     98.0%  [94.0, 100.0]     +50.0  [38.0, 64.0]   
invoice_number        50  dumb: firstmatch         100.0%  [100.0, 100.0] 
                          agent                     96.0%  [90.0, 100.0]      -4.0  [-10.0, 0.0]   
supplier_name         50  dumb: firstmatch          48.0%  [34.0, 60.0]   
                          agent                     94.0%  [86.0, 100.0]     +46.0  [30.0, 62.0]   
total                 50  dumb: firstmatch          80.0%  [68.0, 90.0]   
                          agent                     96.0%  [90.0, 100.0]     +16.0  [4.0, 30.0]    
vat_id                50  dumb: firstmatch         100.0%  [100.0, 100.0] 
                          agent                     92.0%  [84.0, 98.0]       -8.0  [-16.0, -2.0]  

Results written to examples/extraction/results.json
One-page result written to examples/extraction/result_page.md
[exit code 0]
```


### Step 4. The same, split by layout

```
$ python -m mbyt measure examples/extraction/labels.csv --vs firstmatch --by layout
Sample: 250 cases in 50 groups, fingerprint 7aa5cc84ff6adfec
Classes: GB123456789 6%, Alder & Finch Ltd 6%, IT04567890123 4%, Brightwell Office Supplies 4%, IT07654321098 3%, Delta Print S.r.l. 3%, DE298765432 3%, Cobalt Logistics GmbH 3%, and 154 more (most common first)

system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: firstmatch          75.2%  [68.4, 81.6]   
agent                     95.2%  [92.8, 97.2]      +20.0  [12.8, 27.6]    1 of 25              
firstmatch                75.2%  [68.4, 81.6]       +0.0  [0.0, 0.0]      1 of 25              

By layout: accuracy of each system inside each value, 95% intervals (groups resampled).
layout             cases  system                 accuracy  95% interval     vs dumb  95% interval   
A                    120  dumb: firstmatch         100.0%  [100.0, 100.0] 
                          agent                     95.0%  [91.7, 98.3]       -5.0  [-8.3, -1.7]   
B                     80  dumb: firstmatch          60.0%  [60.0, 60.0]   
                          agent                     93.8%  [88.8, 97.5]      +33.8  [28.7, 37.5]   
C                     50  dumb: firstmatch          40.0%  [40.0, 40.0]   
                          agent                     98.0%  [94.0, 100.0]     +58.0  [54.0, 60.0]
[exit code 0]
```


### For contrast: without `--vs` the competitor is 'always the most common value', which is not a competitor for free values

```
$ python -m mbyt measure examples/extraction/labels.csv --expect examples/extraction/expectations.json
Sample: 250 cases in 50 groups, fingerprint 7aa5cc84ff6adfec
Classes: GB123456789 6%, Alder & Finch Ltd 6%, IT04567890123 4%, Brightwell Office Supplies 4%, IT07654321098 3%, Delta Print S.r.l. 3%, DE298765432 3%, Cobalt Logistics GmbH 3%, and 154 more (most common first)

system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: always Alder & Finch Ltd     5.6%  [3.2, 8.0]     
agent                     95.2%  [92.8, 97.2]      +89.6  [86.0, 92.8]    1 of 25              
firstmatch                75.2%  [68.4, 81.6]      +69.6  [61.6, 76.8]    1 of 25              

Expectations for 'agent': locked at 2026-12-03T06:29:01Z, unchanged since the lock.
  E1   accuracy >= 0.9                  observed 0.952: confirmed
  E2   diff_vs_baseline >= 0.2          observed 0.896: confirmed
  E3   missed_costly <= 1               observed 1: confirmed

DECISION: SHIP, AND RE-MEASURE ON CHANGE
  'agent' beats the dumb competitor and missed 1 of 25 cases that matter; the limit written in advance was 1.
[exit code 0]
```


### The one-page result written by step 3 (`examples/extraction/result_page.md`)

```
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
```
