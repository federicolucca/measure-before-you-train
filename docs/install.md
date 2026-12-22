# Install

Python 3.10 or later. The core has no dependencies.

```bash
pip install measure-before-you-train              # the core, no dependencies
pip install "measure-before-you-train[sklearn]"   # adds scikit-learn, for `baseline` and `curve`
mbyt --version
```

`pip install mbyt` installs the same package (it is an alias at the same version). Every command can be run as `mbyt <command>` or `python -m mbyt <command>`.

## Extras

| Extra | Adds | Needed for |
|---|---|---|
| `sklearn` | scikit-learn | `mbyt baseline`, `mbyt curve` |
| `report` | WeasyPrint, CairoSVG | `mbyt report --pdf` and `--card card.png` (the HTML report needs nothing) |
| `mcp` | the `mcp` package | the `mbyt-mcp` server |
| `all` | all of the above | |

```bash
pip install "measure-before-you-train[all]"
```

## From source

You need a checkout to run the bundled examples, because `examples/` lives in the repository, not in the package.

```bash
git clone https://github.com/federicolucca/measure-before-you-train
cd measure-before-you-train
python -m pip install -e ".[sklearn]" --group dev
python -m pytest
```

The `sklearn` extra adds the baseline models. The `dev` group supplies pytest and the development tools and requires pip 25.1 or later. With an older pip, install `python -m pip install -e ".[sklearn]"` and run `python -m unittest discover tests` to use the standard-library test runner.

## Build these docs locally

```bash
pip install -e ".[docs]"      # or: pip install -r docs/requirements.txt
mkdocs serve                  # live preview
mkdocs build --strict         # what CI runs; warnings fail the build
```

The command-line and Python API pages are generated from the installed kit at build time, so install the kit (editable is fine) before building.
