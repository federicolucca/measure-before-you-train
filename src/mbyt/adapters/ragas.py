"""Ragas result table -> label sheet.

Tested on Ragas 0.4.4 (real output of an offline run with non-LLM metrics: exact_match,
non_llm_string_similarity).

Ragas writes no result file of its own: `evaluate(...)` returns an EvaluationResult, and
`result.to_pandas()` is the stable contract. Save it with `df.to_csv("result.csv", index=False)`,
`df.to_json("result.json", orient="records")` or `orient="records", lines=True` (.jsonl).
Columns: the dataset (`user_input`, `response`, `reference`, `retrieved_contexts`, ...; before
0.2: `question`, `answer`, `ground_truth`), then one column per metric (`metric.name`): floats,
NaN when a metric failed, or strings for discrete metrics ("pass"/"fail").

Ragas has no sample id and no pass/fail. Add an id column before saving (`--id-col`, default the
first of id, case_id, sample_id; else the row number) and give a threshold per metric
(`--threshold faithfulness=0.7,...` or a bare 0.7 for all).

Default mapping (--pred outcome): label 'pass', pred = pass when every metric counted reaches its
threshold, error when one is NaN. --pred answer: label = reference, pred = response.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..core import Row, SheetError
from . import _common
from ._common import (
    PASS,
    Check,
    PathLike,
    Record,
    as_float,
    check_records,
    load_records_file,
    parse_thresholds,
    split_list,
    truthy,
)

TESTED_VERSION = "0.4.4"

DATASET_COLUMNS = {
    "user_input",
    "retrieved_contexts",
    "reference_contexts",
    "response",
    "multi_responses",
    "reference",
    "rubrics",
    "persona_name",
    "query_style",
    "query_length",
    "synthesizer_name",
    "question",
    "answer",
    "ground_truth",
    "ground_truths",
    "contexts",
    "reference_context_ids",
    "retrieved_context_ids",
}
ID_COLUMNS = ("id", "case_id", "sample_id")
ALIASES = {"response": ("response", "answer"), "reference": ("reference", "ground_truth")}
DISCRETE = {"pass": True, "fail": False, "true": True, "false": False}


def _metric_columns(table: list[dict[str, Any]], reserved: set[str]) -> list[str]:
    cols = [c for c in table[0] if c not in DATASET_COLUMNS and c not in reserved]
    out: list[str] = []
    for c in cols:
        values = [r.get(c) for r in table if r.get(c) not in (None, "")]
        if values and all(as_float(v) is not None or str(v).strip().lower() in set(DISCRETE) | {"nan"} for v in values):
            out.append(c)
    return out


def records(
    path: PathLike,
    *,
    pred: str | None = None,
    rows: str = "case",
    metric: str | None = None,
    metrics: str | Sequence[str] | None = None,
    threshold: str | dict[str, float] | None = None,
    critical: str | Sequence[str] | None = None,
    id_col: str | None = None,
    thread_col: str | None = None,
    matters_col: str | None = None,
    notes: list[str] | None = None,
    **_: Any,
) -> list[Record]:
    notes = notes if notes is not None else []
    table = load_records_file(path)
    if not table:
        raise SheetError(f"{path}: no rows")
    cols = list(table[0])
    if id_col is None:
        id_col = next((c for c in ID_COLUMNS if c in cols), None)
        if id_col is None:
            notes.append(
                f"{path}: no id column (Ragas has none): rows are numbered r1, r2, ... in file "
                "order. Add an id column before saving and pass --id-col."
            )
    elif id_col not in cols:
        raise SheetError(f"{path}: no column '{id_col}'")
    for name, col in (("--thread-col", thread_col), ("--matters-col", matters_col)):
        if col and col not in cols:
            raise SheetError(f"{path}: no column '{col}' ({name})")
    reserved = {c for c in (id_col, thread_col, matters_col) if c}
    metric_cols = split_list(metrics) or _metric_columns(table, reserved)
    if not metric_cols:
        raise SheetError(f"{path}: no metric columns found (columns: {', '.join(cols)})")
    for c in metric_cols:
        if c not in cols:
            raise SheetError(f"{path}: no metric column '{c}'")
    thresholds = parse_thresholds(threshold)
    if pred not in (None, "outcome", "answer"):
        raise SheetError("--pred must be 'outcome' or 'answer'")
    used = [metric] if metric else metric_cols
    for c in used:
        numeric = any(as_float(r.get(c)) is not None for r in table)
        if pred != "answer" and numeric and c not in thresholds and "*" not in thresholds:
            raise SheetError(
                f"Ragas scores have no pass/fail: give a threshold for '{c}' "
                f"(--threshold {c}=0.7, or a bare --threshold 0.7 for every metric)"
            )
    resp_col = next((c for c in ALIASES["response"] if c in cols), None)
    ref_col = next((c for c in ALIASES["reference"] if c in cols), None)
    system = Path(path).stem
    out: list[Record] = []
    seen: set[str] = set()
    for n, r in enumerate(table, 1):
        cid = str(r[id_col]).strip() if id_col else f"r{n}"
        if cid in seen:
            raise SheetError(f"{path}: id '{cid}' appears twice")
        seen.add(cid)
        checks: list[Check] = []
        for c in metric_cols:
            raw = r.get(c)
            word = str(raw).strip().lower() if raw is not None else ""
            score = as_float(raw)
            passed: bool | None
            if word in DISCRETE:
                passed = DISCRETE[word]
            elif score is None:
                passed = None
            elif c in thresholds or "*" in thresholds:
                passed = score >= thresholds.get(c, thresholds.get("*", 0.0))
            else:
                passed = None if pred != "answer" else True
            checks.append({"name": c, "score": score, "passed": passed})
        common: dict[str, Any] = {
            "thread": (str(r[thread_col]).strip() or None) if thread_col else None,
            "matters": int(truthy(r[matters_col])) if matters_col else None,
        }
        label: Any = PASS
        answer: Any = None
        if pred == "answer":
            if not ref_col or not resp_col:
                raise SheetError(f"{path}: --pred answer needs 'reference' and 'response' columns")
            label, answer = r.get(ref_col) or "", r.get(resp_col) or ""
            if not str(label).strip():
                raise SheetError(f"{path}: row '{cid}' has no reference")
        out += check_records(
            cid,
            system,
            checks,
            rows=rows,
            metric=metric,
            critical=split_list(critical),
            label=label,
            answer=answer,
            common=common,
        )
    return out


def to_rows(path: PathLike | Sequence[PathLike], **opts: Any) -> tuple[list[str], list[Row]]:
    """Ragas result table(s) -> (fields, rows) of a label sheet."""
    return _common.to_rows(records, path, **opts)


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--pred",
        choices=["outcome", "answer"],
        default=None,
        help="outcome (default): pass/fail from thresholds; answer: label = reference, pred = response",
    )
    p.add_argument(
        "--rows", choices=["case", "check"], default="case", help="one row per sample (default) or per metric"
    )
    p.add_argument(
        "--threshold",
        metavar="NAME=X,...",
        help="pass threshold per metric (a bare X applies to all); needed for numeric metrics",
    )
    p.add_argument("--metric", help="judge the sample by this metric only")
    p.add_argument(
        "--metrics", metavar="NAME,...", help="metric columns (default: every numeric column that is not dataset input)"
    )
    p.add_argument(
        "--critical",
        metavar="NAME,...",
        help="metrics whose failure fails the sample (with --rows check: the checks that matter)",
    )
    p.add_argument("--id-col", help="column with the sample id (default: id, case_id or sample_id; else row number)")
    p.add_argument("--thread-col", help="column with the thread")
    p.add_argument("--matters-col", help="column with 0/1: a costly case")
