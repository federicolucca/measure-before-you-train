"""Adapters: turn the results of other eval tools into an mbyt label sheet.

Standard library only; no adapter imports the tool it reads.

    from mbyt.adapters import from_promptfoo
    fields, rows = from_promptfoo("results.json", critical="pii")

Command line: python -m mbyt convert <tool> IN [IN ...] -o labels.csv [options]
"""
from __future__ import annotations

from importlib import import_module

# tool name on the command line -> module
TOOLS = {
    "promptfoo": "promptfoo",
    "inspect": "inspect_ai",
    "deepeval": "deepeval",
    "ragas": "ragas",
    "openai-evals": "openai_evals",
    "jsonl": "jsonl",
}


def adapter(tool: str):
    """The adapter module for a tool name (see TOOLS)."""
    if tool not in TOOLS:
        raise KeyError(f"unknown tool '{tool}'. Known: {', '.join(TOOLS)}")
    return import_module(f".{TOOLS[tool]}", __name__)


def to_rows(tool: str, path, **opts):
    """(fields, rows) of a label sheet from one result file (or a list of them) of the given tool."""
    return adapter(tool).to_rows(path, **opts)


def from_promptfoo(path, **opts):
    return to_rows("promptfoo", path, **opts)


def from_inspect(path, **opts):
    return to_rows("inspect", path, **opts)


def from_deepeval(path, **opts):
    return to_rows("deepeval", path, **opts)


def from_ragas(path, **opts):
    return to_rows("ragas", path, **opts)


def from_openai_evals(path, **opts):
    return to_rows("openai-evals", path, **opts)


def from_jsonl(path, **opts):
    return to_rows("jsonl", path, **opts)
