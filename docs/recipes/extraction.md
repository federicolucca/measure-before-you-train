# Evaluate invoice extraction by field and by document

This synthetic example contains invoices with several layouts. Every row in
`examples/extraction/labels.csv` is one document-field pair; `thread`
identifies the document. The label and predictions are normalised strings and
scored by exact match. `pred.agent` represents a synthetic extractor and
`pred.firstmatch` is a regular-expression rule. The generator also writes
`documents.csv` so you can inspect the source text. Rows marked `matters = 1`
are totals on higher-value invoices.

Use the [installed kit in a checkout](../install.md), and run from its root.
The example's expectations and lock are already included.

```bash
python examples/extraction/build_example.py
python -m mbyt measure examples/extraction/labels.csv --vs firstmatch --by field --expect examples/extraction/expectations.json
```

An always-most-common-value comparison would be misleading for fields such
as invoice numbers. The `--vs firstmatch` option names the rule as the
competitor. The run prints the overall decision, then a per-field breakdown.
These are excerpts from the same run:

```text
Sample: 250 cases in 50 groups, fingerprint 7aa5cc84ff6adfec
dumb: firstmatch          75.2%  [68.4, 81.6]
agent                     95.2%  [92.8, 97.2]      +20.0  [12.8, 27.6]    1 of 25
DECISION: SHIP, AND RE-MEASURE ON CHANGE
By field: accuracy of each system inside each value, 95% intervals (groups resampled).
field              cases  system                 accuracy  95% interval     vs dumb  95% interval
invoice_number        50  dumb: firstmatch         100.0%  [100.0, 100.0]
                          agent                     96.0%  [90.0, 100.0]      -4.0  [-10.0, 0.0]
vat_id                50  dumb: firstmatch         100.0%  [100.0, 100.0]
                          agent                     92.0%  [84.0, 98.0]       -8.0  [-16.0, -2.0]
```

The agent leads overall but is worse on VAT IDs: 92.0% versus 100.0%, with
the difference interval below zero. For invoice number the interval reaches
zero, so the measured difference is not conclusive. The overall **ship**
decision is based on the written expectations; it does not guarantee every
field is ready. The intervals resample documents, not individual fields as
if they were independent.

## Ask how often a full invoice passes

```bash
python -m mbyt passall examples/extraction/labels.csv --vs firstmatch
```

```text
Pass-all rate: a group passes only if every one of its rows is right. 50 groups, 250 rows.
system                  passing  pass-all  95% interval     vs firstmatch  95% interval
firstmatch                   24     48.0%  [34.0, 60.0]
agent                        38     76.0%  [64.0, 86.0]             +28.0  [10.0, 46.0]
  firstmatch fails on: date 26 (0 only this), supplier_name 26 (0 only this), total 10 (0 only this)
  agent fails on: vat_id 4 (4 only this), supplier_name 3 (3 only this), invoice_number 2 (2 only this), total 2 (2 only this), date 1 (1 only this)
Drill down with: python -m mbyt measure <sheet> --by field. Groups failing 'only this' are the ones a fix there would turn.
```

The 76.0% pass-all rate means 38 of 50 invoices have every field right.
This is a stricter success definition than overall field accuracy. The
`fails on` counts show where invoices fail; `only this` counts mark the
ones that fixing that field alone would turn into passes. Here four agent
documents would pass if only their VAT ID were corrected.

If only some fields block release, use
`--blocking total,vat_id` to restrict the group check to those fields.
See [measure](../cli/measure.md) and [passall](../cli/passall.md) for the
command options.
