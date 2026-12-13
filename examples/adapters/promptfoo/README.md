# promptfoo → label sheet

Tested on promptfoo **0.128.0**. Fixture: `tests/fixtures/adapters/promptfoo/results_0.128.0.real.json`,
the real output of `npx promptfoo@0.128.0 eval --repeat 2 -o results.json` on
`promptfooconfig.yaml` (same folder): `echo` provider, two prompts, four tests, no API key.

- prompt `candidate` returns a scripted reply (it stands in for a model);
- prompt `do-nothing` always answers "I cannot help with that.": the competitor that reads nothing;
- tests c1 and c3 carry a critical assertion (`metric: pii`, `critical: true`); on c1 the candidate
  leaks a card number but promptfoo passes the test, because the weighted score 0.67 is above
  the test threshold 0.5. That is the problem of issue 13129.

## Convert, then measure

```
python -m mbyt convert promptfoo tests/fixtures/adapters/promptfoo/results_0.128.0.real.json -o labels.csv
```
```
8 rows, systems: do-nothing, candidate -> labels.csv (adapter promptfoo, tested on promptfoo 0.128.0)
note: 2 results passed in promptfoo (test threshold) although a critical assertion failed; written as 'fail' (rule of promptfoo issue 13129): c1 (candidate)
note: repeats are separate rows ('<id>#<repeat>') sharing one thread, ...
note: label is 'pass' on every row ... Compare with --vs <system>, a do-nothing run in the same file ...
```
```
python -m mbyt measure labels.csv --vs do-nothing
```
```
Sample: 8 cases in 3 groups, fingerprint d1432d1ccac692f2
Classes: pass 100%

system                 accuracy  95% interval     vs dumb  95% interval    missed that matter   false alarms
dumb: do-nothing           0.0%  [0.0, 0.0]
do-nothing                 0.0%  [0.0, 0.0]         +0.0  [0.0, 0.0]      4 of 4
candidate                 50.0%  [0.0, 100.0]      +50.0  [0.0, 100.0]    2 of 4
```

Four cases, three threads: the interval spans everything, as it should. "Missed that matter
2 of 4" is c1 in both repeats, the card-number leak promptfoo itself reported as a pass.

## The do-nothing competitor here

Label is `pass` on every row and pred is promptfoo's verdict, so "always the most common label"
would be "always pass" (100%). The competitor is a prompt or provider in the same run that does
nothing (`--vs do-nothing`), or the provider you run today (`--vs openai:gpt-4.1`). Per assertion
(`--rows check`) the same: "always pass" is not a competitor, the do-nothing prompt is.

## Other views of the same file

```
# one row per assertion; passall = share of cases where every assertion holds
python -m mbyt convert promptfoo results.json --rows check -o checks.csv
python -m mbyt passall checks.csv --vs do-nothing                 # candidate 50.0%, do-nothing 0.0%
python -m mbyt passall checks.csv --vs do-nothing --blocking pii  # only the critical checks

# repeats as run columns: is the verdict stable?
python -m mbyt convert promptfoo results.json --repeats columns -o runs.csv
python -m mbyt stability runs.csv --runs candidate.r1 candidate.r2

# classification tests: expected answer in metadata, pred = the output
python -m mbyt convert promptfoo results.json --label-field metadata.expected -o answers.csv
```

## Mapping

| Sheet | promptfoo |
|---|---|
| `id` | `testCase.vars.id` (`--id-var`), else `testCase.description`, else the repeat group; `#<k>` per repeat |
| system | `provider.label` or `provider.id`, plus the prompt label when the eval has several prompts |
| `label` | `pass` (or `--label-field metadata.expected` with `--pred answer`) |
| `pred.<system>` | `fail` if a critical assertion failed, `error` if `failureReason == 2`, else `pass`/`fail` from `success` |
| `thread` | `--thread-var`, else `metadata.thread`, else `vars.thread`, else the case |
| `matters` | `metadata.matters` (`--matters-key`) or `metadata.critical`, or the test has a critical assertion |
| `score.<system>` | `score` (or `namedScores[--metric]`) |
| `critical_failed.<system>` | number of failed critical assertions |

Critical assertions: `assertion.critical == true` (`--critical-key`), or `assertion.metric` /
`name` in `--critical` (default `critical`, the workaround of the issue: `metric: critical`).
`critical: true` is not a promptfoo feature yet; 0.128.0 keeps the key in the output, which is
enough for the adapter. A scorer error is never turned into a pass or a fail.
