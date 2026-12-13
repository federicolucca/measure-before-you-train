"""MCP server for the kit (stdio only): `mbyt-mcp`. Needs the extra:  pip install "measure-before-you-train[mcp]"

Four tools: measure, baseline, judge_check, compare. Every argument is a local file path. Files are opened
read-only and checked first (resolved, must be an existing regular file). Nothing is written unless the
caller passes an explicit `out_path` (default: none), and then only to a new file. No network.

The tool functions below are plain Python and work without the `mcp` package; only `build_server()` and
`main()` import it, so the core of the kit keeps no dependencies.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

from . import api
from .core import SheetError

_MISSING = (
    "mbyt-mcp needs the 'mcp' package, which is not installed. "
    'Install it with:  pip install "measure-before-you-train[mcp]"  '
    "(or run it with:  uvx --from 'measure-before-you-train[mcp]' mbyt-mcp)."
)


def _read_path(value: str | os.PathLike[str], what: str) -> Path:
    """Resolve a path the caller gave and refuse anything that is not an existing regular file."""
    if value is None or str(value).strip() == "":
        raise ValueError(f"{what}: a path is required")
    p = Path(os.fspath(value)).expanduser().resolve()
    if not p.is_file():
        raise ValueError(f"{what}: not a file: {p}")
    return p


def _write_out(out_path: str | None, text: str) -> str | None:
    """Write text to out_path only when one is given. Refuses to overwrite and to create folders."""
    if out_path is None or str(out_path).strip() == "":
        return None
    p = Path(os.fspath(out_path)).expanduser().resolve()
    if p.exists():
        raise ValueError(f"out_path: refusing to overwrite an existing path: {p}")
    if not p.parent.is_dir():
        raise ValueError(f"out_path: the folder does not exist: {p.parent}")
    with open(p, "x", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return str(p)


def _fail(exc: Exception) -> ValueError:
    return ValueError(str(exc))


def measure(
    sheet_path: str,
    expectations_path: str | None = None,
    system: str | None = None,
    vs: str | None = None,
    by: str | None = None,
    out_path: str | None = None,
) -> dict[str, Any]:
    """Measure every system on a labelled sheet against the do-nothing competitor and decide.

    Returns {"page": one-page markdown result, "result": the results JSON, "written_to": path or null}.
    """
    sheet = _read_path(sheet_path, "sheet_path")
    exp = _read_path(expectations_path, "expectations_path") if expectations_path else None
    try:
        res = api.measure(sheet, expect=exp, system=system, vs=vs, by=by)
    except (SheetError, ValueError, KeyError) as e:
        raise _fail(e) from e
    written = _write_out(out_path, res.to_json())
    return {"page": res.to_markdown(), "result": res.to_dict(), "written_to": written}


def baseline(sheet_path: str, key: str | None = None, out_path: str | None = None) -> dict[str, Any]:
    """Accuracy of the competitors that never read the input: always the most common label, a random label,
    and with `key` the last right answer for the same key. TF-IDF + logistic regression is added only if
    scikit-learn is importable (the answer says whether it was). Needs a `label` column; TF-IDF a `text` column.
    """
    sheet = _read_path(sheet_path, "sheet_path")
    try:
        rows = api.dumb(sheet, key=key)
    except (SheetError, ValueError) as e:
        raise _fail(e) from e
    tfidf = "not_run"
    if importlib.util.find_spec("sklearn") is not None:
        try:
            rows = api.baseline(rows)
            tfidf = "included"
        except (SheetError, ValueError) as e:
            tfidf = f"skipped: {e}"
    else:
        tfidf = "skipped: scikit-learn is not installed"
    labels = [(r.get("label") or "").strip() for r in rows]
    n = len(rows)
    accuracy: dict[str, float] = {}
    for col in rows[0] if rows else []:
        if col.startswith("pred.") and (col.startswith("pred.dumb_") or col == "pred.tfidf_lr"):
            hits = sum(1 for r, lab in zip(rows, labels) if (r.get(col) or "").strip() == lab)
            accuracy[col[5:]] = hits / n if n else 0.0
    result = {
        "cases": n,
        "label_counts": dict(Counter(labels)),
        "accuracy": accuracy,
        "tfidf": tfidf,
        "note": "Unweighted accuracy. A system has to beat the best of these to show it reads the input.",
    }
    written = _write_out(out_path, json.dumps(result, indent=2) + "\n")
    return {**result, "written_to": written}


def judge_check(
    labels_path: str, system: str, apply_path: str | None = None, out_path: str | None = None
) -> dict[str, Any]:
    """Check an automated judge (column pred.<system>) against human labels: TPR and TNR with intervals on a
    held-out part. With apply_path, correct the failure rate the judge reports on unlabelled cases."""
    labels = _read_path(labels_path, "labels_path")
    apply = _read_path(apply_path, "apply_path") if apply_path else None
    try:
        rep = api.judge_check(labels, system=system, apply=apply)
    except (SheetError, ValueError, KeyError) as e:
        raise _fail(e) from e
    written = _write_out(out_path, rep.to_json())
    return {**rep.to_dict(), "written_to": written}


def compare(old_results_path: str, new_results_path: str, out_path: str | None = None) -> dict[str, Any]:
    """Compare two results.json files: same sample or not, and what changed per system."""
    old = _read_path(old_results_path, "old_results_path")
    new = _read_path(new_results_path, "new_results_path")
    try:
        cmp = api.compare(old, new)
    except (SheetError, ValueError, KeyError, json.JSONDecodeError) as e:
        raise _fail(e) from e
    data = cmp.to_dict()
    written = _write_out(out_path, json.dumps(data, indent=2) + "\n")
    return {**data, "written_to": written}


TOOLS = (measure, baseline, judge_check, compare)


def build_server() -> Any:
    """Build the MCP server with the four tools. Raises ImportError with install instructions if `mcp` is missing."""
    if importlib.util.find_spec("mcp") is None:
        raise ImportError(_MISSING)
    # mcp 2.x calls the class MCPServer (mcp.server.mcpserver); mcp 1.x calls it FastMCP (mcp.server.fastmcp).
    try:
        server_class: Any = importlib.import_module("mcp.server.mcpserver").MCPServer
    except (ImportError, AttributeError):
        server_class = importlib.import_module("mcp.server.fastmcp").FastMCP
    server = server_class("mbyt")
    for fn in TOOLS:
        server.tool()(fn)
    return server


def main() -> None:
    """Console entry point: serve over stdio."""
    try:
        server = build_server()
    except ImportError as e:
        raise SystemExit(str(e)) from None
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
