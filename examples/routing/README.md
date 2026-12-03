# Example: routing support tickets (chapter 10)

**Everything here is synthetic.** The tickets are generated from templates, the "labels" are the generator's ground truth, and the "agent" is a made-up router: right on about half of the tickets, leaning towards `technical` when it is wrong, with a confidence that says nothing about whether it is right.

**This example is designed to end in a negative result.** The agent is built so that it does **not** beat a competitor that reads nothing (always answer `billing`, 47% of the tickets). Use it to see what "not shown" looks like on a page, not to learn anything about real routers.

Caveat for the competitors: the tickets come from a small set of templates, so the TF-IDF competitor in step 7 memorises them and reaches a level no real ticket stream would allow. Read it as "a cheap model that looks at the text is far above the agent here", not as a number to expect.

## Task

Route a ticket to one of five queues (`billing`, `technical`, `account`, `shipping`, `other`) and escalate the **urgent billing** tickets (double charge, charge after cancellation, payment never authorised). Those are the cases with `matters = 1` (33 of the 200).

## Files

| File | What it is |
|---|---|
| `build_example.py` | Regenerates everything below (fixed seed, standard library only) |
| `production_log.csv` | 893 tickets in 720 threads, with the agent's answers. No labels |
| `labels.csv` | The 200 tickets drawn from the log (step 2), labelled |
| `second_annotator.csv` | A second person's labels on 80 of them (step 4) |
| `expectations.json`, `.lock` | What was expected, written before measuring (step 3) |
| `labelling_rules.md` | The rules the labels follow |
| `cost_matrix.csv` | What each kind of wrong routing costs. `matters` is its most expensive row |

The agent columns in the log: `pred.agent` (queue), `acted.agent` (escalated: 1/0), `score.agent` (how much it wants to escalate), `conf.agent` (its stated confidence), `repeat.agent` (the answer when asked a second time).

## Regenerate

```bash
python examples/routing/build_example.py
```

## The command sequence

Run from the repository root. Steps are numbered as in the field guide. The output of one full run is in `RUN_OUTPUT_0.11.0.md` at the root of the repository.

```bash
# 1. How precise can 200 cases be?
python -m mbyt margin 50 100 200 400

# 2. Draw the sample (the same 200 cases as labels.csv; you would now label them by hand)
python -m mbyt sample examples/routing/production_log.csv -n 200 --seed 7 -o examples/routing/to_label.csv

# 3. Lock the expectations before any result, and commit both files
python -m mbyt lock examples/routing/expectations.json

# 4. Labelling: do two people agree?
python -m mbyt agree examples/routing/labels.csv examples/routing/second_annotator.csv --disagreements examples/routing/disagreements.csv

# 5. Measure against always answering the most common queue
python -m mbyt measure examples/routing/labels.csv --expect examples/routing/expectations.json \
    -o examples/routing/results.json --page examples/routing/result_page.md

# 6. More competitors that read nothing (random, and "the last right answer for the same channel")
python -m mbyt dumb examples/routing/labels.csv --key channel -o examples/routing/with_dumb.csv
python -m mbyt measure examples/routing/with_dumb.csv --expect examples/routing/expectations.json

# 7. A competitor that reads the text and learns from your labels (needs scikit-learn)
python -m mbyt baseline examples/routing/with_dumb.csv -o examples/routing/with_baselines.csv
python -m mbyt measure examples/routing/with_baselines.csv --expect examples/routing/expectations.json \
    -o examples/routing/results_with_competitors.json

# 8. Compare the two results; choose when to act for the written cost; confidence; repeats; how many labels
python -m mbyt compare examples/routing/results.json examples/routing/results_with_competitors.json
python -m mbyt threshold examples/routing/labels.csv --system agent --cost-miss 20 --cost-alarm 1
python -m mbyt calibration examples/routing/labels.csv --system agent
python -m mbyt stability examples/routing/labels.csv --system agent
python -m mbyt curve examples/routing/labels.csv --sizes 25 50 100 150
```

`--cost-miss 20 --cost-alarm 1` is the cost matrix in its two-number form: an urgent billing ticket that is not escalated costs 20, an escalation of a ticket that did not need it costs 1.

Step 3 writes a new lock time every time you run it; the committed `.lock` is the one from the recorded run.

## What to expect

The agent scores 51.0% against 47.0% for always answering `billing`; the interval of the difference includes zero, so the decision is **not shown**, and the three expectations are refuted. It also misses most of the urgent billing tickets. The outcome is read in this order: first against the competitor, only then the costly mistakes.
