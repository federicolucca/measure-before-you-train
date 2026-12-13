# Ragas → label sheet

Tested on Ragas **0.4.4**. Fixtures: `tests/fixtures/adapters/ragas/result_0.4.4_candidate.real.csv`
and `result_0.4.4_do-nothing.real.json`, real `EvaluationResult.to_pandas()` tables written by
`make_fixture.py` with two non-LLM metrics (`exact_match`, `non_llm_string_similarity`), no API key.
The `do-nothing` run answers "Sorry, I cannot do that." every time.

Ragas writes no result file of its own. Save the table yourself, with an id column (Ragas has no
sample id):

```python
df = result.to_pandas()
df.insert(0, "case_id", my_ids)
df.to_csv("result.csv", index=False)          # or df.to_json("result.json", orient="records")
```

## Convert, then measure

Ragas scores are continuous: a pass needs a threshold per metric (convert refuses without one).

```
python -m mbyt convert ragas tests/fixtures/adapters/ragas/result_0.4.4_candidate.real.csv \
    tests/fixtures/adapters/ragas/result_0.4.4_do-nothing.real.json --system candidate,do-nothing \
    --threshold exact_match=1,non_llm_string_similarity=0.8 -o labels.csv
python -m mbyt measure labels.csv --vs do-nothing
```
```
system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: do-nothing           0.0%  [0.0, 0.0]
candidate                 50.0%  [0.0, 100.0]      +50.0  [0.0, 100.0]
do-nothing                 0.0%  [0.0, 0.0]         +0.0  [0.0, 0.0]
```

A case passes when every metric reaches its threshold (`--metric NAME` to judge by one only;
`--critical NAME` for a metric whose failure fails the case whatever the others say).
`score.<system>` is the mean of the metric scores. Add `--matters-col` and `--thread-col` if your
table has those columns, or `--matters-file`.

## The do-nothing competitor here

Label is `pass`, pred is the thresholded verdict: "always pass" would score 100%. Run the same
dataset with a canned `response` and use `--vs`. `--pred answer` (label = `reference`, pred =
`response`) only makes sense for short categorical answers: on the free-text fixture the kit's
default competitor becomes "always I cannot share card details.", which tells you nothing.

## Mapping

| Sheet | Ragas table |
|---|---|
| `id` | `--id-col`, else the first of `id`, `case_id`, `sample_id`, else the row number (`r1`, ...) |
| system | the file name (`--system` renames) |
| `label` | `pass` (with `--pred answer`: `reference`, or the pre-0.2 `ground_truth`) |
| `pred.<system>` | `pass` when every metric counted reaches its `--threshold`; discrete metrics give their own pass/fail; `error` on NaN |
| `thread`, `matters` | `--thread-col`, `--matters-col` |
| `score.<system>` | mean of the metric scores, or the `--metric` score |

Metric columns are found automatically (numeric or pass/fail columns that are not dataset
input); `--metrics a,b` lists them by hand. `--rows check` gives one row per metric.
