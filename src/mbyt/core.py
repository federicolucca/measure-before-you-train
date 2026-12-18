"""Loading the label sheet, measuring, deciding."""

from __future__ import annotations

import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypedDict

from . import __version__
from .stats import Statistic, cluster_bootstrap, weighted_mean

TRUE = {"1", "true", "yes", "y", "x"}
FALSE = {"0", "false", "no", "n", ""}

Row = dict[str, Any]
"""One row of a sheet: column name -> value (strings when read from a file)."""


class SheetError(ValueError):
    """The label sheet is not usable as it is."""


class Sheet(TypedDict):
    """A checked label sheet, column by column, ready for measuring."""

    ids: list[str]
    groups: list[str]
    labels: list[str]
    weights: list[float]
    matters: list[int] | None
    pred: dict[str, list[str]]
    acted: dict[str, list[int]]
    columns: dict[str, list[str]]


def _flag(value: str, column: str, row_id: str) -> int:
    v = (value or "").strip().lower()
    if v in TRUE:
        return 1
    if v in FALSE:
        return 0
    raise SheetError(f"row {row_id}: column '{column}' must be 0 or 1, found '{value}'")


def read_csv(path: str | Path) -> tuple[list[str], list[Row]]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise SheetError(f"{path}: empty file")
        return list(reader.fieldnames), list(reader)


def write_csv(path: str | Path, fields: list[str], rows: Iterable[Row]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def cell(value: object) -> str:
    """A value from JSON or a data frame, as the text a CSV cell would hold.

    None and NaN become empty; a float that is a whole number loses its '.0' (data frames turn
    integer columns with gaps into floats); everything else goes through str().
    """
    if value is None:
        return ""
    if isinstance(value, float):
        if value != value:  # NaN
            return ""
        if value.is_integer():
            return str(int(value))
    return str(value)


def normalise_rows(records: Iterable[object], source: str) -> tuple[list[str], list[Row]]:
    """Records (mappings) -> (columns in order of first appearance, rows of strings with every column)."""
    fields: list[str] = []
    seen: set[str] = set()
    raw: list[dict[str, object]] = []
    for k, record in enumerate(records):
        if not isinstance(record, Mapping):
            raise SheetError(f"{source}: record {k + 1} is not an object with named columns")
        named = {str(key): value for key, value in record.items()}
        raw.append(named)
        for name in named:
            if name not in seen:
                seen.add(name)
                fields.append(name)
    rows = [{f: cell(r.get(f)) for f in fields} for r in raw]
    return fields, rows


def read_rows(path: str | Path) -> tuple[list[str], list[Row]]:
    """Reads a sheet from CSV, JSON (a list of objects) or JSON Lines (one object per line)."""
    suffix = Path(path).suffix.lower()
    if suffix == ".jsonl":
        text = Path(path).read_text(encoding="utf-8-sig")
        records = [json.loads(line) for line in text.splitlines() if line.strip()]
        if not records:
            raise SheetError(f"{path}: empty file")
        return normalise_rows(records, str(path))
    if suffix == ".json":
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        if isinstance(data, dict) and isinstance(data.get("rows"), list):
            data = data["rows"]
        if not isinstance(data, list):
            raise SheetError(f"{path}: expected a list of objects (one per case)")
        if not data:
            raise SheetError(f"{path}: empty file")
        return normalise_rows(data, str(path))
    return read_csv(path)


def load_sheet(path: str | Path) -> Sheet:
    """Read a label sheet (CSV, JSON or JSONL) and check it. Returns columns ready for measuring."""
    fields, rows = read_rows(path)
    return sheet_from_rows(fields, rows, str(path))


def sheet_from_rows(fields: list[str], rows: list[Row], source: str) -> Sheet:
    """Check rows read from anywhere; 'source' names them in error messages."""
    for needed in ("id", "label"):
        if needed not in fields:
            raise SheetError(f"{source}: missing required column '{needed}'")
    systems = [f[len("pred.") :] for f in fields if f.startswith("pred.")]
    if not systems:
        raise SheetError(
            f"{source}: no 'pred.<system>' column found: nothing to measure; "
            f"found columns: {', '.join(fields)}; expected e.g. 'pred.agent'"
        )
    if not rows:
        raise SheetError(f"{source}: no rows")
    ids = [r["id"].strip() for r in rows]
    duplicated = [i for i, c in Counter(ids).items() if c > 1]
    if duplicated:
        raise SheetError(f"{source}: duplicated ids, for example '{duplicated[0]}'")
    unlabelled = [r["id"] for r in rows if not (r["label"] or "").strip()]
    if unlabelled:
        raise SheetError(
            f"{source}: {len(unlabelled)} rows have no label, for example id '{unlabelled[0]}'. "
            "Label every row, or delete the rows you decided to exclude and say so in the result page."
        )
    sheet: Sheet = {
        "ids": ids,
        "groups": [(r.get("thread") or "").strip() or r["id"].strip() for r in rows],
        "labels": [r["label"].strip() for r in rows],
        "weights": [],
        "matters": None,
        "pred": {},
        "acted": {},
        "columns": {f: [(r.get(f) or "").strip() for r in rows] for f in fields},
    }
    for r in rows:
        raw = (r.get("weight") or "").strip()
        try:
            w = float(raw) if raw else 1.0
        except ValueError:
            raise SheetError(f"row {r['id']}: weight '{raw}' is not a number") from None
        if w <= 0:
            raise SheetError(f"row {r['id']}: weight must be positive")
        sheet["weights"].append(w)
    if "matters" in fields:
        sheet["matters"] = [_flag(r["matters"], "matters", r["id"]) for r in rows]
    for name in systems:
        sheet["pred"][name] = [(r[f"pred.{name}"] or "").strip() for r in rows]
        if f"acted.{name}" in fields:
            sheet["acted"][name] = [_flag(r[f"acted.{name}"], f"acted.{name}", r["id"]) for r in rows]
    return sheet


def fingerprint(sheet: Sheet) -> str:
    """Identifies the labelled sample: same cases, same labels, same 'matters' flags."""
    matters = sheet["matters"] or [0] * len(sheet["ids"])
    lines = sorted(f"{i}\t{lab}\t{m}" for i, lab, m in zip(sheet["ids"], sheet["labels"], matters))
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:16]


def file_hash(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------- expectations


def lock_expectations(path: str | Path) -> dict[str, str]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    _check_expectations(data)
    lock = {
        "file": Path(path).name,
        "sha256": file_hash(path),
        "locked_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    Path(str(path) + ".lock").write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    return lock


def _check_expectations(data: dict[str, Any]) -> None:
    if not isinstance(data, dict) or "system" not in data:
        raise SheetError("expectations: say which system you are judging ('system')")
    for item in data.get("expectations", []):
        if item.get("metric") not in METRICS:
            raise SheetError(f"expectations: unknown metric '{item.get('metric')}'. Known: {', '.join(METRICS)}")
        if item.get("op") not in OPS:
            raise SheetError(f"expectations: unknown operator '{item.get('op')}'. Known: {', '.join(OPS)}")


def load_expectations(path: str | Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Returns (expectations, preregistration status)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    _check_expectations(data)
    lock_path = Path(str(path) + ".lock")
    status: dict[str, Any] = {"locked": False, "locked_at_utc": None, "note": "expectations were never locked"}
    if lock_path.exists():
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        if lock.get("sha256") == file_hash(path):
            status = {"locked": True, "locked_at_utc": lock.get("locked_at_utc"), "note": "unchanged since the lock"}
        else:
            status = {
                "locked": False,
                "locked_at_utc": lock.get("locked_at_utc"),
                "note": "expectations were edited after the lock",
            }
    return data, status


METRICS = ("accuracy", "diff_vs_baseline", "missed_costly", "missed_costly_rate", "false_alarms")
OPS: dict[str, Callable[[float, float], bool]] = {
    ">=": lambda a, b: a >= b,
    ">": lambda a, b: a > b,
    "<=": lambda a, b: a <= b,
    "<": lambda a, b: a < b,
}

# Stable machine codes for the decision. The outcome text is for people and is kept as printed.
DECISION_CODES = {
    "SHIP, AND RE-MEASURE ON CHANGE": "ship",
    "FIX AND RE-MEASURE": "fix",
    "not shown": "not_shown",
    "worse": "worse",
    "UNDECIDED": "undecided",
}


# --------------------------------------------------------------------- measure


def _majority(labels: list[str], weights: list[float]) -> tuple[str, dict[str, float]]:
    class_weight: dict[str, float] = defaultdict(float)
    for lab, w in zip(labels, weights):
        class_weight[lab] += w
    return max(sorted(class_weight), key=lambda k: class_weight[k]), class_weight


def _accuracy(hits: list[float], weights: list[float]) -> Statistic:
    return lambda rows: weighted_mean([hits[i] for i in rows], [weights[i] for i in rows])


def _difference(hits: list[float], base: list[float], weights: list[float]) -> Statistic:
    return lambda rows: weighted_mean([hits[i] - base[i] for i in rows], [weights[i] for i in rows])


def _missed_rate(miss: list[float], matters: list[int], weights: list[float]) -> Statistic:
    def rate(rows: list[int]) -> float | None:
        picked = [i for i in rows if matters[i]]
        if not picked:
            return None
        return weighted_mean([miss[i] for i in picked], [weights[i] for i in picked])

    return rate


def _value(stat: Statistic, rows: list[int]) -> float:
    value = stat(rows)
    return float("nan") if value is None else value


def measure(
    sheet: Sheet,
    expectations: dict[str, Any] | None = None,
    prereg: dict[str, Any] | None = None,
    n_boot: int = 2000,
    seed: int = 0,
    vs: str | None = None,
) -> dict[str, Any]:
    """vs: name of a system on the sheet to use as the competitor instead of 'always the most common label'
    (for tasks where the answer is a value, not a class: the competitor is then a rule that reads the input)."""
    labels, weights, groups = sheet["labels"], sheet["weights"], sheet["groups"]
    if vs is not None and vs not in sheet["pred"]:
        raise SheetError(f"--vs: the sheet has no system '{vs}'. Known: {', '.join(sheet['pred'])}")
    n = len(labels)
    matters = sheet["matters"]

    majority, class_weight = _majority(labels, weights)
    total_w = sum(weights)
    if vs is None:
        base_hit = [1.0 if lab == majority else 0.0 for lab in labels]
    else:
        base_hit = [1.0 if p == lab else 0.0 for p, lab in zip(sheet["pred"][vs], labels)]

    stats: dict[str, Statistic] = {"baseline": _accuracy(base_hit, weights)}
    hits: dict[str, list[float]] = {}
    miss: dict[str, list[float]] = {}
    for name, pred in sheet["pred"].items():
        hits[name] = [1.0 if p == lab else 0.0 for p, lab in zip(pred, labels)]
        stats[f"acc:{name}"] = _accuracy(hits[name], weights)
        stats[f"diff:{name}"] = _difference(hits[name], base_hit, weights)
        if matters is not None:
            if name in sheet["acted"]:
                miss[name] = [1.0 - a for a in sheet["acted"][name]]
            else:
                miss[name] = [1.0 - h for h in hits[name]]
            stats[f"miss:{name}"] = _missed_rate(miss[name], matters, weights)

    cis = cluster_bootstrap(groups, weights, {}, stats, n_boot=n_boot, seed=seed)
    everything = list(range(n))

    classes = {k: round(v / total_w, 4) for k, v in sorted(class_weight.items(), key=lambda kv: -kv[1])}
    result: dict[str, Any] = {
        "kit_version": __version__,
        "measured_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sample": {
            "cases": n,
            "groups": len(set(groups)),
            "weighted": any(abs(w - weights[0]) > 1e-12 for w in weights),
            "fingerprint": fingerprint(sheet),
            "classes": classes,
        },
        "bootstrap": {"resamples": n_boot, "seed": seed, "unit": "group"},
        "baseline": {
            "always_answers": majority if vs is None else None,
            "system": vs,
            "accuracy": round(_value(stats["baseline"], everything), 4),
            "ci95": [round(x, 4) for x in cis["baseline"]],
        },
        "systems": {},
    }

    for name in sheet["pred"]:
        diff_ci = cis[f"diff:{name}"]
        entry: dict[str, Any] = {
            "accuracy": round(_value(stats[f"acc:{name}"], everything), 4),
            "ci95": [round(x, 4) for x in cis[f"acc:{name}"]],
            "diff_vs_baseline": round(_value(stats[f"diff:{name}"], everything), 4),
            "diff_ci95": [round(x, 4) for x in diff_ci],
            "beats_baseline": diff_ci[0] > 0,
            "costly": None,
        }
        per_class = {}
        for lab in classes:
            idx = [i for i in everything if labels[i] == lab]
            per_class[lab] = {"cases": len(idx), "correct": int(sum(hits[name][i] for i in idx))}
        entry["per_class"] = per_class
        if matters is not None:
            idx = [i for i in everything if matters[i]]
            costly: dict[str, Any] = {
                "cases_that_matter": len(idx),
                "missed": int(sum(miss[name][i] for i in idx)),
                "missed_rate": round(_value(stats[f"miss:{name}"], everything), 4) if idx else None,
                "ci95": [round(x, 4) for x in cis[f"miss:{name}"]] if idx else None,
                "missed_ids": [sheet["ids"][i] for i in idx if miss[name][i]],
                "definition": (
                    "the system did not act"
                    if name in sheet["acted"]
                    else "the system's answer was wrong (no 'acted' column)"
                ),
                "false_alarms": None,
                "cases_that_do_not_matter": n - len(idx),
            }
            if name in sheet["acted"]:
                costly["false_alarms"] = int(sum(sheet["acted"][name][i] for i in everything if not matters[i]))
            entry["costly"] = costly
        result["systems"][name] = entry

    if expectations is not None:
        result["judged_system"] = expectations["system"]
        result["preregistration"] = prereg or {"locked": False, "locked_at_utc": None, "note": "not checked"}
        result["expectations"] = check_expectations(result, expectations)
        result["decision"] = decide(result, expectations)
    return result


def _metric_value(entry: dict[str, Any], metric: str) -> Any:
    if metric == "accuracy":
        return entry["accuracy"]
    if metric == "diff_vs_baseline":
        return entry["diff_vs_baseline"]
    if entry["costly"] is None:
        return None
    return {
        "missed_costly": entry["costly"]["missed"],
        "missed_costly_rate": entry["costly"]["missed_rate"],
        "false_alarms": entry["costly"]["false_alarms"],
    }[metric]


def check_expectations(result: dict[str, Any], expectations: dict[str, Any]) -> list[dict[str, Any]]:
    name = expectations["system"]
    if name not in result["systems"]:
        raise SheetError(f"expectations judge system '{name}', but the sheet has: {', '.join(result['systems'])}")
    entry = result["systems"][name]
    out = []
    for item in expectations.get("expectations", []):
        observed = _metric_value(entry, item["metric"])
        if observed is None:
            verdict = "not measurable (no 'matters' or 'acted' column)"
        else:
            verdict = "confirmed" if OPS[item["op"]](observed, item["value"]) else "refuted"
        out.append(
            {
                "id": item.get("id", ""),
                "expected": f"{item['metric']} {item['op']} {item['value']}",
                "observed": observed,
                "verdict": verdict,
                "why": item.get("why", ""),
            }
        )
    return out


def decide(result: dict[str, Any], expectations: dict[str, Any]) -> dict[str, str]:
    """The decision, with a stable machine 'code' next to the outcome printed for people."""
    decision = _decide(result, expectations)
    decision["code"] = DECISION_CODES[decision["outcome"]]
    return decision


def _decide(result: dict[str, Any], expectations: dict[str, Any]) -> dict[str, str]:
    """Three outcomes. The order of the questions is the protocol."""
    name = expectations["system"]
    entry = result["systems"][name]
    limit = expectations.get("max_missed_costly")
    if not entry["beats_baseline"]:
        low, high = entry["diff_ci95"]
        rival = (
            f"the competitor '{result['baseline']['system']}'"
            if result["baseline"].get("system")
            else f"a competitor that reads nothing and always answers '{result['baseline']['always_answers']}'"
        )
        interval = f"the 95% interval of the difference ({low:+.3f} to {high:+.3f})"
        if high < 0:
            return {
                "outcome": "worse",
                "reason": f"'{name}' is worse than {rival}: {interval} lies entirely below zero.",
            }
        return {
            "outcome": "not shown",
            "reason": f"'{name}' is not shown to beat {rival}: {interval} includes zero or is below it.",
        }
    if entry["costly"] is None:
        return {
            "outcome": "UNDECIDED",
            "reason": "the sheet has no 'matters' column: the mistakes that cost were not looked at separately.",
        }
    if limit is None:
        return {
            "outcome": "UNDECIDED",
            "reason": "no 'max_missed_costly' was written down before looking, "
            "so there is nothing to judge the misses against.",
        }
    missed, of = entry["costly"]["missed"], entry["costly"]["cases_that_matter"]
    alarms, alarm_limit = entry["costly"]["false_alarms"], expectations.get("max_false_alarms")
    if alarm_limit is not None and alarms is not None and alarms > alarm_limit and missed <= limit:
        return {
            "outcome": "FIX AND RE-MEASURE",
            "reason": (
                f"'{name}' stays within the limit on misses ({missed} of {of}, limit {limit}) but acted on "
                f"{alarms} cases that did not matter; the limit written in advance was {alarm_limit}."
            ),
        }
    if missed > limit:
        return {
            "outcome": "FIX AND RE-MEASURE",
            "reason": f"'{name}' beats the dumb competitor but missed {missed} of {of} cases that matter; "
            f"the limit written in advance was {limit}.",
        }
    return {
        "outcome": "SHIP, AND RE-MEASURE ON CHANGE",
        "reason": f"'{name}' beats the dumb competitor and missed {missed} of {of} cases that matter; "
        f"the limit written in advance was {limit}.",
    }


# --------------------------------------------------------------------- compare


def compare_results(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Two results side by side: same sample?, accuracy and costly misses of every system, decisions."""
    systems = {}
    for name in sorted(set(old["systems"]) | set(new["systems"])):
        o, n = old["systems"].get(name), new["systems"].get(name)
        systems[name] = {
            "accuracy_before": o["accuracy"] if o else None,
            "accuracy_after": n["accuracy"] if n else None,
            "missed_before": o["costly"]["missed"] if o and o["costly"] else None,
            "missed_after": n["costly"]["missed"] if n and n["costly"] else None,
        }
    both = "decision" in old and "decision" in new
    return {
        "same_sample": old["sample"]["fingerprint"] == new["sample"]["fingerprint"],
        "fingerprint_before": old["sample"]["fingerprint"],
        "fingerprint_after": new["sample"]["fingerprint"],
        "systems": systems,
        "decision_before": old["decision"]["outcome"] if both else None,
        "decision_after": new["decision"]["outcome"] if both else None,
    }


# ---------------------------------------------------------------------- sample


def draw_sample(rows: list[Row], n: int, stratify: str | None, min_per_stratum: int, seed: int) -> list[Row]:
    """Random sample of rows; optional floor per stratum, with weights to undo the oversampling."""
    rng = random.Random(seed)
    if n >= len(rows):
        picked = list(rows)
        for r in picked:
            r["weight"] = "1"
        return picked
    if not stratify:
        picked = rng.sample(rows, n)
        for r in picked:
            r["weight"] = "1"
        return picked
    strata: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        strata[(r.get(stratify) or "").strip()].append(r)
    alloc = {}
    for key, members in strata.items():
        proportional = round(n * len(members) / len(rows))
        alloc[key] = min(len(members), max(proportional, min_per_stratum))
    picked = []
    for key in sorted(strata):
        chosen = rng.sample(strata[key], alloc[key])
        for r in chosen:
            r["_w"] = len(strata[key]) / alloc[key]
        picked.extend(chosen)
    mean_w = sum(r["_w"] for r in picked) / len(picked)
    for r in picked:
        r["weight"] = f"{r.pop('_w') / mean_w:.4f}"
    rng.shuffle(picked)
    return picked


# -------------------------------------------------------------------- breakdown


def breakdown(
    sheet: Sheet, column: str, n_boot: int = 2000, seed: int = 0, vs: str | None = None
) -> list[dict[str, Any]]:
    """Accuracy of every system, and of the competitor, inside each value of a column (for example the field)."""
    if column not in sheet["columns"]:
        raise SheetError(f"--by: the sheet has no column '{column}'")
    values = sheet["columns"][column]
    labels, weights, groups = sheet["labels"], sheet["weights"], sheet["groups"]
    majority, _ = _majority(labels, weights)
    hits = {name: [1.0 if p == lab else 0.0 for p, lab in zip(pred, labels)] for name, pred in sheet["pred"].items()}
    if vs is None:
        base_name, base_hit = f"dumb: always {majority}", [1.0 if lab == majority else 0.0 for lab in labels]
    else:
        base_name, base_hit = f"dumb: {vs}", hits[vs]
    out = []
    for value in sorted(set(values)):
        idx = [i for i, v in enumerate(values) if v == value]
        sub_groups = [groups[i] for i in idx]
        sub_w = [weights[i] for i in idx]
        local = {name: [h[i] for i in idx] for name, h in hits.items()}
        local_base = [base_hit[i] for i in idx]

        stats: dict[str, Statistic] = {"base": _accuracy(local_base, sub_w)}
        for name, h in local.items():
            stats[f"acc:{name}"] = _accuracy(h, sub_w)
            stats[f"diff:{name}"] = _difference(h, local_base, sub_w)
        cis = cluster_bootstrap(sub_groups, sub_w, {}, stats, n_boot=n_boot, seed=seed)
        everything = list(range(len(idx)))
        entry: dict[str, Any] = {
            "group": value,
            "cases": len(idx),
            "baseline": {
                "name": base_name,
                "accuracy": round(_value(stats["base"], everything), 4),
                "ci95": [round(x, 4) for x in cis["base"]],
            },
            "systems": {},
        }
        for name in local:
            d = cis[f"diff:{name}"]
            entry["systems"][name] = {
                "accuracy": round(_value(stats[f"acc:{name}"], everything), 4),
                "ci95": [round(x, 4) for x in cis[f"acc:{name}"]],
                "diff_vs_baseline": round(_value(stats[f"diff:{name}"], everything), 4),
                "diff_ci95": [round(x, 4) for x in d],
                "beats_baseline": d[0] > 0,
            }
        out.append(entry)
    return out
