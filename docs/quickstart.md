# Quickstart

A complete run on the bundled example, from a checkout (see [Install](install.md#from-source)). Run every command from the root of the clone.

`examples/tickets/` holds **synthetic** support tickets: generated from templates, with a keyword "agent" and the generator's ground truth standing in for hand labels. It shows the mechanics and says nothing about any real system. Because the tickets come from a small set of templates, round 2 is easier than fresh production data would be.

All the output below was produced by running the commands with kit 0.14.0.

## 1. How precise can a sample be?

Before labelling, check how many cases you need.

```console
$ mbyt margin 150
How far the true value can be from what you measure (95%, Wilson interval).
 cases   measured 50%   measured 80%   measured 95%
   150           ±7.9           ±6.4           ±3.6
Points, not per cent of the value. Two systems closer than this are not shown to differ.
```

## 2. Write what you expect, then lock it

`examples/tickets/expectations.json` was written before looking at results:

```json
{
  "task": "Route a support ticket to one of five queues, and escalate the ones that cannot wait.",
  "system": "keyword",
  "max_missed_costly": 2,
  "expectations": [
    {"id": "E1", "metric": "accuracy", "op": ">=", "value": 0.80},
    {"id": "E2", "metric": "diff_vs_baseline", "op": ">=", "value": 0.20},
    {"id": "E3", "metric": "missed_costly", "op": "<=", "value": 2}
  ]
}
```

(The file also carries a `why` for each expectation and a date.) For your own run you freeze it with `mbyt lock expectations.json` and commit both files before you open the results. The bundled example already ships with its `.lock`.

## 3. Draw the sample, label it

With a production log of your own:

```bash
mbyt sample production_log.csv -n 150 -o to_label.csv
```

You then fill in `label` (and `matters`, 1 when a mistake on that case costs something you can name) by hand, hiding the `pred.*` columns while you do it. The example already has a labelled sheet: `examples/tickets/labels.csv`. Its columns are described in [the label sheet](protocol.md#the-label-sheet).

## 4. Measure round 1

```console
$ mbyt measure examples/tickets/labels.csv --expect examples/tickets/expectations.json
Sample: 156 cases in 153 groups, fingerprint 90a444346cca0f36 (weighted)
Classes: how_to 54%, billing 21%, bug 19%, other 5%, outage 2%

system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: always how_to       54.1%  [46.1, 62.3]
keyword                   56.6%  [48.4, 64.3]       +2.5  [-7.1, 11.6]    18 of 22             13 of 134
cautious                  56.6%  [48.4, 64.3]       +2.5  [-7.1, 11.6]    10 of 22             13 of 134

Expectations for 'keyword': locked at 2026-12-01T09:01:06Z, unchanged since the lock.
  E1   accuracy >= 0.8                  observed 0.5657: refuted
  E2   diff_vs_baseline >= 0.2          observed 0.0246: refuted
  E3   missed_costly <= 2               observed 18: refuted

DECISION: not shown
  'keyword' is not shown to beat a competitor that reads nothing and always answers 'how_to': the 95% interval of the difference (-0.071 to +0.116) includes zero or is below it.
```

The keyword rules score 56.6% against 54.1% for always answering `how_to`, and the interval of the difference includes zero: **not shown**. All three expectations are refuted, and 18 of the 22 cases that matter were missed.

## 5. Fix, then re-measure on fresh cases

Round 2 judges a corrected set of rules on 150 fresh cases, with its own locked expectations:

```console
$ mbyt measure examples/tickets/labels_round2.csv --expect examples/tickets/expectations_round2.json
Sample: 150 cases in 145 groups, fingerprint ab14fb4cafc43b05
Classes: how_to 56%, bug 23%, billing 17%, outage 3%, other 1%

system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: always how_to       56.0%  [47.7, 64.4]
keyword                   62.7%  [55.0, 70.0]       +6.7  [-2.6, 15.5]    14 of 19             3 of 131
keyword_v2                92.7%  [88.4, 96.6]      +36.7  [26.5, 47.0]    1 of 19              0 of 131

Expectations for 'keyword_v2': locked at 2026-12-01T09:01:37Z, unchanged since the lock.
  E1   accuracy >= 0.8                  observed 0.9267: confirmed
  E2   diff_vs_baseline >= 0.2          observed 0.3667: confirmed
  E3   missed_costly <= 2               observed 1: confirmed

DECISION: SHIP, AND RE-MEASURE ON CHANGE
  'keyword_v2' beats the dumb competitor and missed 1 of 19 cases that matter; the limit written in advance was 2.
```

## 6. Write the one-page result and compare

```bash
mbyt measure examples/tickets/labels_round2.csv --expect examples/tickets/expectations_round2.json \
    -o round2.json --page result_page.md
mbyt compare examples/tickets/results.json examples/tickets/results_round2.json
```

`--page` writes the one-page result as Markdown (with fields for you to fill in: the task sentence, the limits). `compare` lines two result files up. Here the two rounds were measured on different samples, and the command says so:

```console
$ mbyt compare examples/tickets/results.json examples/tickets/results_round2.json
WARNING: the two results were measured on different labelled samples (90a444346cca0f36 vs ab14fb4cafc43b05).
A change in the numbers can come from the sample, not from the system. Measure both on the same sheet.

system                  accuracy before    after  missed before  after
cautious                          56.6%      n/a             10    n/a
keyword                           56.6%    62.7%             18     14
keyword_v2                          n/a    92.7%            n/a      1

Decision before: not shown
Decision after:  SHIP, AND RE-MEASURE ON CHANGE
```

For a real change, re-measure the new system **on the same sheet** (new `pred.*` column) so that the comparison is clean.

## 7. Hand it to people

```bash
mbyt report round2.json --sheet examples/tickets/labels_round2.csv \
    --expect examples/tickets/expectations_round2.json -o report.html
```

See [Report](report.md).

## More of the same sheet

`labels_tools.csv` adds a made-up "model" with a confidence, a score and a second answer, to try the other tools:

```bash
mbyt threshold   examples/tickets/labels_tools.csv --system model
mbyt calibration examples/tickets/labels_tools.csv --system model
mbyt stability   examples/tickets/labels_tools.csv --system model
mbyt agree       examples/tickets/labels_round2.csv examples/tickets/second_annotator.csv
mbyt curve       examples/tickets/labels_tools.csv --sizes 10 25 50 100   # needs scikit-learn
```

The other bundled examples (`routing`, `extraction`, `judge`, `workflow`) are synthetic and deterministic; `python examples/<name>/build_example.py` rewrites their files, and each has a README with its commands. The `judge` example checks a made-up judge on 200 labelled replies and corrects the rate it reports on 1,000 unlabelled ones:

```console
$ mbyt judge examples/judge/labels.csv --system judge --apply examples/judge/production.csv
Judge 'judge', failure = 'fail'. Split: 50% of the groups at random (seed 0).
part    cases  failures  caught     TPR  95% interval     good  false alarms     TNR  95% interval
dev        98        28      22   78.6%  [60.5, 89.8]       70             6   91.4%  [82.5, 96.0]
test      102        39      30   76.9%  [61.7, 87.4]       63             6   90.5%  [80.7, 95.6]
TPR: share of the failures the judge catches. TNR: share of the good cases it lets pass. Only the test line counts: the dev cases have shaped the judge.

On 1000 cases without human labels the judge reports 155 failures: 15.5% [13.4, 17.9].
Corrected with the test TPR and TNR: 8.9% [0.0, 19.2].
corrected = (observed + TNR - 1) / (TPR + TNR - 1). The interval resamples the test cases and the judged cases.
```
