<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/mbyt-logo-dark.svg">
    <img src="brand/mbyt-logo-light.svg" alt="mbyt: Measure Before You Train" width="420">
  </picture>
</p>

# Measure Before You Train

[![CI](https://github.com/federicolucca/measure-before-you-train/actions/workflows/ci.yml/badge.svg)](https://github.com/federicolucca/measure-before-you-train/actions/workflows/ci.yml)
[![coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/federicolucca/measure-before-you-train/badges/coverage.json)](https://github.com/federicolucca/measure-before-you-train/actions/workflows/ci.yml)
[![Docs](https://github.com/federicolucca/measure-before-you-train/actions/workflows/docs.yml/badge.svg)](https://federicolucca.github.io/measure-before-you-train/)
[![PyPI](https://img.shields.io/pypi/v/measure-before-you-train?label=pypi)](https://pypi.org/project/measure-before-you-train/)
[![Python](https://img.shields.io/pypi/pyversions/measure-before-you-train?label=python)](https://pypi.org/project/measure-before-you-train/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/federicolucca/measure-before-you-train/blob/main/LICENSE)

A one-week protocol, and a toolbox that runs it, to evaluate an AI agent on your own data. It starts from the competitor nobody bothers to run: the one that does not read the input.

**Documentation: [federicolucca.github.io/measure-before-you-train](https://federicolucca.github.io/measure-before-you-train/)** (install, quickstart, command reference, Python API, GitHub Action, adapters, report, MCP server, protocol). Contributing: [CONTRIBUTING.md](CONTRIBUTING.md).

## The book

This kit is the companion to the field guide *Measure Before You Train:
A one-week field guide to evaluating an AI agent on your own data*.

Free starter kit (the one-page protocol and all the worksheets): https://www.fedeaidev.com/measure-before-you-train  
Kindle: https://www.amazon.com/dp/B0HTPS292Z  
Paperback: https://www.amazon.com/dp/B0HTSQBNWF

At the end of the week you have one page that answers four questions:

1. Does the agent beat a competitor that reads nothing?
2. How many of the mistakes that cost did it make?
3. What did you expect, written down before you looked?
4. Ship, fix, or stop?

This repository is the kit. The protocol is described step by step, with a worked case, in the field guide *Measure Before You Train: a one-week field guide to evaluating an AI agent on your own data* ([fedeaidev.com/measure-before-you-train](https://www.fedeaidev.com/measure-before-you-train); free starter kit there).

**Status: protocol v0.9.** It has been run end to end on one real case (a personal email agent, [arXiv:2610.32955](https://arxiv.org/abs/2610.32955)). It becomes 1.0 after people other than the author have run it on their own agents. If you do, open an issue and say where you got stuck.

## What it covers

Agents that take a decision you can check: classify, route, extract a field, choose whether to act.
It does not cover, as it is, multi-step agents with tools or free-text output. For agents that work in steps it adds one view, the transition matrix (`transitions`), and for automated judges a check against human labels (`judge`).

## Install

Python 3.10 or later. The core has no dependencies. Two tools (`baseline`, `curve`) need scikit-learn.

```bash
pip install measure-before-you-train              # the core, no dependencies
pip install "measure-before-you-train[sklearn]"   # with scikit-learn, for baseline and curve
mbyt --version
```

`pip install mbyt` installs the same package (it is an alias). Every command can be run as `mbyt <tool>` or as `python -m mbyt <tool>`: the two are the same, and the examples below use the second form, as the field guide does.

From source, to run the bundled examples and the tests:

```bash
git clone https://github.com/federicolucca/measure-before-you-train
cd measure-before-you-train
pip install -e ".[sklearn]"
python -m pytest                          # a few seconds (python -m unittest discover tests also works)
```

**Use the examples:** they need a checkout, because `examples/` is in the repository, not in the package. Run them from the root of the clone: `git clone https://github.com/federicolucca/measure-before-you-train && cd measure-before-you-train && pip install -e .`, then `python examples/<name>/build_example.py` and the commands in each example's README.

## Use it in one page

| Day | Step | What you do | File you end up with |
|---|---|---|---|
| 1 | 1. Pick one task | Write the task in one sentence, the classes, and when a case "matters" | `labelling_rules.md` (from `templates/`) |
| 1 | 2. Write what you expect | Fill in the expectations, then `python -m mbyt lock expectations.json` and commit | `expectations.json` + `.lock` |
| 2 | 3. Draw the sample | `python -m mbyt sample production_log.csv -n 150 -o to_label.csv` | `to_label.csv`, frozen |
| 2-3 | 4. Label by hand | Fill in `label` and `matters`. Hide the `pred.*` columns while you do it | `labels.csv` |
| 4 | 5. The dumb competitor | `python -m mbyt measure labels.csv --expect expectations.json -o results.json --page result_page.md` | `results.json` |
| 5 | 6. The mistakes that cost | Read every missed case listed in the result page | notes, one line per case |
| 5 | 7. Decide | Read the decision, fill in the limits | `result_page.md` |
| 6-7 | 8. Re-measure on change | New predictions on the same sheet, then `python -m mbyt compare old.json new.json` | a second `results.json` |

## The toolbox

Every tool reads the same label sheet and is run as `mbyt <tool>` (or `python -m mbyt <tool>`).

| Tool | Question it answers | Needs |
|---|---|---|
| `margin` | How precise can a sample of n cases be? | nothing |
| `sample` | Which cases do I label? Random, or with a floor per answer and weights | a production log |
| `lock` | What did I expect, and when did I write it? | an expectations file |
| `dumb` | What do competitors that never read the input score? Most common label, random label, and "the last right answer for the same sender" | labels |
| `baseline` | What does the cheapest serious competitor score? TF-IDF + logistic regression, every answer given out of fold | labels, `text`, scikit-learn |
| `measure` | Does the agent beat the floor, how many costly cases did it miss, ship or not? | labels, `pred.*` |
| `threshold` | When should it act? A threshold chosen for a written cost and judged on cases it did not see | `matters`, `score.*` |
| `calibration` | Does the confidence say anything about being right? | `conf.*` |
| `stability` | Same question twice, same answer? Or k runs of the same system (`--runs`): spread, right every time, right at least once | `repeat.*`, or one `pred.*` per run |
| `agree` | Do two or three annotators give the same labels, and where do they differ? | one file per annotator |
| `curve` | How many labels are enough? | labels, `text`, scikit-learn |
| `compare` | Did the change help, on the same cases? | two result files |
| `passall` | What share of documents (or conversations) pass every check, and which check fails them? | `thread`, `field`, `pred.*` |
| `judge` | Can I trust an automated judge? TPR and TNR on held-out cases, and the failure rate it reports, corrected | human `label`, `pred.<judge>` |
| `transitions` | In an agent that works in steps, where does the first failure appear? | `last_ok`, `first_fail` |

Competitors are added to the sheet as ordinary columns, so `measure` treats them like any other system:

```bash
python -m mbyt dumb labels.csv --key sender -o with_dumb.csv
python -m mbyt baseline with_dumb.csv -o with_baselines.csv     # needs scikit-learn
python -m mbyt measure with_baselines.csv --expect expectations.json
```

For CI and scripts, `measure --format json` prints the results JSON (the same as `-o results.json`) and `--format markdown` prints the one-page result (the same as `--page`) to standard output:

```bash
mbyt measure labels.csv --expect expectations.json --format json > results.json
```

## From Python

```python
import mbyt

result = mbyt.measure("labels.csv", expect="expectations.json")
result.decision.code                  # "ship", "fix", "not_shown", "worse" or "undecided"
result.decision.outcome               # the text printed by the command line
result.systems["agent"].accuracy, result.systems["agent"].ci95
result.baseline.accuracy              # the dumb competitor
print(result.to_markdown())           # the one-page result, identical to --page
result.to_json()                      # identical to -o results.json
```

`measure` takes a path (CSV, JSON or JSON Lines), a list of dicts, or a data frame: anything with `.to_dict("records")` (pandas) or `.to_dicts()` (polars). The kit never imports pandas or polars. Also available: `mbyt.load_sheet`, `mbyt.compare(old, new)`, `mbyt.judge_check(data, system=...)`, `mbyt.dumb(data, key=...)`, `mbyt.baseline(data)` (needs scikit-learn), `mbyt.lock(path)` and `mbyt.SheetError`. The names in `mbyt.__all__` are the public API; the modules inside the package are private and may change.

## Use it as a CI gate

The repository is also a GitHub Action. On every pull request it measures your labelled sample, writes the one-page result to the job summary, posts one comment on the pull request (updated in place on every push) and fails the check by the rule you choose.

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

`fail-on` is a comma list: `worse` (the default: the whole interval of the difference from the competitor is below zero), `not-shown` (not shown to beat it; includes worse), `costly-miss-limit` (more costly misses than `max_missed_costly`, or than the `costly-miss-limit` input; the check fails when either is unknown) and `undecided` (the decision is UNDECIDED, or there is no expectations file). `none` never fails. Setting `costly-miss-limit` in the workflow is printed on the page and in the comment: it was not written before looking.

Other inputs: `systems` (which `pred.*` columns to report), `system` (the one judged when there are no expectations), `vs` (a system on the sheet as the competitor), `adapter` (`promptfoo`, `inspect`, `deepeval`, `ragas`, `jsonl`: converts the tool's output with `mbyt convert` first), `comment`, `report` (an HTML report uploaded as a workflow artifact, when the installed kit has `mbyt report`), `card` (a PNG card added to the artifact and linked from the comment), `artifact-name`, `output-dir`, `python-version` (3.12), `mbyt-version` (default: the action's own; a release tag installs that version from PyPI, `@v0` or a branch installs the action's own checkout). Outputs: `decision` (`ship`, `fix`, `not_shown`, `worse`, `undecided`, or `none`), `decision-text`, `system`, `accuracy`, `interval` (`low,high`), `diff`, `diff-interval`, `costly-misses`, `cases-that-matter`, `passed`, `result-json`, `result-page`, `report-html`, `artifact-url`.

On pull requests from forks the token cannot write, so the comment is skipped; the summary and the check still work. The comment uses only the workflow's `GITHUB_TOKEN`. A complete workflow on the bundled example, where round 2 passes and round 1 fails with `fail-on: not-shown`: [`examples/ci/mbyt-gate.yml`](examples/ci/mbyt-gate.yml). `@v0` moves with every 0.x release; pin a release tag (`@v0.14.0`) or a commit to stay put.

## The label sheet

One CSV, one row per case (JSON or JSON Lines with the same columns also work).

| Column | Required | Meaning |
|---|---|---|
| `id` | yes | Unique id of the case |
| `label` | yes | The right answer, decided by a person |
| `pred.<system>` | yes, at least one | What that system answered. One column per system you compare |
| `thread` | recommended | Group of near-duplicates (thread, customer, document). Intervals are computed by resampling whole groups |
| `matters` | recommended | 1 if a mistake on this case costs something you can name, else 0 |
| `acted.<system>` | optional | 1 if the system acted on the case (escalated, drafted, flagged). Without it, a costly miss is a wrong answer on a case that matters |
| `weight` | optional | Written by `sample --stratify`; undoes the oversampling of rare classes |
| `score.<system>` | optional | A number from 0 to 1: how strongly the system wants to act. Used by `threshold` |
| `conf.<system>` | optional | A number from 0 to 1: how sure the system says it is of its answer. Used by `calibration` |
| `repeat.<system>` | optional | The answer to the same case asked a second time. Used by `stability` |
| `text` | optional | What the agent saw. Used by `baseline` and `curve` |
| anything else | optional | Kept, ignored |

## The decision

| Beats the dumb competitor? | Costly misses within the limit written in advance? | Outcome | `decision.code` |
|---|---|---|---|
| No: the 95% interval of the difference includes zero | not looked at | **not shown** | `not_shown` |
| No: the whole interval is below zero | not looked at | **worse** | `worse` |
| Yes | No | **FIX AND RE-MEASURE** | `fix` |
| Yes | Yes | **SHIP, AND RE-MEASURE ON CHANGE** | `ship` |
| Yes | No limit was written, or no `matters` column | **UNDECIDED** | `undecided` |

The outcome is the text printed for people. `decision.code` (in `results.json` and in the Python API) is the stable value to test in scripts.

## The example

`examples/tickets/` is a complete run on **synthetic** support tickets: generated from templates, with a keyword "agent" and the generator's ground truth standing in for hand labels. It shows the mechanics and lets you reproduce every example number in the field guide. It says nothing about any real system.

```bash
python examples/tickets/build_example.py
python -m mbyt measure examples/tickets/labels.csv --expect examples/tickets/expectations.json
python -m mbyt measure examples/tickets/labels_round2.csv --expect examples/tickets/expectations_round2.json
```

`labels_tools.csv` adds a made-up "model" with a confidence, a score and a second answer, to try the other tools:

```bash
python -m mbyt threshold examples/tickets/labels_tools.csv --system model
python -m mbyt calibration examples/tickets/labels_tools.csv --system model
python -m mbyt stability examples/tickets/labels_tools.csv --system model
python -m mbyt agree examples/tickets/labels_round2.csv examples/tickets/second_annotator.csv
python -m mbyt curve examples/tickets/labels_tools.csv --sizes 10 25 50 100
```

To hand the result to people who will not read the JSON, `report` writes one self-contained HTML page (offline, no script); `--pdf` and a PNG `--card` need `pip install "measure-before-you-train[report]"`:

```bash
python -m mbyt measure examples/tickets/labels_round2.csv --expect examples/tickets/expectations_round2.json -o round2.json
python -m mbyt report round2.json --sheet examples/tickets/labels_round2.csv --expect examples/tickets/expectations_round2.json -o report.html
```

Round 1 ends in `not shown`: the keyword rules score 56.6% against 54.1% for always answering `how_to`, and the interval of the difference includes zero. Round 2 judges a corrected set of rules on 150 fresh cases and ends in ship. Because the tickets come from a small set of templates, round 2 is easier than fresh production data would be.

### More examples

- `examples/routing/`: five queues, 200 labelled tickets, an urgent-billing cost, and a result that is **negative by design**: the made-up agent does not beat always answering the most common queue. Step-by-step commands in its README.
- `examples/extraction/`: invoice fields, one row per document x field, 50 documents. The competitor is a regular expression per field, and the result is read **per field** with `measure --vs firstmatch --by field`: better on some fields, not shown or worse on others.

- `examples/judge/`: a made-up judge checked on 200 labelled replies, then used on 1,000 replies without labels; the rate it reports is corrected with its test TPR and TNR.
- `examples/workflow/`: an order-support agent that works in steps, 200 cases with the first failure recorded, read as a transition matrix.

All are synthetic and deterministic (`python examples/<name>/build_example.py` rewrites the files).

### Per-field and rule competitors

```bash
python -m mbyt measure labels.csv --by field                       # accuracy + interval inside each value of a column
python -m mbyt measure labels.csv --vs firstmatch --by field       # compare with a system on the sheet instead of "always the most common label"
```

When the answer is a value (an amount, a date) and not a class, "always the most common label" is not a competitor; `--vs` uses a rule you wrote as the dumb competitor. Without `--vs` nothing changes.

```bash
python -m mbyt passall labels.csv --vs firstmatch                  # a document passes only if every field is right
python -m mbyt passall labels.csv --vs firstmatch --blocking total,vat_id   # only the checks that block a release
```

### Checking a judge, and agents that work in steps

```bash
python -m mbyt judge examples/judge/labels.csv --system judge --apply examples/judge/production.csv
python -m mbyt transitions examples/workflow/cases.csv \
    --states parse_request,choose_tool,find_order,read_policy,cancel_order,issue_refund,reply
```

`judge` splits the labelled cases by group into a development part and a test part, prints the true positive rate (failures caught) and the true negative rate (good cases let through) of each, and with `--apply` corrects the failure rate the judge reports on unlabelled cases: (observed + TNR − 1) ÷ (TPR + TNR − 1), after Rogan and Gladen (1978), with an interval that resamples both sets. `transitions` counts, for every failed case, the last state that succeeded against the state where the first error appeared.

## Worksheets

Ten one-page printable sheets in `worksheets/` (A4 PDF). Eight follow the steps of the week: task sentence, expectations file, labelling rules, hard-cases log, dumb-competitor sheet, reading the costly errors, one-page result, re-measurement log; they are Appendix A of the field guide. Two are only in the kit: A9, transition matrix, and A10, checking a judge.

## What the numbers are

- Accuracy, the difference from the dumb competitor and the rate of costly misses come with 95% intervals from a bootstrap that resamples whole groups (2,000 resamples, fixed seed, so the same sheet gives the same result).
- The dumb competitor always answers the most common class in your labelled sample, unless you name one with `--vs`.
- `margin` uses the Wilson score interval.
- `threshold` chooses the threshold on four fifths of the groups and judges it on the fifth left out, in turn; a tie goes to the more cautious threshold.
- `baseline` never splits a group between training and test, and every answer comes from a model that did not see that case.
- `agree` reports Cohen's kappa for each pair and Fleiss' kappa for three or more annotators, with bootstrap intervals.
- `passall` resamples groups too; its competitor is the one named with `--vs`.
- `judge` uses Wilson intervals for TPR and TNR and a bootstrap over groups for the corrected rate; it warns when TPR + TNR − 1 is below 0.2.
- Nothing is sent anywhere. The kit reads CSV and JSON files on your machine.

## Where the tools come from

The statistics and several tools are generalised from [foyer-measure](https://github.com/federicolucca/foyer-measure), the harness behind the first paper, where they were tied to one inbox. The idea of lining an agent up against competitors that cost nothing also runs through [hexfolk](https://github.com/federicolucca/hexfolk), where language models play against a random player and a greedy one.

## Read more

- Listed in [Awesome AI Eval](https://github.com/Vvkmnn/awesome-ai-eval) (Tools → Frameworks).
- Field guide: the protocol with a worked case, on Kindle and in paperback, with a free starter kit at [fedeaidev.com/measure-before-you-train](https://www.fedeaidev.com/measure-before-you-train).
- Newsletter, every two weeks: [measurebeforeyoutrain.substack.com](https://measurebeforeyoutrain.substack.com)
- The papers behind it: *Measure Before You Train* ([arXiv:2610.32955](https://arxiv.org/abs/2610.32955)), *Train After You Measure* ([arXiv:2611.21393](https://arxiv.org/abs/2611.21393)), *Legal Is Not Good* ([arXiv:2611.28713](https://arxiv.org/abs/2611.28713)).
- Want it run on your agent? The audit is free: one agent, one sample, one page of result. [fedeaidev.com](https://www.fedeaidev.com)

## Development

```bash
pip install -e ".[sklearn]" --group dev   # pytest, pytest-cov, ruff, mypy (pip 25.1 or later for --group)
python -m pytest --cov
ruff check . && ruff format --check .
mypy                                       # strict, on src/mbyt
```

CI (`.github/workflows/ci.yml`) runs ruff, mypy and the tests on Python 3.10 to 3.13 on Ubuntu and on 3.13 on macOS and Windows, each with and without scikit-learn, and builds and installs both distributions. The coverage badge uses no coverage service: on every push to `main`, CI writes the coverage of the Ubuntu 3.13 job as a small JSON file to the `badges` branch, and shields.io draws the badge from it. Pull requests never write to that branch.

Releases (`.github/workflows/release.yml`) run on a version tag `vX.Y.Z`: they check that the tag, `src/mbyt/__init__.py` and `alias/mbyt/pyproject.toml` carry the same version, build both distributions (`measure-before-you-train` and its alias `mbyt`), publish them to TestPyPI and then to PyPI with Trusted Publishing. No token is stored anywhere. Versions follow [semantic versioning](https://github.com/federicolucca/measure-before-you-train/blob/main/CHANGELOG.md).

## Licence

MIT. See [`LICENSE`](https://github.com/federicolucca/measure-before-you-train/blob/main/LICENSE).

Federico Lucca, independent researcher, Trento.

Want a second pair of eyes on your agent's results? Book the free 30-minute call: https://www.fedeaidev.com/work-with-me?utm_source=github&utm_medium=readme&utm_campaign=kit
