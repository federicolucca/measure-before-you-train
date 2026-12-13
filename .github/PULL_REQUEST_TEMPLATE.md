## What and why

<!-- One paragraph: what changes, and why. Link the issue if there is one. -->

## Checklist

- [ ] `python -m pytest` passes
- [ ] `ruff check .` and `ruff format --check .` are clean (and `mypy` if `src/mbyt` changed)
- [ ] Every number in docs or tests comes from running a bundled example (no invented figures)
- [ ] `CHANGELOG.md` updated; a change to the command line or `mbyt.__all__` is listed under **Breaking** when it breaks
- [ ] Docs updated; `mkdocs build --strict` passes if `docs/` or `mkdocs.yml` changed
- [ ] The core still has no dependencies (new ones go in an optional extra)
