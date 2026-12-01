# Measure Before You Train

A one-week protocol, and the small kit that runs it, to evaluate an AI agent on your own data.

At the end of the week you have one page that answers four questions:

1. Does the agent beat a competitor that reads nothing?
2. How many of the mistakes that cost did it make?
3. What did you expect, written down before you looked?
4. Ship, fix, or stop?

This repository is the kit. The protocol is described step by step, with a worked case, in the field guide *Measure Before You Train: a one-week field guide to evaluating an AI agent on your own data* (coming soon on [fedeaidev.com](https://www.fedeaidev.com)).

**Status: protocol v0.9.** It has been run end to end on one real case (a personal email agent, [arXiv:2610.32955](https://arxiv.org/abs/2610.32955)). It becomes 1.0 after people other than the author have run it on their own agents. If you do, open an issue and say where you got stuck.

## What it covers

Agents that take a decision you can check: classify, route, extract a field, choose whether to act.
It does not cover, as it is, multi-step agents with tools or free-text output.

## Use it in one page

Python 3.10 or later. No dependencies.

```bash
git clone https://github.com/federicolucca/measure-before-you-train
cd measure-before-you-train
python -m unittest discover tests        # 15 tests, a second or so
```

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

Other commands: `python -m mbyt margin` (how precise a sample of n cases can be), `python -m mbyt kappa a.csv b.csv` (agreement between two annotators).

## The label sheet

One CSV, one row per case.

| Column | Required | Meaning |
|---|---|---|
| `id` | yes | Unique id of the case |
| `label` | yes | The right answer, decided by a person |
| `pred.<system>` | yes, at least one | What that system answered. One column per system you compare |
| `thread` | recommended | Group of near-duplicates (thread, customer, document). Intervals are computed by resampling whole groups |
| `matters` | recommended | 1 if a mistake on this case costs something you can name, else 0 |
| `acted.<system>` | optional | 1 if the system acted on the case (escalated, drafted, flagged). Without it, a costly miss is a wrong answer on a case that matters |
| `weight` | optional | Written by `sample --stratify`; undoes the oversampling of rare classes |
| anything else | optional | Kept, ignored |

## The decision

| Beats the dumb competitor? | Costly misses within the limit written in advance? | Outcome |
|---|---|---|
| No (the 95% interval of the difference includes zero) | not looked at | **STOP** |
| Yes | No | **FIX AND RE-MEASURE** |
| Yes | Yes | **SHIP, AND RE-MEASURE ON CHANGE** |
| Yes | No limit was written, or no `matters` column | **UNDECIDED** |

## The example

`examples/tickets/` is a complete run on **synthetic** support tickets: generated from templates, with a keyword "agent" and the generator's ground truth standing in for hand labels. It shows the mechanics and lets you reproduce every example number in the field guide. It says nothing about any real system.

```bash
python examples/tickets/build_example.py
python -m mbyt measure examples/tickets/labels.csv --expect examples/tickets/expectations.json
python -m mbyt measure examples/tickets/labels_round2.csv --expect examples/tickets/expectations_round2.json
```

Round 1 ends in STOP: the keyword rules score 56.6% against 54.1% for always answering `how_to`, and the interval of the difference includes zero. Round 2 judges a corrected set of rules on 150 fresh cases and ends in SHIP. Because the tickets come from a small set of templates, round 2 is easier than fresh production data would be.

## What the numbers are

- Accuracy, the difference from the dumb competitor and the rate of costly misses come with 95% intervals from a bootstrap that resamples whole groups (2,000 resamples, fixed seed, so the same sheet gives the same result).
- The dumb competitor always answers the most common class in your labelled sample.
- `margin` uses the Wilson score interval.
- Nothing is sent anywhere. The kit reads CSV and JSON files on your machine.

## Read more

- Field guide: the protocol with a worked case, coming soon on [fedeaidev.com](https://www.fedeaidev.com).
- Newsletter, every two weeks: [measurebeforeyoutrain.substack.com](https://measurebeforeyoutrain.substack.com)
- The papers behind it: *Measure Before You Train* ([arXiv:2610.32955](https://arxiv.org/abs/2610.32955)), *Train After You Measure* ([arXiv:2611.21393](https://arxiv.org/abs/2611.21393)), *Legal Is Not Good* ([arXiv:2611.28713](https://arxiv.org/abs/2611.28713)).
- Want it run on your agent? The audit is free: one agent, one sample, one page of result. [fedeaidev.com](https://www.fedeaidev.com)

## Licence

MIT. See [`LICENSE`](LICENSE).

Federico Lucca, independent researcher, Trento.
