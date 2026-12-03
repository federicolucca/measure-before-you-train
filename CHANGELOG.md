# Changelog

## Unreleased

- `worksheets/06-costly-errors.pdf` and `07-one-page-result.pdf`: cost per 100 cases next to cost per correct decision, as in the first edition of the field guide.

## 0.11.0

- `worksheets/`: the eight one-page worksheets of the field guide (task sentence, expectations file, labelling rules, hard-cases log, dumb-competitor sheet, reading the costly errors, one-page result, re-measurement log), printable A4 PDFs generated from the book's source.

Protocol version stays 0.9.

- **Wording of the decision.** `measure` no longer prints `STOP`. When the agent is not shown to beat the dumb competitor the outcome is `not shown`; when the whole interval of the difference is below zero it is `worse` (the book's vocabulary: better / not shown / worse). The other outcomes are unchanged. If you parse `decision.outcome` in `results.json`, update the string.
- **`measure --by COLUMN`.** Prints accuracy and 95% interval of every system, and of the dumb competitor, inside each value of a column (for example `field`). Intervals resample whole groups, as before. Added to the JSON as `by_<column>`.
- **`measure --vs SYSTEM`.** Uses a system on the sheet (a rule you wrote) as the dumb competitor instead of "always the most common label". For tasks where the answer is a value. Default behaviour is unchanged.
- **`examples/routing/`**: five-queue support routing, 200 labelled tickets, an urgent-billing cost matrix, negative result by design. README with the command sequence.
- **`examples/extraction/`**: invoice field extraction, one row per document x field, regular-expression competitor, a result that differs by field.
- Long class lists in `measure` output are cut to the eight most common.

## 0.10.0

Toolbox: `dumb`, `baseline`, `threshold`, `calibration`, `stability`, `agree`, `curve`.

## 0.9.0

First public kit: `sample`, `lock`, `measure`, `compare`, `kappa`, `margin`.
