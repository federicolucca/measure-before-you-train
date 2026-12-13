# GitHub Action

The repository is also a GitHub Action, **MBYT Eval Gate**. On every pull request it measures your labelled sample, writes the one-page result to the job summary, posts one comment on the pull request (updated in place on every push) and fails the check by the rule you choose.

```yaml
permissions:
  contents: read
  pull-requests: write          # for the comment

steps:
  - uses: actions/checkout@v6
  - id: gate
    uses: federicolucca/measure-before-you-train@v0
    with:
      labels: evals/labels.csv
      expectations: evals/expectations.json   # commit its .lock too
      fail-on: worse,not-shown,costly-miss-limit
```

`@v0` moves with every 0.x release; pin a release tag (for example `@v0.14.0`) or a commit to stay put.

## `fail-on`

A comma list:

| Value | The check fails when |
|---|---|
| `worse` (default) | the whole interval of the difference from the competitor is below zero |
| `not-shown` | the agent is not shown to beat the competitor (includes `worse`) |
| `costly-miss-limit` | more costly misses than `max_missed_costly` in the expectations, or than the `costly-miss-limit` input; the check also fails when either is unknown |
| `undecided` | the decision is UNDECIDED, or there is no expectations file |
| `none` | never |

Setting `costly-miss-limit` in the workflow is printed on the page and in the comment: it was not written before looking.

## Inputs

| Input | Meaning |
|---|---|
| `labels` (required) | Label sheet (CSV, JSON or JSON Lines), or the output of the tool named in `adapter` |
| `expectations` | Expectations file (JSON). Its `.lock` next to it must match, or the page says it was not pre-registered |
| `systems` | Comma list of systems to report (default all `pred.*` columns) |
| `system` | The system the decision is about (default the one the expectations name, else the first) |
| `vs` | A system on the sheet used as the competitor (default "always the most common label") |
| `adapter` | `none`, `promptfoo`, `inspect`, `deepeval`, `ragas` or `jsonl`: anything but `none` runs `mbyt convert <adapter>` first (see [Adapters](adapters.md)) |
| `fail-on` | See above |
| `costly-miss-limit` | Overrides `max_missed_costly`. Printed on the page as not pre-registered |
| `comment` | Post or update one comment on the pull request (default `true`) |
| `report` | Render `report.html` with [`mbyt report`](report.md) and upload it as a workflow artifact (default `true`) |
| `card` | Also render `card.png` (installs the `[report]` extra), add it to the artifact and link it in the comment (default `false`) |
| `artifact-name` | Name of the uploaded artifact (default `mbyt-eval-report`). Change it when the action runs more than once in a workflow |
| `output-dir` | Where `result.json`, `result.md` and the report are written (default `$RUNNER_TEMP/mbyt-gate`) |
| `python-version` | Python used by the action (default 3.12) |
| `mbyt-version` | Default: the action's own version. A release tag installs that version from PyPI; `@v0` or a branch installs the action's own checkout |

## Outputs

`decision` (`ship`, `fix`, `not_shown`, `worse`, `undecided`, or `none`), `decision-text`, `system`, `accuracy`, `interval` (`low,high`), `diff`, `diff-interval`, `costly-misses`, `cases-that-matter`, `passed`, `result-json`, `result-page`, `report-html`, `artifact-url`.

## A complete workflow

[`examples/ci/mbyt-gate.yml`](https://github.com/federicolucca/measure-before-you-train/blob/main/examples/ci/mbyt-gate.yml) runs the action on the bundled tickets example: round 2 passes every condition, and round 1 fails with `fail-on: not-shown`. This repository tests the action on both rounds in `.github/workflows/action-selftest.yml`.

```yaml
- name: Use the outputs
  run: |
    echo "decision: ${{ steps.gate.outputs.decision }}"
    echo "accuracy: ${{ steps.gate.outputs.accuracy }} [${{ steps.gate.outputs.interval }}]"
    echo "vs competitor: ${{ steps.gate.outputs.diff }} [${{ steps.gate.outputs.diff-interval }}]"
    echo "costly misses: ${{ steps.gate.outputs.costly-misses }} of ${{ steps.gate.outputs.cases-that-matter }}"
```

## Permissions and forks

The comment uses only the workflow's `GITHUB_TOKEN`; no other secret is used, and the action only calls official `actions/*` actions. On pull requests from forks the token cannot write, so the comment is skipped; the job summary and the check still work.

## Without the Action

The same gate in any CI, using the command line:

```bash
mbyt measure labels.csv --expect expectations.json --format json > results.json
python -c "import json,sys; sys.exit(json.load(open('results.json'))['decision']['code'] in ('worse','not_shown'))"
```

`--format markdown` prints the one-page result to standard output. With `json` or `markdown` the "written to" notes go to standard error.
