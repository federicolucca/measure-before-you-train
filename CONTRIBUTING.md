# Contributing

Thank you for looking. The most valuable contribution right now is **running the protocol on your own agent and telling me where you got stuck**: protocol v0.9 becomes 1.0 only after people other than the author have used it. Open an issue with the "Bug report" or "Feature request" form, or just describe what happened.

Be kind: this project follows the [Code of Conduct](CODE_OF_CONDUCT.md). Security problems go through private reporting, see [SECURITY.md](SECURITY.md).

## Set up

Python 3.10 or later.

```bash
git clone https://github.com/federicolucca/measure-before-you-train
cd measure-before-you-train
pip install -e ".[sklearn]" --group dev   # pytest, pytest-cov, ruff, mypy (pip 25.1 or later for --group)
```

## Before you open a pull request

```bash
python -m pytest                   # a few seconds (python -m unittest discover tests also works)
ruff check . && ruff format --check .
mypy                               # strict, on src/mbyt
```

If you touched the documentation:

```bash
pip install -r docs/requirements.txt
mkdocs build --strict              # warnings fail the build
```

CI runs all of this on Python 3.10 to 3.13 on Linux, macOS and Windows, with and without scikit-learn.

## Ground rules

- **The core has no dependencies.** scikit-learn, WeasyPrint, CairoSVG and `mcp` are optional extras, imported only where needed. Adapters read other tools' files with the standard library and never import those tools.
- **Numbers come from runs.** A number in a doc, a README, a docstring or a test comes from running the kit on a bundled example. Never invent a figure; use a `[placeholder]`.
- **Public surface.** The command line (commands, flags, printed text, JSON keys) and the names in `mbyt.__all__` follow semantic versioning. Changing them needs a line under **Breaking** in `CHANGELOG.md`.
- **Tests.** A change in behaviour comes with a test. Adapter changes need a fixture: a real output of the tool, kept in `tests/fixtures/adapters/<tool>/` with the version that produced it.
- **Examples are deterministic.** `python examples/<name>/build_example.py` must rewrite the same files.
- **Brand.** Anything visual (report, card, docs site) uses only the colours in [`brand/BRAND.md`](brand/BRAND.md).
- **Language.** Code, comments, docs and messages are in English.
- **Commits.** One logical change per commit, with a message that says why.

## Changelog and releases

Add an entry to `CHANGELOG.md` under the next version. Releases are cut by the maintainer: pushing a tag `vX.Y.Z` runs the release workflow (see the Development section of the README).

## Documentation site

The site is built with MkDocs Material from `docs/` and `mkdocs.yml`. The command-line and Python API pages are generated from the installed kit (`docs/gen_pages.py`), and the build fails if a command or a public name has no page, so add the entry there when you add a command.
