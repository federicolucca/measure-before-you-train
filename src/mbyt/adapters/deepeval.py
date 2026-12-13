"""DeepEval test run JSON -> label sheet.

Tested on DeepEval 4.3.7 (real output of an offline run with deterministic custom metrics).

Input: `test_run_<YYYYMMDD_HHMMSS>.json`, written by
`evaluate(..., display_config=DisplayConfig(results_folder="evals/run1"))` or
`DEEPEVAL_RESULTS_FOLDER=evals/run1 deepeval test run test_x.py`; `.deepeval/.latest_run_full.json`
has the same shape. With `DEEPEVAL_LOCAL_STORE=sqlite` no JSON is written: switch back to JSON.

Where things are (camelCase, keys with None left out): `testCases[]` with `name`, `input`,
`actualOutput`, `expectedOutput`, `success`, `metricsData[]` {name, threshold, success, score,
reason, flaky, error}, `metadata`, `order`; run level `identifier`, `hyperparameters`.
`conversationalTestCases[]` (expectedOutcome) are read the same way.

Default mapping (--pred outcome): one row per test case, label 'pass', pred = pass when every
non-flaky metric passes (score >= threshold; --threshold NAME=X overrides one), fail otherwise,
error when a metric errored. --critical NAME,...: a failed critical metric fails the case whatever
the others say (column critical_failed.<system>); matters stays the case's metadata flag.
--rows check: one row per metric (field = metric name), matters = 1 on the critical metrics, so
costly misses = failed critical checks.
--pred answer: label = expectedOutput, pred = actualOutput.
"""

from __future__ import annotations

import argparse
from collections import Counter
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
    load_json,
    parse_thresholds,
    split_list,
    truthy,
)

TESTED_VERSION = "4.3.7"


def _checks(case: dict[str, Any], thresholds: dict[str, float]) -> list[Check]:
    out: list[Check] = []
    for m in case.get("metricsData") or []:
        name = str(m.get("name") or "metric")
        score = as_float(m.get("score"))
        passed: bool | None
        if m.get("error") or (m.get("success") is None and score is None):
            passed = None
        elif name in thresholds or "*" in thresholds:
            passed = score is not None and score >= thresholds.get(name, thresholds.get("*", 0.0))
        else:
            passed = bool(m.get("success"))
        out.append({"name": name, "score": score, "passed": passed, "flaky": bool(m.get("flaky"))})
    return out


def records(
    path: PathLike,
    *,
    pred: str | None = None,
    rows: str = "case",
    metric: str | None = None,
    threshold: str | dict[str, float] | None = None,
    critical: str | Sequence[str] | None = None,
    label_field: str | None = None,
    matters_key: str = "matters",
    thread_key: str = "thread",
    notes: list[str] | None = None,
    **_: Any,
) -> list[Record]:
    notes = notes if notes is not None else []
    data = load_json(path)
    if not isinstance(data, dict) or not ("testCases" in data or "conversationalTestCases" in data):
        raise SheetError(
            f"{path}: not a DeepEval test run (no testCases). Write one with "
            "DisplayConfig(results_folder=...) or DEEPEVAL_RESULTS_FOLDER"
        )
    cases: list[dict[str, Any]] = (data.get("testCases") or []) + (data.get("conversationalTestCases") or [])
    if not cases:
        raise SheetError(f"{path}: the test run has no test cases")
    hp = data.get("hyperparameters") or {}
    system = str(hp.get("model") or data.get("identifier") or Path(path).stem)
    thresholds = parse_thresholds(threshold)
    names = Counter(c.get("name") for c in cases)
    if pred not in (None, "outcome", "answer"):
        raise SheetError("--pred must be 'outcome' or 'answer'")
    out: list[Record] = []
    for i, case in enumerate(cases):
        meta = case.get("metadata") or {}
        name = str(case.get("name") or f"test_case_{i}")
        cid = name if names[case.get("name")] == 1 else f"{name}#{case.get('order', i)}"
        common: dict[str, Any] = {
            "thread": str(meta[thread_key]) if meta.get(thread_key) not in (None, "") else None,
            "matters": int(truthy(meta[matters_key])) if matters_key in meta else None,
        }
        checks = _checks(case, thresholds)
        if not checks:
            raise SheetError(f"case '{cid}': no metrics in the test run")
        answer = label = None
        if pred == "answer":
            label = (
                meta.get(label_field) if label_field else (case.get("expectedOutput") or case.get("expectedOutcome"))
            )
            if label in (None, ""):
                raise SheetError(f"case '{cid}': no expected answer ({label_field or 'expectedOutput'})")
            answer = case.get("actualOutput") or ""
        recs = check_records(
            cid,
            system,
            checks,
            rows=rows,
            metric=metric,
            critical=split_list(critical),
            label=PASS if label is None else label,
            answer=answer,
            common=common,
        )
        if (
            rows == "case"
            and pred != "answer"
            and not metric
            and not thresholds
            and not critical
            and case.get("success") is not None
            and (recs[0]["pred"] == PASS) != bool(case["success"])
        ):
            notes.append(f"case '{cid}': DeepEval says success={case['success']}, the metrics say {recs[0]['pred']}")
        out += recs
    return out


def to_rows(path: PathLike | Sequence[PathLike], **opts: Any) -> tuple[list[str], list[Row]]:
    """DeepEval test run(s) -> (fields, rows) of a label sheet."""
    return _common.to_rows(records, path, **opts)


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--pred",
        choices=["outcome", "answer"],
        default=None,
        help="outcome (default): pass/fail from the metrics; answer: label = expectedOutput, pred = actualOutput",
    )
    p.add_argument(
        "--rows", choices=["case", "check"], default="case", help="one row per test case (default) or per metric"
    )
    p.add_argument("--metric", help="judge the case by this metric only (score = its score)")
    p.add_argument("--threshold", metavar="NAME=X,...", help="override metric thresholds (a bare X applies to all)")
    p.add_argument(
        "--critical",
        metavar="NAME,...",
        help="metrics whose failure fails the case (with --rows check: the checks that matter)",
    )
    p.add_argument(
        "--label-field", help="with --pred answer: metadata key with the expected answer (default expectedOutput)"
    )
    p.add_argument("--matters-key", default="matters", help="test case metadata key that marks a costly case")
    p.add_argument("--thread-key", default="thread", help="test case metadata key with the thread (default: the name)")
