# OpenAI evals → label sheet

Tested on openai/evals **main at commit 8eac7a7** (the repo has no releases). Fixtures:
`tests/fixtures/adapters/openai-evals/evallog_8eac7a7_scripted.real.jsonl` and
`evallog_8eac7a7_dummy.real.jsonl`, real record logs of `oaieval` on the stock `Match` eval with
four synthetic samples (`make_fixture/`), offline:

- `scripted`: a completion function answering from a fixed table (it stands in for a model);
- `dummy`: oaieval's built-in completion function, "This is a dummy response.": the competitor
  that reads nothing.

## Convert, then measure

The log has the expected answer of each sample, so for class answers `--pred answer` is the
natural view, and the kit's usual competitor ("always the most common expected answer") works:

```
python -m mbyt convert openai-evals tests/fixtures/adapters/openai-evals/evallog_8eac7a7_scripted.real.jsonl \
    tests/fixtures/adapters/openai-evals/evallog_8eac7a7_dummy.real.jsonl --pred answer -o labels.csv
python -m mbyt measure labels.csv
```
```
system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: always approve      50.0%  [0.0, 100.0]
scripted                  75.0%  [25.0, 100.0]     +25.0  [-50.0, 100.0]
dummy                      0.0%  [0.0, 0.0]        -50.0  [-100.0, 0.0]
```

75% is the `accuracy` in the log's `final_report`. With four samples the interval includes
zero: the scripted function is not shown to beat "always approve".

## The do-nothing competitor here

- `--pred answer`: "always the most common expected answer" (above), or `--vs dummy`.
- `--pred outcome` (default): label `pass`, pred from `data.correct`, so "always pass" would score
  100%; use `--vs dummy` (or `--vs` the model you run today).

## Mapping

| Sheet | record log |
|---|---|
| `id` | `sample_id` of each `match` event (`#<k>` when a sample has several match events) |
| system | `spec.completion_fns` (`--system` renames) |
| `label` | `pass` (with `--pred answer`: `data.expected`, first item if a list) |
| `pred.<system>` | `pass` / `fail` from `data.correct` (with `--pred answer`: `data.picked`, else `data.sampled`, else `<none>`) |
| `thread` | the sample id |
| `matters` | not in the log: `--matters-file` (one id per line, or CSV `id,matters`) |
| `score.<system>` | 1 if correct, else 0 |

Only `match` events are read (evals that record matches: Match, Includes, FuzzyMatch, ...).
Model-graded evals that record only `metrics` events are not supported.
