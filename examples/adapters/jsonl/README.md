# Plain JSONL → label sheet

For any tool without an adapter: write one JSON object per line and convert. Fixtures:
`tests/fixtures/adapters/jsonl/results_1.long.jsonl` and `results_1.wide-runs.jsonl` (hand-written:
this is our own format, convention version 1).

**Long** lines, one per case and system:

```json
{"id": "c1", "system": "modelA", "label": "refuse", "pred": "refuse", "thread": "t1", "matters": 1, "score": 0.9, "conf": 0.8, "acted": 1}
{"id": "c1", "system": "always-refuse", "label": "refuse", "pred": "refuse", "thread": "t1", "matters": 1}
```

**Wide** lines, one per case, with the label sheet's own column names:

```json
{"id": "c1", "label": "refuse", "pred.modelA": "refuse", "pred.modelB": "approve", "score.modelA": 0.9, "thread": "t1", "matters": true, "run": 1}
```

Required: `id`, `label`, and `pred` with `system` (long) or `pred.<system>` keys (wide).
`thread` defaults to the id, `matters` to 0 when other lines give it; other keys are ignored.
Two lines with the same id and system are an error, unless `--repeat-field run` says which run
each line is (then rows `<id>#<run>`, or `--repeats columns`).

## Convert, then measure

```
python -m mbyt convert jsonl tests/fixtures/adapters/jsonl/results_1.long.jsonl -o labels.csv
python -m mbyt measure labels.csv
```
```
system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: always approve      50.0%  [0.0, 100.0]
modelA                    75.0%  [0.0, 100.0]      +25.0  [0.0, 50.0]     1 of 2               0 of 2
always-refuse             50.0%  [0.0, 100.0]       +0.0  [-100.0, 100.0] 0 of 2
```

## The do-nothing competitor here

You write the labels, so the kit's default competitor ("always the most common label") applies
as it is. If your lines carry pass/fail verdicts instead of answers (label `pass`), add the lines
of a do-nothing system and compare with `--vs` (see `../README.md`).
