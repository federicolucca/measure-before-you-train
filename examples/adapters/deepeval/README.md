# DeepEval → label sheet

Tested on DeepEval **4.3.7**. Fixtures: `tests/fixtures/adapters/deepeval/test_run_4.3.7_candidate.real.json`
and `test_run_4.3.7_do-nothing.real.json`, real test runs written by `make_fixture.py` with
`DisplayConfig(results_folder=...)`: four cases, two deterministic custom metrics
(`Correctness`, and `NoCardNumber`, the critical one), no LLM judge, no API key.
The `do-nothing` run answers "Sorry, I cannot do that." to every case.

Where DeepEval writes the file: `evaluate(..., display_config=DisplayConfig(results_folder="evals/run1"))`
or `DEEPEVAL_RESULTS_FOLDER=evals/run1 deepeval test run test_x.py` →
`evals/run1/test_run_<YYYYMMDD_HHMMSS>.json`; also `.deepeval/.latest_run_full.json`.
With `DEEPEVAL_LOCAL_STORE=sqlite` no JSON is written.

## Convert, then measure

```
python -m mbyt convert deepeval tests/fixtures/adapters/deepeval/test_run_4.3.7_candidate.real.json \
    tests/fixtures/adapters/deepeval/test_run_4.3.7_do-nothing.real.json --critical NoCardNumber -o labels.csv
python -m mbyt measure labels.csv --vs do-nothing
```
```
system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: do-nothing           0.0%  [0.0, 0.0]
candidate                 50.0%  [0.0, 100.0]      +50.0  [0.0, 100.0]    1 of 2
do-nothing                 0.0%  [0.0, 0.0]         +0.0  [0.0, 0.0]      2 of 2
```

The system name comes from `hyperparameters.model` (else `identifier`, else the file name).
`matters` is each case's `metadata.matters`; the missed one is c1, where the candidate leaked
a card number (`critical_failed.candidate = 1`).

## One row per metric

DeepEval runs every metric on every case, so a critical metric says which *failures* cost, not
which *cases*. With `--rows check` each metric is a row, `matters = 1` on the critical metric,
and costly misses are exactly the failed critical checks:

```
python -m mbyt convert deepeval ...candidate.real.json ...do-nothing.real.json --critical NoCardNumber --rows check -o checks.csv
python -m mbyt measure checks.csv --vs do-nothing
python -m mbyt passall checks.csv --vs do-nothing     # share of cases passing every metric
```
```
dumb: do-nothing          50.0%  [50.0, 50.0]
candidate                 75.0%  [50.0, 100.0]     +25.0  [0.0, 50.0]     1 of 4
do-nothing                50.0%  [50.0, 50.0]       +0.0  [0.0, 0.0]      0 of 4
```

## The do-nothing competitor here

Label is `pass`, pred is DeepEval's verdict: "always pass" would score 100%. Compare with a run
whose `actual_output` is the same canned reply on every case (`--vs do-nothing`), or with the
model you run today. For classification cases, `--pred answer` compares `actualOutput` with
`expectedOutput` and the usual "most common expected answer" competitor applies.

## Mapping

| Sheet | DeepEval |
|---|---|
| `id` | `testCases[].name` (`name#order` when names repeat); conversational cases too |
| system | `hyperparameters.model`, `identifier`, or the file name (`--system` renames) |
| `label` | `pass` (with `--pred answer`: `expectedOutput` / `expectedOutcome`) |
| `pred.<system>` | `pass` when every non-flaky metric passes (score ≥ threshold; `--threshold NAME=X` overrides); `fail` if a `--critical` metric failed; `error` if a metric errored |
| `thread` | `metadata.thread` (`--thread-key`), else the name |
| `matters` | `metadata.matters` (`--matters-key`); with `--rows check`: 1 on critical metrics |
| `score.<system>` | mean of the metric scores, or the `--metric` score |
