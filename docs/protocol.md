# Protocol

**Protocol v0.9.** The protocol version is separate from the kit version (the kit follows [semantic versioning](changelog.md)). It becomes 1.0 after people other than the author have run it on their own agents.

A one-week protocol, and a toolbox that runs it, to evaluate an AI agent on your own data. It starts from the competitor nobody bothers to run: the one that does not read the input. The full protocol, with a worked case, is in the field guide *Measure Before You Train* ([fedeaidev.com/measure-before-you-train](https://www.fedeaidev.com/measure-before-you-train); free starter kit there, with the printable worksheets).

At the end of the week you have one page that answers four questions:

1. Does the agent beat a competitor that reads nothing?
2. How many of the mistakes that cost did it make?
3. What did you expect, written down before you looked?
4. Ship, fix, or stop?

## The week

| Day | Step | What you do | File you end up with |
|---|---|---|---|
| 1 | 1. Pick one task | Write the task in one sentence, the classes, and when a case "matters" | `labelling_rules.md` (from `templates/`) |
| 1 | 2. Write what you expect | Fill in the expectations, then [`lock`](cli/lock.md) and commit | `expectations.json` + `.lock` |
| 2 | 3. Draw the sample | [`sample`](cli/sample.md) | `to_label.csv`, frozen |
| 2-3 | 4. Label by hand | Fill in `label` and `matters`. Hide the `pred.*` columns while you do it | `labels.csv` |
| 4 | 5. The dumb competitor | [`measure`](cli/measure.md) with `--expect`, `-o`, `--page` | `results.json` |
| 5 | 6. The mistakes that cost | Read every missed case listed in the result page | notes, one line per case |
| 5 | 7. Decide | Read the decision, fill in the limits | `result_page.md` |
| 6-7 | 8. Re-measure on change | New predictions on the same sheet, then [`compare`](cli/compare.md) | a second `results.json` |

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

Competitors are added to the sheet as ordinary columns, so `measure` treats them like any other system:

```bash
mbyt dumb labels.csv --key sender -o with_dumb.csv
mbyt baseline with_dumb.csv -o with_baselines.csv     # needs scikit-learn
mbyt measure with_baselines.csv --expect expectations.json
```

## The decision

| Beats the dumb competitor? | Costly misses within the limit written in advance? | Outcome | `decision.code` |
|---|---|---|---|
| No: the 95% interval of the difference includes zero | not looked at | **not shown** | `not_shown` |
| No: the whole interval is below zero | not looked at | **worse** | `worse` |
| Yes | No | **FIX AND RE-MEASURE** | `fix` |
| Yes | Yes | **SHIP, AND RE-MEASURE ON CHANGE** | `ship` |
| Yes | No limit was written, or no `matters` column | **UNDECIDED** | `undecided` |

The outcome is the text printed for people. `decision.code` (in `results.json` and in the Python API) is the stable value to test in scripts.

## What the numbers are

- Accuracy, the difference from the dumb competitor and the rate of costly misses come with 95% intervals from a bootstrap that resamples whole groups (2,000 resamples, fixed seed, so the same sheet gives the same result).
- The dumb competitor always answers the most common class in your labelled sample, unless you name one with `--vs`. When the answer is a value (an amount, a date) and not a class, use a rule you wrote as the competitor.
- `margin` uses the Wilson score interval.
- `threshold` chooses the threshold on four fifths of the groups and judges it on the fifth left out, in turn; a tie goes to the more cautious threshold.
- `baseline` never splits a group between training and test, and every answer comes from a model that did not see that case.
- `agree` reports Cohen's kappa for each pair and Fleiss' kappa for three or more annotators, with bootstrap intervals.
- `passall` resamples groups too; its competitor is the one named with `--vs`.
- `judge` uses Wilson intervals for TPR and TNR and a bootstrap over groups for the corrected rate, `(observed + TNR - 1) / (TPR + TNR - 1)` after Rogan and Gladen (1978); it warns when TPR + TNR - 1 is below 0.2.
- Nothing is sent anywhere. The kit reads CSV and JSON files on your machine.

## Pre-registration

[`lock`](cli/lock.md) writes `expectations.json.lock` next to the expectations file: a hash and a time stamp. `measure --expect` checks it and the page says either "locked at ..., unchanged since the lock" or that the expectations were not pre-registered. Commit both files before you open the results: the commit is your proof of the date. A costly-miss limit set outside the file (for example by the GitHub Action input `costly-miss-limit`) is printed on the page as not pre-registered.

## Worksheets

Ten one-page printable sheets in `worksheets/` of the repository (A4 PDF). Eight follow the steps of the week and are Appendix A of the field guide; two are only in the kit: A9, transition matrix, and A10, checking a judge.
