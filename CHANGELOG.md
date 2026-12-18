# Changelog

## Versioning

From 0.13.0 the kit follows [semantic versioning](https://semver.org/). The public surface is the command line (commands, flags, printed text and the keys of the JSON files it writes) and the Python names listed in `mbyt.__all__`; everything else inside the package is private. Before 1.0 a minor version (0.x.0) may change the public surface, and when it does the change is listed here under **Breaking**; a patch version (0.x.y) never does. Version 1.0 comes with protocol 1.0. The protocol version (0.9) is separate from the kit version.

## Unreleased

- A sheet with no `pred.<system>` column now names the columns that were found and gives `pred.agent` as the expected shape, so a typo such as `prediction` is easy to spot.

## 0.15.2

No code change; the package behaves as 0.15.1.

- Docs: the README ends with a link to the free 30-minute call (UTM-tagged).

## 0.15.1

No code change; protocol 0.9, same output.

- **`mbyt-mcp` on PyPI**: the MCP server under its own name. `uvx mbyt-mcp` starts it; `pip install mbyt-mcp` is the same as `pip install "measure-before-you-train[mcp]"`.
- **Official MCP registry**: `io.github.federicolucca/mbyt-mcp` (`examples/mcp/server.json`), published by the Release workflow after PyPI, with GitHub OIDC.

## 0.15.0

Protocol version stays 0.9. No command changes its output.

- **`mbyt.grouped_bootstrap(groups, statistics, n_boot=2000, seed=0)`** is public: the kit's own 95% interval method (a percentile bootstrap that resamples whole groups) for any statistic of your rows, for example a win rate with games grouped by seed. Same seed, same intervals.
- `mbyt report --card`: a long title wraps onto two lines at 24 px instead of being cut ("…cannot wai…"); past two lines the second ends in an ellipsis.
- The Release workflow runs only on version tags (`v*.*.*`); the moving Action tag `v0` no longer starts it.

## 0.14.0

Protocol version stays 0.9. No command changes its output.

- **`mbyt report results.json -o report.html`.** One self-contained HTML page (inline CSS and SVG, no script, no request, works offline): the decision banner with its reason, accuracy with 95% intervals against the do-nothing competitor, the difference, costly misses against the limit written in advance, the expectations, and a confusion matrix per system (`--sheet labels.csv`; the page says when it is absent). Sections for threshold, calibration, stability, learning curve, judge, transitions, pass-all and a before/after comparison appear when their JSON is passed with `--with`. `--expect` adds the task name and the hash of the locked expectations to the footer. Every number on the page is read from the input files.
- `--pdf [--paper a4|letter]` and `--card card.png` (a 1200x630 result card) need the new extra `pip install "measure-before-you-train[report]"` (WeasyPrint, CairoSVG); `--card card.svg` needs nothing. `[all]` includes it.
- The page and the card follow the mbyt brand kit: its seven colours only (WCAG AA for all text, readable in grayscale), the official mark inlined, system font stacks (no web font, no request). The card follows the kit's result-card template: bars proportional to the accuracies, a dashed line at the baseline, the decision on an ink pill, and only fields from the run. Judge agreement appears on the card only when judge data is passed with `--with`.
- `threshold --json` (with the missed cases and false alarms at every threshold), `calibration -o/--json`, `stability -o/--json` and `transitions --json` write their result as JSON, for `report --with`.
- **GitHub Action "MBYT Eval Gate".** `uses: federicolucca/measure-before-you-train@v0` (composite action, `action.yml` at the repository root). Installs the kit at the action's own version, runs `measure`, sets outputs (`decision`, `decision-text`, `accuracy`, `interval`, `diff`, `diff-interval`, `costly-misses`, `cases-that-matter`, `passed`, `result-json`, `result-page` and more), writes the one-page result to the job summary, posts one pull request comment updated in place (skipped on forks without write permission), and fails per `fail-on`: `worse` (default), `not-shown`, `costly-miss-limit`, `undecided`. A `costly-miss-limit` set in the workflow is printed on the page as not pre-registered. `adapter` runs `mbyt convert` first; `report` and `card` attach `mbyt report` output as a workflow artifact when the installed kit has that command. Only the workflow's `GITHUB_TOKEN` and official `actions/*` actions are used.
- `examples/ci/mbyt-gate.yml`: a ready workflow on the tickets example (round 2 passes; round 1 fails with `fail-on: not-shown`). This repository tests the action on both rounds in `.github/workflows/action-selftest.yml`.
- **`mbyt convert <tool> IN -o labels.csv`** and `mbyt.from_promptfoo`, `from_inspect`, `from_deepeval`, `from_ragas`, `from_openai_evals`, `from_jsonl`: turn the results of promptfoo (0.128), Inspect AI `.json` logs (0.3.297), DeepEval (4.3.7), Ragas (0.4.4), OpenAI evals record logs and plain JSON Lines into a label sheet, so `measure` adds the do-nothing competitor, grouped intervals and costly misses. Standard library only; the tools are never imported. promptfoo assertions marked with a configurable key (default `critical`) or named with `--critical` count as costly misses. Examples in `examples/adapters/`.
- **MCP server.** `pip install "measure-before-you-train[mcp]"` adds the `mbyt-mcp` console script, a stdio [MCP](https://modelcontextprotocol.io) server with four tools: `measure`, `baseline` (do-nothing competitors; TF-IDF only if scikit-learn is importable, and the answer says whether it ran), `judge_check` and `compare`. Arguments are local file paths, opened read-only after being resolved and checked to be files; nothing is written unless `out_path` is given (and then only a new file); no network. The `mcp` package is imported only when the server starts, so the core still has no dependencies; works with `mcp` 1.x (FastMCP) and 2.x (MCPServer). The `[all]` extra now includes `[mcp]`.
- The `mbyt` alias gains the `[mcp]` and `[report]` extras.
- `examples/mcp/`: README with a Claude Desktop configuration (installed and `uvx`), and a draft `server.json` for the official MCP registry (not submitted).

## 0.13.0

Protocol version stays 0.9. No number changes: every command prints the same text as in 0.12.0 on the same input.

- **A real package.** `pip install measure-before-you-train` (or `pip install mbyt`, an alias that installs the same package at the same version), then `mbyt <tool>`; `python -m mbyt <tool>` still works. `pip install "measure-before-you-train[sklearn]"` adds scikit-learn for `baseline` and `curve`. The core still has no dependencies.
- **Python API.** `import mbyt`: `measure()` returns a `Result` (frozen dataclasses) with `.decision`, `.systems`, `.baseline`, `.expectations`, `.to_json()` (identical to `measure -o`), `.to_markdown()` (identical to `--page`) and `.to_dict()`. Also `load_sheet`, `compare`, `judge_check`, `dumb`, `baseline`, `lock`, `SheetError`, `__version__`. Data can be a path, a list of dicts, or a data frame with `.to_dict("records")` (pandas) or `.to_dicts()` (polars); neither is imported. Typed (`py.typed`).
- **`decision.code`.** `results.json` gains a stable machine value next to the outcome text: `ship`, `fix`, `not_shown`, `worse` or `undecided`. Nothing else in the JSON changes.
- **`measure --format {text,markdown,json}`.** Prints the table (default), the one-page result or the results JSON to standard output, for CI. With `markdown` or `json` the "written to" notes go to standard error.
- `load_sheet` and `measure` also read JSON (a list of objects) and JSON Lines sheets.
- The bundled results and result pages are regenerated with this version: `examples/tickets/results.json` and `result_page.md` still said `STOP`, the wording removed in 0.11.
- Continuous integration (Python 3.10 to 3.13; Linux, macOS, Windows; with and without scikit-learn), ruff, mypy in strict mode, coverage; a release workflow that publishes to PyPI with Trusted Publishing.

**Breaking:** the code moved to `src/mbyt/`. From a plain clone, `python -m mbyt` no longer runs before installing: run `pip install -e .` once in the clone (or install from PyPI). The example builders (`python examples/<name>/build_example.py`) and the tests still run from a plain clone.

## 0.12.0

Protocol version stays 0.9. Nothing that existed changes its output.

- **`passall`.** A group (a document, a conversation) passes only if every one of its rows is right. Prints the pass-all rate of each system with a 95% interval (groups resampled), the difference from the competitor named with `--vs`, and, per check, how many groups fail on it and how many fail on it alone. `--blocking a,b` restricts it to the checks that block a release.
- **`judge`.** Checks an automated judge against human labels: development and test parts split by group (or a `split` column), true positive rate and true negative rate with Wilson intervals, a warning when the test is more than ten points worse than development or when TPR + TNR − 1 is below 0.2. With `--apply`, corrects the failure rate the judge reports on unlabelled cases (Rogan and Gladen, 1978), with a bootstrap interval over both sets.
- **`transitions`.** Failure transition matrix for agents that work in steps: rows are the last state that succeeded, columns the state of the first failure. Prints the three hottest cells with their ids; `-o` writes the matrix as CSV.
- **`stability --runs`.** k runs of the same system, one `pred.*` column each: accuracy of every run, mean, lowest and highest, cases with the same answer in every run, right every time, right at least once.
- **`examples/judge/`** and **`examples/workflow/`**, synthetic and deterministic.
- **`worksheets/`**: A9 transition matrix and A10 checking a judge (kit only); A6 no longer names a kit version. Earlier: A6 and A7 show cost per 100 cases next to cost per correct decision, as in the first edition of the field guide.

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
