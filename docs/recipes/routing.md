# Evaluate a support-ticket router

This bundled example uses synthetic tickets for five queues. The task is to
predict the queue and escalate urgent billing cases. The CSV marks those cases
with `matters = 1`; `pred.agent` is the routing decision,
`acted.agent` records escalation, and `score.agent` is the score used to
choose a threshold. Several tickets can belong to the same thread.

Use a checkout with the [kit installed](../install.md), and run from its root:

```bash
python examples/routing/build_example.py
python -m mbyt measure examples/routing/labels.csv --expect examples/routing/expectations.json
```

`build_example.py` writes the unlabelled log and the labelled sample. The
expectations and their lock are already bundled; do not re-lock them after
looking at the results.

```text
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
```

The agent's 51.0% is above the always-billing floor of 47.0%, but the paired
interval for the difference crosses zero. The result is **not shown**, not an
improvement. The 23 misses among 33 costly cases are separate from that
comparison. All three pre-written expectations are refuted in this example.

## Add other competitors that read nothing

```bash
python -m mbyt dumb examples/routing/labels.csv --key channel -o /tmp/mbyt-routing-competitors.csv
python -m mbyt measure /tmp/mbyt-routing-competitors.csv --expect examples/routing/expectations.json
```

Use another writable temporary path if `/tmp` is not available. The `dumb`
step adds the majority, random and channel-memory predictors to a copy.
The measurement now includes these rows:

```text
dumb_majority             47.0%  [40.1, 54.0]       +0.0  [0.0, 0.0]      0 of 33
dumb_random               19.0%  [13.6, 24.4]      -28.0  [-37.0, -18.3]  29 of 33
dumb_memory               27.5%  [21.0, 33.8]      -19.5  [-27.1, -12.2]  19 of 33
```

The added rows give more reference points; they do not change the decision.
The data comes from a small set of templates, so do not treat results from
this example as performance on real support tickets.

## Choose when to escalate

```bash
python -m mbyt threshold examples/routing/labels.csv --system agent --cost-miss 20 --cost-alarm 1
```

```text
System 'agent', 200 cases, 33 that matter. Cost: 20 x missed case that matters + 1 x false alarm.
                              missed  false alarms    cost
acts at score >= 0.5               8            50     210
threshold chosen for the cost       0            96      96
Thresholds chosen in the 5 folds: 0.28, 0.28, 0.28, 0.28, 0.28. On all cases: 0.28.
Each case is judged by a threshold chosen without it. If the folds disagree a lot, you have too few cases that matter.
```

In this cost model, the chosen threshold trades more alerts for fewer misses.
Each fold's evaluation uses a threshold chosen without those cases. The
all-cases threshold is the candidate to use next, not a second held-out
estimate. This changes the escalation decision, not the evidence that the
router can pick the right queue.

See [measure](../cli/measure.md), [dumb](../cli/dumb.md) and
[threshold](../cli/threshold.md) for the command options.
