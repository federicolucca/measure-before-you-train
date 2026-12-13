# Report

`mbyt report` turns `results.json` (from [`measure`](cli/measure.md)) into one self-contained HTML page for people who will not read the JSON: inline CSS and SVG, no script, no request, works offline.

```bash
mbyt measure examples/tickets/labels_round2.csv --expect examples/tickets/expectations_round2.json -o round2.json
mbyt report round2.json --sheet examples/tickets/labels_round2.csv \
    --expect examples/tickets/expectations_round2.json -o report.html
```

## What is on the page

- the decision banner with its reason;
- accuracy with 95% intervals against the do-nothing competitor, and the difference;
- costly misses against the limit written in advance;
- the expectations, confirmed or refuted;
- a confusion matrix per system, when `--sheet labels.csv` is given (the page says when it is absent);
- sections for threshold, calibration, stability, learning curve, judge, transitions, pass-all and a before/after comparison, when their JSON is passed with `--with`;
- with `--expect`, the task name and the hash of the locked expectations in the footer.

Every number on the page is read from the input files. The page and the card use only the colours of the mbyt brand kit, the official mark inlined, and system font stacks (no web font, no request).

## PDF and result card

| Output | Flag | Needs |
|---|---|---|
| HTML | `-o report.html` | nothing |
| PDF | `--pdf [file] [--paper a4\|letter]` | `pip install "measure-before-you-train[report]"` (WeasyPrint) |
| Card, 1200x630 PNG | `--card card.png` | `[report]` extra (CairoSVG) |
| Card as SVG | `--card card.svg` | nothing |

The card follows the kit's result-card template: bars proportional to the accuracies, a dashed line at the baseline, the decision on an ink pill, and only fields from the run. Judge agreement appears on the card only when judge data is passed with `--with`.

## Adding the other views

`--with` takes the JSON of `threshold` (`--json`), `calibration` (`-o`/`--json`), `stability` (`-o`/`--json`), `transitions` (`--json`), `curve`, `judge`, `passall`, or an earlier `results.json` for a before/after. Check each command's page for the exact flag.

```bash
mbyt threshold labels_tools.csv --system model --json threshold.json
mbyt report results.json --with threshold.json -o report.html
```

The exact flags are in the generated [`report` reference](cli/report.md).

## In CI

The [GitHub Action](github-action.md) renders the report and uploads it as a workflow artifact (`report: true`, the default, when the installed kit has `mbyt report`); `card: true` adds the PNG card and links it in the pull request comment.
