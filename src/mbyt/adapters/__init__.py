"""Adapters: turn the results of other eval tools into an mbyt label sheet.

Standard library only; no adapter imports the tool it reads.

    import mbyt
    fields, rows = mbyt.from_promptfoo("results.json", critical="pii")

Command line: mbyt convert <tool> IN [IN ...] -o labels.csv [options]
"""

from __future__ import annotations

from collections.abc import Sequence
from importlib import import_module
from types import ModuleType
from typing import Any

from ..core import Row
from ._common import PathLike

# tool name on the command line -> module
TOOLS = {
    "promptfoo": "promptfoo",
    "inspect": "inspect_ai",
    "deepeval": "deepeval",
    "ragas": "ragas",
    "openai-evals": "openai_evals",
    "jsonl": "jsonl",
}

Paths = PathLike | Sequence[PathLike]
SheetRows = tuple[list[str], list[Row]]


def adapter(tool: str) -> ModuleType:
    """The adapter module for a tool name (see TOOLS)."""
    if tool not in TOOLS:
        raise KeyError(f"unknown tool '{tool}'. Known: {', '.join(TOOLS)}")
    return import_module(f".{TOOLS[tool]}", __name__)


def to_rows(tool: str, path: Paths, **opts: Any) -> SheetRows:
    """(fields, rows) of a label sheet from one result file (or a list of them) of the given tool."""
    fields, rows = adapter(tool).to_rows(path, **opts)
    return list(fields), list(rows)


def from_promptfoo(path: Paths, **opts: Any) -> SheetRows:
    """promptfoo `eval -o results.json` (or .jsonl) -> (fields, rows). Options as `mbyt convert promptfoo`."""
    return to_rows("promptfoo", path, **opts)


def from_inspect(path: Paths, **opts: Any) -> SheetRows:
    """Inspect AI log (.json, or .eval when the stdlib can read it) -> (fields, rows)."""
    return to_rows("inspect", path, **opts)


def from_deepeval(path: Paths, **opts: Any) -> SheetRows:
    """DeepEval test_run_*.json -> (fields, rows)."""
    return to_rows("deepeval", path, **opts)


def from_ragas(path: Paths, **opts: Any) -> SheetRows:
    """Ragas result table (to_pandas() saved as .csv, .json records or .jsonl) -> (fields, rows)."""
    return to_rows("ragas", path, **opts)


def from_openai_evals(path: Paths, **opts: Any) -> SheetRows:
    """OpenAI evals record log (oaieval --record_path) -> (fields, rows)."""
    return to_rows("openai-evals", path, **opts)


def from_jsonl(path: Paths, **opts: Any) -> SheetRows:
    """Plain JSONL, mbyt's own convention (long or wide lines) -> (fields, rows)."""
    return to_rows("jsonl", path, **opts)
