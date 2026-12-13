"""OpenAI evals record log (`oaieval <fn> <eval> --record_path log.jsonl`) -> label sheet.

Tested on openai/evals main at commit 8eac7a7 (installed 2026-12-13; the repo has no releases): real logs
of an offline run with a scripted completion function and the built-in `dummy` one.

The log is JSONL: a `{"spec": {...}}` line (completion_fns, eval_name, run_id), a
`{"final_report": {...}}` line (written second, not last), and event lines
`{"run_id", "event_id", "sample_id", "type", "data", ...}`. Only `type == "match"` events are read:
`data.correct` (bool), `data.expected` (str, or list), `data.picked` (null when nothing matched),
`data.sampled` (the raw answer). Events are not in sample order; a sample with several match
events is read as repeats, in `event_id` order.

Default mapping (--pred outcome): label 'pass', pred = pass when `correct`, score 1/0.
--pred answer: label = expected (first if a list), pred = picked, else sampled.
matters: not in the log; give --matters-file.
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Sequence
from typing import Any

from ..core import Row, SheetError
from . import _common
from ._common import FAIL, PASS, PathLike, Record, load_jsonl, record

TESTED_VERSION = "git 8eac7a7"


def records(path: PathLike, *, pred: str | None = None, notes: list[str] | None = None, **_: Any) -> list[Record]:
    lines = [x for x in load_jsonl(path) if isinstance(x, dict)]
    spec = next((x["spec"] for x in lines if "spec" in x), None)
    if not isinstance(spec, dict):
        raise SheetError(f"{path}: not an OpenAI evals record log (no 'spec' line)")
    system = ",".join(str(f) for f in spec.get("completion_fns") or ["model"])

    def order(e: dict[str, Any]) -> tuple[str, int, str, int]:  # "<eval>.<split>.<index>": index, then event
        head, _, idx = str(e.get("sample_id")).rpartition(".")
        return (head, int(idx) if idx.isdigit() else 0, idx, int(e.get("event_id") or 0))

    matches = sorted((x for x in lines if x.get("type") == "match"), key=order)
    if not matches:
        types = sorted({str(x["type"]) for x in lines if x.get("type")})
        raise SheetError(
            f"{path}: no 'match' events (types found: {', '.join(types) or 'none'}). "
            "This adapter reads evals that record matches (Match, Includes, FuzzyMatch...)"
        )
    if pred not in (None, "outcome", "answer"):
        raise SheetError("--pred must be 'outcome' or 'answer'")
    count = Counter(str(e.get("sample_id")) for e in matches)
    seen: Counter[str] = Counter()
    out: list[Record] = []
    for e in matches:
        sid = str(e.get("sample_id"))
        d = e.get("data") or {}
        seen[sid] += 1
        repeat = seen[sid] if count[sid] > 1 else None
        correct = d.get("correct")
        score = 1.0 if correct else 0.0
        if pred == "answer":
            expected = d.get("expected")
            if isinstance(expected, list):
                expected = expected[0] if expected else ""
            answer = d.get("picked") if d.get("picked") is not None else d.get("sampled")
            out.append(
                record(sid, system, expected, "<none>" if answer is None else answer, score=score, repeat=repeat)
            )
        else:
            out.append(record(sid, system, PASS, PASS if correct else FAIL, score=score, repeat=repeat))
    return out


def to_rows(path: PathLike | Sequence[PathLike], **opts: Any) -> tuple[list[str], list[Row]]:
    """OpenAI evals record log(s) -> (fields, rows) of a label sheet."""
    return _common.to_rows(records, path, **opts)


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--pred",
        choices=["outcome", "answer"],
        default=None,
        help="outcome (default): pass/fail from data.correct; answer: label = expected, pred = picked or sampled",
    )
