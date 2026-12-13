"""Plain JSONL -> label sheet: the format to write from any tool without an adapter.

One JSON object per line, UTF-8. Two shapes, which can be mixed:

long (one line per case and system):
    {"id": "c1", "system": "modelA", "label": "refuse", "pred": "refuse", "thread": "t1",
     "matters": 1, "score": 0.9, "conf": 0.8, "acted": 1}

wide (one line per case, the label sheet's own columns):
    {"id": "c1", "label": "refuse", "pred.modelA": "refuse", "pred.modelB": "approve",
     "score.modelA": 0.9, "thread": "t1", "matters": 1}

Required: id, label, and a pred (long: system + pred). thread defaults to id, matters to 0
when some lines give it. Other keys are ignored. Repeats: give --repeat-field run (each line
carries the run number); without it two lines with the same id and system are an error.
"""
from __future__ import annotations

from ..core import SheetError
from ._common import load_jsonl, record, truthy

TESTED_VERSION = "mbyt convention 1"
PER_SYSTEM = ("score", "conf", "acted")


def records(path, *, repeat_field=None, system_default=None, notes=None, **_) -> list[dict]:
    lines = load_jsonl(path)
    if not lines:
        raise SheetError(f"{path}: empty file")
    out = []
    for n, x in enumerate(lines, 1):
        if not isinstance(x, dict):
            raise SheetError(f"{path}, line {n}: not a JSON object")
        for key in ("id", "label"):
            if x.get(key) in (None, ""):
                raise SheetError(f"{path}, line {n}: missing '{key}'")
        common = {"thread": str(x["thread"]) if x.get("thread") not in (None, "") else None,
                  "matters": int(truthy(x["matters"])) if x.get("matters") is not None else None,
                  "repeat": x.get(repeat_field) if repeat_field else None}
        if repeat_field and x.get(repeat_field) is None:
            raise SheetError(f"{path}, line {n}: no '{repeat_field}' (--repeat-field)")
        wide = [k for k in x if k.startswith("pred.")]
        if wide:
            for k in wide:
                name = k[5:]
                extra = {f: x.get(f"{f}.{name}") for f in PER_SYSTEM}
                out.append(record(x["id"], name, x["label"], x[k], **common, **extra))
        elif "pred" in x:
            system = x.get("system") or system_default
            if not system:
                raise SheetError(f"{path}, line {n}: a long line needs 'system' (or wide 'pred.<system>' keys)")
            out.append(record(x["id"], system, x["label"], x["pred"], **common,
                              **{f: x.get(f) for f in PER_SYSTEM}))
        else:
            raise SheetError(f"{path}, line {n}: no 'pred' or 'pred.<system>'")
    return out


def to_rows(path, **opts) -> tuple[list[str], list[dict]]:
    """Plain JSONL file(s) -> (fields, rows) of a label sheet."""
    from ._common import convert
    fields, rows, _ = convert(records, path, **opts)
    return fields, rows


def add_arguments(p) -> None:
    p.add_argument("--repeat-field", help="key holding the run number when a case is repeated")
    p.add_argument("--system-default", help="system name for long lines without 'system'")
