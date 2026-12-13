"""Build-time generator for the pages that must not drift from the code (used by mkdocs-gen-files).

- cli/<command>.md: the exact output of `mbyt <command> --help` of the installed kit;
- python-api.md: the signature and first docstring paragraph of every name in `mbyt.__all__`;
- changelog.md: a copy of CHANGELOG.md;
- assets/: the logo and favicon from brand/.

The build fails if the commands listed here and the commands of `mbyt --help` differ, so a new
command cannot ship without a page.
"""

from __future__ import annotations

import inspect
import os
import re
import subprocess
import sys
from pathlib import Path

import mkdocs_gen_files

ROOT = Path(__file__).resolve().parent.parent
ENV = {**os.environ, "COLUMNS": "88", "PYTHONPATH": str(ROOT / "src"), "NO_COLOR": "1"}
sys.path.insert(0, str(ROOT / "src"))

# command -> (group, what it is for). The help line of the command is printed under it by the CLI itself.
COMMANDS: dict[str, tuple[str, str]] = {
    "margin": ("Plan", "How precise can a sample of *n* cases be? Wilson intervals, no data needed."),
    "sample": (
        "Plan",
        "Draw the cases to label from a production log: random, or with a floor per answer and weights.",
    ),
    "lock": ("Plan", "Freeze the expectations file with a hash and a time stamp, before looking at results."),
    "dumb": (
        "Competitors",
        "Add competitors that never read the input: most common label, random label, last right answer for the same key.",
    ),
    "baseline": (
        "Competitors",
        "Add the cheapest serious competitor: TF-IDF + logistic regression, out of fold. Needs scikit-learn.",
    ),
    "measure": (
        "Measure",
        "Accuracy with grouped-bootstrap intervals, the difference from the competitor, costly misses, expectations and the decision.",
    ),
    "compare": ("Measure", "Compare two result files measured on the same sample."),
    "judge": (
        "Measure",
        "Check an automated judge against human labels (TPR, TNR) and correct the rate it reports (Rogan-Gladen).",
    ),
    "passall": ("Measure", "A group passes only if every row (every check) is right."),
    "transitions": ("Measure", "Where does the first failure appear in an agent that works in steps?"),
    "threshold": ("Tune", "Choose when to act for a written cost, judged on cases the threshold did not see."),
    "calibration": ("Tune", "Does the stated confidence say anything about being right?"),
    "stability": ("Tune", "Same question twice (or *k* times): same answer?"),
    "curve": ("Tune", "How many labels are enough? Needs scikit-learn."),
    "agree": ("Annotators", "Agreement between two or more annotators (Cohen's and Fleiss' kappa)."),
    "kappa": ("Annotators", "Alias of `agree`."),
    "report": ("Share", "One self-contained HTML page (and PDF, PNG card) from `results.json`."),
    "convert": ("Share", "Turn another eval tool's results into a label sheet."),
}


def run(*args: str) -> str:
    done = subprocess.run(
        [sys.executable, "-m", "mbyt", *args], env=ENV, capture_output=True, text=True, check=True, cwd=ROOT
    )
    return done.stdout.rstrip()


# --- command line reference -------------------------------------------------------------------

top = run("--help")
listed = set(re.findall(r"\{([a-z,]+)\}", top.split("positional arguments:")[0])[0].split(","))
if listed != set(COMMANDS):
    raise SystemExit(f"docs/gen_pages.py: commands differ from `mbyt --help`: {sorted(listed ^ set(COMMANDS))}")

for name, (_group, purpose) in COMMANDS.items():
    with mkdocs_gen_files.open(f"cli/{name}.md", "w") as f:
        f.write(f"# `mbyt {name}`\n\n{purpose}\n\n")
        f.write("The text below is the output of `mbyt " + name + " --help` for this version of the kit.\n\n")
        f.write(f"```text\n$ mbyt {name} --help\n{run(name, '--help')}\n```\n\n")
        f.write("Every command can also be run as `python -m mbyt " + name + "`.\n")

with mkdocs_gen_files.open("cli/index.md", "w") as f:
    f.write("# Command line reference\n\n")
    f.write(
        "`mbyt <command>` (or `python -m mbyt <command>`). One page per command; each page is generated from the "
        "`--help` output of the installed kit when the site is built, so it cannot drift from the code.\n\n"
    )
    f.write("```text\n$ mbyt --help\n" + top + "\n```\n\n")
    for group in dict.fromkeys(g for g, _ in COMMANDS.values()):
        f.write(f"## {group}\n\n| Command | What it does |\n|---|---|\n")
        for name, (g, purpose) in COMMANDS.items():
            if g == group:
                f.write(f"| [`{name}`]({name}.md) | {purpose} |\n")
        f.write("\n")
    f.write("All commands read the same [label sheet](../protocol.md#the-label-sheet).\n")

# --- Python API -------------------------------------------------------------------------------

import mbyt  # noqa: E402

GROUPS = {
    "Functions": ["measure", "compare", "judge_check", "dumb", "baseline", "load_sheet", "lock", "grouped_bootstrap"],
    "Adapters": [n for n in mbyt.__all__ if n.startswith("from_")],
    "Result types": [
        "Result",
        "Decision",
        "SystemResult",
        "BaselineResult",
        "CostlyMisses",
        "ExpectationCheck",
        "Comparison",
        "SystemChange",
        "JudgeReport",
        "JudgeRates",
        "JudgeApplied",
    ],
    "Data and errors": ["Sheet", "SheetError", "__version__"],
}
covered = {n for names in GROUPS.values() for n in names}
if covered != set(mbyt.__all__):
    raise SystemExit(f"docs/gen_pages.py: mbyt.__all__ and the API page differ: {sorted(covered ^ set(mbyt.__all__))}")


def first_paragraph(obj: object) -> str:
    doc = inspect.getdoc(obj) or ""
    return doc.split("\n\n")[0].replace("\n", " ")


with mkdocs_gen_files.open("python-api.md", "w") as f:
    f.write("# Python API\n\n")
    f.write(
        "The names in `mbyt.__all__` are the public API: semantic versioning applies to them and to the command line. "
        "Everything else inside the package is private and may change. The core has no dependencies and never imports "
        "pandas or polars: anywhere a path is accepted you can also pass a list of dicts, or a data frame with "
        '`.to_dict("records")` (pandas) or `.to_dicts()` (polars).\n\n'
    )
    f.write(
        '```python\nimport mbyt\n\nresult = mbyt.measure("labels.csv", expect="expectations.json")\n'
        'result.decision.code          # "ship", "fix", "not_shown", "worse" or "undecided"\n'
        "result.decision.outcome       # the text printed by the command line\n"
        'result.systems["agent"].accuracy, result.systems["agent"].ci95\n'
        "result.baseline.accuracy      # the do-nothing competitor\n"
        "print(result.to_markdown())   # the one-page result, identical to `measure --page`\n"
        "result.to_json()              # identical to `measure -o results.json`\n```\n\n"
    )
    f.write(f"This page was generated from kit version `{mbyt.__version__}`.\n\n")
    for group, names in GROUPS.items():
        f.write(f"## {group}\n\n")
        for name in names:
            obj = getattr(mbyt, name)
            f.write(f"### `{name}`\n\n")
            if name == "__version__":
                f.write(f"The installed version string (`{obj}`).\n\n")
                continue
            if inspect.isclass(obj) or inspect.isfunction(obj):
                try:
                    sig = str(inspect.signature(obj))
                except (TypeError, ValueError):
                    sig = "(...)"
                sig = re.sub(r"\s+", " ", sig)
                kind = "class" if inspect.isclass(obj) else "def"
                f.write(f"```python\n{kind} {name}{sig}\n```\n\n")
                text = first_paragraph(obj)
                if text and not (inspect.isclass(obj) and text.startswith(name + "(")):
                    f.write(text + "\n\n")
            else:
                f.write(f"`{type(obj).__name__}`\n\n")

# --- changelog and brand assets ---------------------------------------------------------------

with mkdocs_gen_files.open("changelog.md", "w") as f:
    f.write((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))

for src, dst in [
    ("mbyt-avatar-cream.svg", "assets/mbyt-avatar-cream.svg"),
    ("mbyt-logo-light.svg", "assets/mbyt-logo-light.svg"),
    ("mbyt-logo-dark.svg", "assets/mbyt-logo-dark.svg"),
    ("favicon.svg", "assets/favicon.svg"),
]:
    with mkdocs_gen_files.open(dst, "wb") as f:
        f.write((ROOT / "brand" / src).read_bytes())
