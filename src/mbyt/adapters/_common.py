"""Shared pieces of the adapters: the record shape, the pivot into a label sheet, small readers.

Every adapter turns one result file into *records*, one per (case, system, repeat, check):

    {"id", "system", "label", "pred", "thread", "matters", "score", "conf", "acted",
     "repeat", "field", "error", "extra"}

and `convert` pivots the records of one or more files into the label sheet (one row per case,
one `pred.<system>` column per system). Standard library only: the adapters never import the tool.
"""

from __future__ import annotations

import csv
import json
import math
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

from ..core import Row, SheetError

PASS, FAIL, ERROR = "pass", "fail", "error"

Record = dict[str, Any]
Check = dict[str, Any]
PathLike = str | Path
RecordsFn = Callable[..., list[Record]]

OUTCOME_NOTE = (
    "label is 'pass' on every row (pred = the tool's own pass/fail verdict). The kit's default "
    "competitor, 'always the most common label', would be 'always pass': no competitor at all. "
    "Compare with --vs <system>, a do-nothing run in the same file (see examples/adapters/README.md)."
)


def record(case_id: object, system: object, label: object, pred: object, **kw: Any) -> Record:
    r: Record = {
        "id": str(case_id),
        "system": str(system),
        "label": "" if label is None else str(label).strip(),
        "pred": "" if pred is None else str(pred).strip(),
        "thread": None,
        "matters": None,
        "score": None,
        "conf": None,
        "acted": None,
        "repeat": None,
        "field": None,
        "error": False,
        "extra": {},
    }
    r.update(kw)
    return r


# ------------------------------------------------------------------- readers


def load_json(path: PathLike) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as err:
        raise SheetError(f"{path}: not valid JSON ({err.msg} at line {err.lineno})") from None


def load_jsonl(path: PathLike) -> list[Any]:
    out: list[Any] = []
    with open(path, encoding="utf-8-sig") as fh:
        for n, line in enumerate(fh, 1):
            if line.strip():
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError as err:
                    raise SheetError(f"{path}, line {n}: not valid JSON ({err.msg})") from None
    return out


def load_records_file(path: PathLike) -> list[dict[str, Any]]:
    """A table of flat records: .csv, .jsonl, or .json holding a list of objects."""
    suffix = Path(path).suffix.lower()
    if suffix == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as fh:
            return [dict(r) for r in csv.DictReader(fh)]
    data = load_jsonl(path) if suffix == ".jsonl" else load_json(path)
    if isinstance(data, dict):  # pandas to_json(orient="columns"): {col: {row: value}}
        cols = list(data)
        if cols and all(isinstance(v, dict) for v in data.values()):
            index = list(data[cols[0]])
            return [{c: data[c].get(i) for c in cols} for i in index]
    if not isinstance(data, list) or not all(isinstance(x, dict) for x in data):
        raise SheetError(f"{path}: expected a list of records (pandas to_json(orient='records'))")
    return data


def dig(obj: Any, dotted: str) -> Any:
    """dig({'a': {'b': 1}}, 'a.b') -> 1; None when any step is missing."""
    for part in dotted.split("."):
        if not isinstance(obj, dict) or part not in obj:
            return None
        obj = obj[part]
    return obj


def truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0 and not (isinstance(value, float) and math.isnan(value))
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "x"}


def as_float(value: Any) -> float | None:
    """A float, or None for empty / NaN / not a number."""
    if value is None:
        return None
    if isinstance(value, bool):
        return float(value)
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def split_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    return [x.strip() for x in str(value).split(",") if x.strip()]


def parse_thresholds(value: Any) -> dict[str, float]:
    """'faithfulness=0.7,correctness=0.5' -> {...}; a bare '0.7' -> {'*': 0.7}. Dicts pass through."""
    if not value:
        return {}
    if isinstance(value, dict):
        return {str(k): float(v) for k, v in value.items()}
    out: dict[str, float] = {}
    for part in split_list(value):
        name, _, num = part.rpartition("=")
        try:
            out[name.strip() or "*"] = float(num)
        except ValueError:
            raise SheetError(f"--threshold: '{part}' is not NAME=NUMBER or NUMBER") from None
    return out


def fmt_score(x: Any) -> str:
    if x is None:
        return ""
    f = float(x)
    return str(int(f)) if f.is_integer() else f"{f:.6g}"


# ------------------------------------------------- metric checks -> records


def check_records(
    case_id: str,
    system: str,
    checks: list[Check],
    *,
    rows: str = "case",
    metric: str | None = None,
    critical: Iterable[str] = (),
    label: object = PASS,
    answer: object = None,
    common: dict[str, Any] | None = None,
) -> list[Record]:
    """Records for one case judged by several metric checks (DeepEval, Ragas).

    checks: [{"name", "score", "passed": True | False | None (= error), "flaky": bool}]
    rows='case': one record; pred = error if a check errored, fail if a critical check failed
    (whatever the others say), else pass when every check counted passes. --metric counts one only.
    matters comes from the case (common), not from the critical checks.
    rows='check': one record per check, field = metric name, matters = 1 on critical checks.
    answer: when not None, pred is this answer and label the expected one (answer mode).
    """
    base = dict(common or {})
    crit_names = set(critical)
    if rows == "check":  # the checks of one case form its group (passall: every check holds)
        return [
            record(
                case_id,
                system,
                label,
                ERROR if c["passed"] is None else (PASS if c["passed"] else FAIL),
                field=c["name"],
                score=c["score"],
                error=c["passed"] is None,
                **{**base, "thread": str(case_id), "matters": int(c["name"] in crit_names)},
            )
            for c in checks
        ]
    if rows != "case":
        raise SheetError("--rows must be 'case' or 'check'")
    if metric:
        counted = [c for c in checks if c["name"] == metric]
        if not counted:
            known = ", ".join(sorted({str(c["name"]) for c in checks})) or "none"
            raise SheetError(f"case '{case_id}': no metric '{metric}' (metrics: {known})")
    else:
        counted = [c for c in checks if not c.get("flaky")]
    crit = [c for c in checks if c["name"] in crit_names]
    crit_failed = sum(1 for c in crit if c["passed"] is False)
    if any(c["passed"] is None for c in counted + crit):
        verdict = ERROR
    elif crit_failed or not all(c["passed"] for c in counted):
        verdict = FAIL
    else:
        verdict = PASS
    scores = [float(c["score"]) for c in counted if c["score"] is not None]
    score = scores[0] if metric and scores else (sum(scores) / len(scores) if scores else None)
    # 'matters' stays the case's own flag: metrics usually run on every case, so a critical
    # metric says which failures cost, not which cases (use rows='check' for that)
    if answer is not None:  # answer mode: the metrics only give the score
        return [record(case_id, system, label, answer, score=score, **base)]
    rec = record(case_id, system, label, verdict, score=score, error=verdict == ERROR, **base)
    if crit_names:
        rec["extra"]["critical_failed"] = crit_failed
    return [rec]


# --------------------------------------------------------------------- pivot


def read_matters_file(path: PathLike) -> dict[str, int]:
    """CSV with 'id' and 'matters' columns, or a text file with one id that matters per line."""
    text = Path(path).read_text(encoding="utf-8-sig")
    first = text.splitlines()[0] if text.strip() else ""
    if "," in first and "id" in [c.strip() for c in first.split(",")]:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
        if rows and "matters" not in rows[0]:
            raise SheetError(f"{path}: a CSV matters file needs 'id' and 'matters' columns")
        return {r["id"].strip(): int(truthy(r["matters"])) for r in rows}
    return {line.strip(): 1 for line in text.splitlines() if line.strip() and not line.startswith("#")}


def pivot(
    records: list[Record], repeats: str = "rows", errors: str = "keep", matters_file: PathLike | None = None
) -> tuple[list[str], list[Row], list[str]]:
    """Records -> (fields, rows, notes). One row per case (x check, x repeat when repeats='rows')."""
    notes: list[str] = []
    if not records:
        raise SheetError("no results found in the input")
    if repeats not in ("rows", "columns"):
        raise SheetError("--repeats must be 'rows' or 'columns'")
    multi_repeat = len({r["repeat"] for r in records}) > 1

    def row_key(r: Record) -> str:
        rid = str(r["id"]) + (f"/{r['field']}" if r["field"] else "")
        if multi_repeat and repeats == "rows":
            rid += f"#{r['repeat']}"
        return rid

    def column(r: Record) -> str:
        if multi_repeat and repeats == "columns":
            return f"{r['system']}.r{r['repeat']}"
        return str(r["system"])

    if errors == "skip":
        bad = {row_key(r) for r in records if r["error"]}
        if bad:
            notes.append(
                f"{len(bad)} rows skipped because a system errored on them (--errors skip): "
                + ", ".join(sorted(bad)[:10])
                + (" ..." if len(bad) > 10 else "")
            )
        records = [r for r in records if row_key(r) not in bad]
    elif errors != "keep":
        raise SheetError("--errors must be 'keep' or 'skip'")
    else:
        n_err = sum(1 for r in records if r["error"])
        if n_err:
            notes.append(
                f"{n_err} results are errors: written as pred 'error' (counted as wrong). "
                "Use --errors skip to drop those cases for every system instead."
            )

    rows: dict[str, Row] = {}
    systems: list[str] = []
    extras: list[str] = []
    has: Counter[str] = Counter()
    for r in records:
        key, col = row_key(r), column(r)
        if col not in systems:
            systems.append(col)
        row = rows.setdefault(
            key,
            {
                "id": key,
                "thread": r["thread"] or r["id"],
                "label": r["label"],
                "matters": None,
                "field": r["field"] or "",
                "_base": r["id"],
            },
        )
        if row["label"] != r["label"]:
            raise SheetError(
                f"case '{key}': two different labels ('{row['label']}' and '{r['label']}'). "
                "The files do not describe the same cases with the same expected answer."
            )
        if f"pred.{col}" in row:
            raise SheetError(
                f"case '{key}', system '{col}': two results. Give each file its own name "
                "with --system a,b, or keep repeats apart (repeat index missing?)"
            )
        row[f"pred.{col}"] = r["pred"]
        if r["matters"] is not None:
            row["matters"] = max(row["matters"] or 0, int(r["matters"]))
            has["matters"] += 1
        if r["field"]:
            has["field"] += 1
        for name in ("score", "conf", "acted"):
            if r[name] is not None and r[name] != "":
                row[f"{name}.{col}"] = fmt_score(r[name]) if name != "acted" else str(int(truthy(r[name])))
                has[f"{name}.{col}"] += 1
        for name, value in r["extra"].items():
            c = f"{name}.{col}"
            if c not in extras:
                extras.append(c)
            row[c] = "" if value is None else value

    if matters_file:
        flags = read_matters_file(matters_file)
        for row in rows.values():
            row["matters"] = flags.get(row["_base"], flags.get(row["id"], 0))
        has["matters"] += 1
        unknown = set(flags) - {row["_base"] for row in rows.values()} - set(rows)
        if unknown:
            notes.append(
                f"{len(unknown)} ids in {matters_file} are not in the results, for example '{sorted(unknown)[0]}'"
            )

    fields = ["id", "thread", "label"]
    if has["matters"]:
        fields.append("matters")
        for row in rows.values():
            row["matters"] = row["matters"] or 0
    if has["field"]:
        fields.append("field")
    fields += [f"pred.{s}" for s in systems]
    for name in ("score", "conf", "acted"):
        fields += [f"{name}.{s}" for s in systems if has[f"{name}.{s}"]]
    fields += extras
    out = list(rows.values())
    first_seen: dict[str, int] = {}
    for row in out:
        first_seen.setdefault(row["_base"], len(first_seen))
    out.sort(key=lambda row: first_seen[row["_base"]])  # stable: keeps checks and repeats in file order
    for row in out:
        row.pop("_base")
        for f in fields:
            row.setdefault(f, "")
    missing = [(row["id"], f) for row in out for f in fields if f.startswith("pred.") and row[f] == ""]
    if missing:
        notes.append(
            f"{len(missing)} empty predictions (a system has no result for that case), "
            f"for example case '{missing[0][0]}' in {missing[0][1]}"
        )
    if multi_repeat and repeats == "rows":
        notes.append(
            "repeats are separate rows ('<id>#<repeat>') sharing one thread, so intervals resample "
            "whole cases. Use --repeats columns for one 'pred.<system>.r<k>' column per run "
            "(then: mbyt stability SHEET --runs ...)."
        )
    return fields, out, notes


def convert(
    records_fn: RecordsFn,
    paths: PathLike | Sequence[PathLike],
    systems: str | Sequence[str] | None = None,
    repeats: str = "rows",
    errors: str = "keep",
    matters_file: PathLike | None = None,
    **opts: Any,
) -> tuple[list[str], list[Row], list[str]]:
    """Read one or more result files with an adapter's records() and pivot them."""
    path_list: list[PathLike] = [paths] if isinstance(paths, (str, Path)) else list(paths)
    names = split_list(systems)
    if names and len(names) != len(path_list):
        raise SheetError(f"--system: give one name per input file ({len(path_list)} files, {len(names)} names)")
    all_records: list[Record] = []
    notes: list[str] = []
    for i, path in enumerate(path_list):
        if not Path(path).exists():
            raise FileNotFoundError(f"{path}: no such file")
        recs = records_fn(str(path), notes=notes, **opts)
        if names:
            found = sorted({str(r["system"]) for r in recs})
            if len(found) > 1:
                raise SheetError(
                    f"{path}: holds several systems ({', '.join(found)}); --system can only rename a file with one system"
                )
            for r in recs:
                r["system"] = names[i]
        all_records += recs
    fields, rows, more = pivot(all_records, repeats=repeats, errors=errors, matters_file=matters_file)
    if rows and all(r["label"] == PASS for r in rows):
        more.append(OUTCOME_NOTE)
    return fields, rows, notes + more


def to_rows(records_fn: RecordsFn, paths: PathLike | Sequence[PathLike], **opts: Any) -> tuple[list[str], list[Row]]:
    """(fields, rows) of a label sheet; the notes convert() prints are dropped."""
    fields, rows, _ = convert(records_fn, paths, **opts)
    return fields, rows
