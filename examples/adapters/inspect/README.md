# Inspect AI → label sheet

Tested on Inspect AI **0.3.297**. Fixtures: `tests/fixtures/adapters/inspect/log_0.3.297_scripted.real.json`
and `log_0.3.297_mockllm-default.real.json`, real JSON logs of the same task (4 samples × 2
epochs, scorer `match`) run offline on the built-in `mockllm/model` by `make_fixture.py`:

- `scripted`: a solver gives a fixed answer per sample and epoch (it stands in for a model);
- `mockllm`: plain mockllm, always "Default output from mockllm/model": the competitor that reads nothing.

Both logs name the model `mockllm/model`, so `--system` names them apart.

## Convert, then measure

```
python -m mbyt convert inspect tests/fixtures/adapters/inspect/log_0.3.297_scripted.real.json \
    tests/fixtures/adapters/inspect/log_0.3.297_mockllm-default.real.json --system scripted,mockllm -o labels.csv
python -m mbyt measure labels.csv --vs mockllm
```
```
system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: mockllm              0.0%  [0.0, 0.0]
scripted                  75.0%  [50.0, 100.0]     +75.0  [50.0, 100.0]   1 of 4
mockllm                    0.0%  [0.0, 0.0]         +0.0  [0.0, 0.0]      4 of 4
```

75% is the `accuracy` Inspect reports for the scripted run. The missed case that matters is c1,
epoch 2 (`metadata.matters = 1`).

## The do-nothing competitor here

By default (`--pred outcome`) label is `pass` and pred is pass/fail from the scorer, so "always
the most common label" would be "always pass". Run the task once on `mockllm/model` (or any
model you want to beat) and use `--vs`. When the target is a class, `--pred answer` compares
the scorer's extracted answer with `target`, and the kit's usual competitor works again:

```
python -m mbyt convert inspect .../log_0.3.297_scripted.real.json --pred answer -o answers.csv
python -m mbyt measure answers.csv
```
```
dumb: always approve      50.0%  [0.0, 100.0]
mockllm/model             75.0%  [50.0, 100.0]     +25.0  [-50.0, 100.0]  1 of 4
```

## Epochs

Epochs are rows `<id>#<epoch>` with one thread per sample (default), or run columns:

```
python -m mbyt convert inspect .../log_0.3.297_scripted.real.json --repeats columns -o runs.csv
python -m mbyt stability runs.csv --runs mockllm/model.r1 mockllm/model.r2
```
```
Same answer in every run on 2 cases (50.0%) [15.0, 85.0].
```

## `.eval` files

Since 0.3.206 Inspect writes `.eval` archives with zstd-compressed members, which Python's
standard library reads only from 3.14. The adapter tries; on 3.13 or older it stops with the
command to run:

```
inspect log convert logs/x.eval --to json --output-dir logs/json
```

Or write JSON logs directly: `inspect eval task.py --log-format json`.

## Mapping

| Sheet | Inspect |
|---|---|
| `id` | `samples[].id`, plus `#<epoch>` when there are several epochs |
| system | `eval.model` (rename with `--system`) |
| `label` | `pass` (with `--pred answer`: `target`; a list is joined with `|`) |
| `pred.<system>` | `pass` when the scorer value reaches `--pass-at` (default 1.0; C=1, P=0.5, I=0, N=0), else `fail`; `error` when the sample errored |
| `thread` | `metadata.thread` (`--thread-field`), else the sample id |
| `matters` | `metadata.matters` (`--matters-field`) |
| `score.<system>` | the scorer value as a number (`--value-key` for scorers that return a dict) |
| `conf.<system>` | `scores[x].metadata[--conf-field]`, if given |

`--scorer` picks the scorer when the task has several (default: the first in `results.scores`).
