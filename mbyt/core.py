"""Loading the label sheet, measuring, deciding."""
from __future__ import annotations

import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .stats import cluster_bootstrap, weighted_mean

TRUE = {"1", "true", "yes", "y", "x"}
FALSE = {"0", "false", "no", "n", ""}


class SheetError(ValueError):
    """The label sheet is not usable as it is."""


def _flag(value: str, column: str, row_id: str) -> int:
    v = (value or "").strip().lower()
    if v in TRUE:
        return 1
    if v in FALSE:
        return 0
    raise SheetError(f"row {row_id}: column '{column}' must be 0 or 1, found '{value}'")


def read_csv(path: str | Path) -> tuple[list[str], list[dict]]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise SheetError(f"{path}: empty file")
        return list(reader.fieldnames), list(reader)


def write_csv(path: str | Path, fields: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def load_sheet(path: str | Path) -> dict:
    """Read a label sheet and check it. Returns columns ready for measuring."""
    fields, rows = read_csv(path)
    for needed in ("id", "label"):
        if needed not in fields:
            raise SheetError(f"{path}: missing required column '{needed}'")
    systems = [f[len("pred."):] for f in fields if f.startswith("pred.")]
    if not systems:
        raise SheetError(f"{path}: no 'pred.<system>' column found: nothing to measure")
    if not rows:
        raise SheetError(f"{path}: no rows")
    ids = [r["id"].strip() for r in rows]
    duplicated = [i for i, c in Counter(ids).items() if c > 1]
    if duplicated:
        raise SheetError(f"{path}: duplicated ids, for example '{duplicated[0]}'")
    unlabelled = [r["id"] for r in rows if not (r["label"] or "").strip()]
    if unlabelled:
        raise SheetError(f"{path}: {len(unlabelled)} rows have no label, for example id '{unlabelled[0]}'. "
                         "Label every row, or delete the rows you decided to exclude and say so in the result page.")
    sheet = {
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


def fingerprint(sheet: dict) -> str:
    """Identifies the labelled sample: same cases, same labels, same 'matters' flags."""
    matters = sheet["matters"] or [0] * len(sheet["ids"])
    lines = sorted(f"{i}\t{lab}\t{m}" for i, lab, m in zip(sheet["ids"], sheet["labels"], matters))
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:16]


def file_hash(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------- expectations

def lock_expectations(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    _check_expectations(data)
    lock = {
        "file": Path(path).name,
        "sha256": file_hash(path),
        "locked_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    Path(str(path) + ".lock").write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    return lock


def _check_expectations(data: dict) -> None:
    if "system" not in data:
        raise SheetError("expectations: say which system you are judging ('system')")
    for item in data.get("expectations", []):
        if item.get("metric") not in METRICS:
            raise SheetError(f"expectations: unknown metric '{item.get('metric')}'. Known: {', '.join(METRICS)}")
        if item.get("op") not in OPS:
            raise SheetError(f"expectations: unknown operator '{item.get('op')}'. Known: {', '.join(OPS)}")


def load_expectations(path: str | Path) -> tuple[dict, dict]:
    """Returns (expectations, preregistration status)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    _check_expectations(data)
    lock_path = Path(str(path) + ".lock")
    status = {"locked": False, "locked_at_utc": None, "note": "expectations were never locked"}
    if lock_path.exists():
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        if lock.get("sha256") == file_hash(path):
            status = {"locked": True, "locked_at_utc": lock.get("locked_at_utc"), "note": "unchanged since the lock"}
        else:
            status = {"locked": False, "locked_at_utc": lock.get("locked_at_utc"),
                      "note": "expectations were edited after the lock"}
    return data, status


METRICS = ("accuracy", "diff_vs_baseline", "missed_costly", "missed_costly_rate", "false_alarms")
OPS = {
    ">=": lambda a, b: a >= b,
    ">": lambda a, b: a > b,
    "<=": lambda a, b: a <= b,
    "<": lambda a, b: a < b,
}


# --------------------------------------------------------------------- measure

def measure(sheet: dict, expectations: dict | None = None, prereg: dict | None = None,
            n_boot: int = 2000, seed: int = 0, vs: str | None = None) -> dict:
    """vs: name of a system on the sheet to use as the competitor instead of 'always the most common label'
    (for tasks where the answer is a value, not a class: the competitor is then a rule that reads the input)."""
    labels, weights, groups = sheet["labels"], sheet["weights"], sheet["groups"]
    if vs is not None and vs not in sheet["pred"]:
        raise SheetError(f"--vs: the sheet has no system '{vs}'. Known: {', '.join(sheet['pred'])}")
    n = len(labels)

    class_weight: dict[str, float] = defaultdict(float)
    for lab, w in zip(labels, weights):
        class_weight[lab] += w
    total_w = sum(weights)
    majority = max(sorted(class_weight), key=lambda k: class_weight[k])
    if vs is None:
        base_hit = [1.0 if lab == majority else 0.0 for lab in labels]
    else:
        base_hit = [1.0 if p == lab else 0.0 for p, lab in zip(sheet["pred"][vs], labels)]

    def acc_of(hits):
        return lambda rows: weighted_mean([hits[i] for i in rows], [weights[i] for i in rows])

    stats = {"baseline": acc_of(base_hit)}
    hits: dict[str, list[float]] = {}
    miss: dict[str, list[float]] = {}
    for name, pred in sheet["pred"].items():
        hits[name] = [1.0 if p == lab else 0.0 for p, lab in zip(pred, labels)]
        stats[f"acc:{name}"] = acc_of(hits[name])
        stats[f"diff:{name}"] = (lambda h: lambda rows: (
            weighted_mean([h[i] - base_hit[i] for i in rows], [weights[i] for i in rows])))(hits[name])
        if sheet["matters"] is not None:
            if name in sheet["acted"]:
                miss[name] = [1.0 - a for a in sheet["acted"][name]]
            else:
                miss[name] = [1.0 - h for h in hits[name]]

            def missed_rate(rows, m=miss[name]):
                picked = [i for i in rows if sheet["matters"][i]]
                if not picked:
                    return None
                return weighted_mean([m[i] for i in picked], [weights[i] for i in picked])
            stats[f"miss:{name}"] = missed_rate

    cis = cluster_bootstrap(groups, weights, {}, stats, n_boot=n_boot, seed=seed)
    everything = list(range(n))

    result = {
        "kit_version": __version__,
        "measured_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sample": {
            "cases": n,
            "groups": len(set(groups)),
            "weighted": any(abs(w - weights[0]) > 1e-12 for w in weights),
            "fingerprint": fingerprint(sheet),
            "classes": {k: round(v / total_w, 4) for k, v in sorted(class_weight.items(), key=lambda kv: -kv[1])},
        },
        "bootstrap": {"resamples": n_boot, "seed": seed, "unit": "group"},
        "baseline": {
            "always_answers": majority if vs is None else None,
            "system": vs,
            "accuracy": round(stats["baseline"](everything), 4),
            "ci95": [round(x, 4) for x in cis["baseline"]],
        },
        "systems": {},
    }

    for name in sheet["pred"]:
        diff_ci = cis[f"diff:{name}"]
        entry = {
            "accuracy": round(stats[f"acc:{name}"](everything), 4),
            "ci95": [round(x, 4) for x in cis[f"acc:{name}"]],
            "diff_vs_baseline": round(stats[f"diff:{name}"](everything), 4),
            "diff_ci95": [round(x, 4) for x in diff_ci],
            "beats_baseline": diff_ci[0] > 0,
            "costly": None,
        }
        per_class = {}
        for lab in result["sample"]["classes"]:
            idx = [i for i in everything if labels[i] == lab]
            per_class[lab] = {"cases": len(idx), "correct": int(sum(hits[name][i] for i in idx))}
        entry["per_class"] = per_class
        if sheet["matters"] is not None:
            idx = [i for i in everything if sheet["matters"][i]]
            entry["costly"] = {
                "cases_that_matter": len(idx),
                "missed": int(sum(miss[name][i] for i in idx)),
                "missed_rate": round(stats[f"miss:{name}"](everything), 4) if idx else None,
                "ci95": [round(x, 4) for x in cis[f"miss:{name}"]] if idx else None,
                "missed_ids": [sheet["ids"][i] for i in idx if miss[name][i]],
                "definition": ("the system did not act" if name in sheet["acted"]
                               else "the system's answer was wrong (no 'acted' column)"),
                "false_alarms": None,
                "cases_that_do_not_matter": n - len(idx),
            }
            if name in sheet["acted"]:
                entry["costly"]["false_alarms"] = int(sum(
                    sheet["acted"][name][i] for i in everything if not sheet["matters"][i]))
        result["systems"][name] = entry

    if expectations is not None:
        result["judged_system"] = expectations["system"]
        result["preregistration"] = prereg or {"locked": False, "locked_at_utc": None, "note": "not checked"}
        result["expectations"] = check_expectations(result, expectations)
        result["decision"] = decide(result, expectations)
    return result


def _metric_value(entry: dict, metric: str):
    if metric == "accuracy":
        return entry["accuracy"]
    if metric == "diff_vs_baseline":
        return entry["diff_vs_baseline"]
    if entry["costly"] is None:
        return None
    return {"missed_costly": entry["costly"]["missed"], "missed_costly_rate": entry["costly"]["missed_rate"],
            "false_alarms": entry["costly"]["false_alarms"]}[metric]


def check_expectations(result: dict, expectations: dict) -> list[dict]:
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
        out.append({"id": item.get("id", ""), "expected": f"{item['metric']} {item['op']} {item['value']}",
                    "observed": observed, "verdict": verdict, "why": item.get("why", "")})
    return out


def decide(result: dict, expectations: dict) -> dict:
    """Three outcomes. The order of the questions is the protocol."""
    name = expectations["system"]
    entry = result["systems"][name]
    limit = expectations.get("max_missed_costly")
    if not entry["beats_baseline"]:
        low, high = entry["diff_ci95"]
        rival = (f"the competitor '{result['baseline']['system']}'" if result["baseline"].get("system")
                 else f"a competitor that reads nothing and always answers '{result['baseline']['always_answers']}'")
        interval = f"the 95% interval of the difference ({low:+.3f} to {high:+.3f})"
        if high < 0:
            return {"outcome": "worse",
                    "reason": f"'{name}' is worse than {rival}: {interval} lies entirely below zero."}
        return {"outcome": "not shown",
                "reason": f"'{name}' is not shown to beat {rival}: {interval} includes zero or is below it."}
    if entry["costly"] is None:
        return {"outcome": "UNDECIDED",
                "reason": "the sheet has no 'matters' column: the mistakes that cost were not looked at separately."}
    if limit is None:
        return {"outcome": "UNDECIDED",
                "reason": "no 'max_missed_costly' was written down before looking, so there is nothing to judge the misses against."}
    missed, of = entry["costly"]["missed"], entry["costly"]["cases_that_matter"]
    alarms, alarm_limit = entry["costly"]["false_alarms"], expectations.get("max_false_alarms")
    if alarm_limit is not None and alarms is not None and alarms > alarm_limit and missed <= limit:
        return {"outcome": "FIX AND RE-MEASURE",
                "reason": (f"'{name}' stays within the limit on misses ({missed} of {of}, limit {limit}) but acted on "
                           f"{alarms} cases that did not matter; the limit written in advance was {alarm_limit}.")}
    if missed > limit:
        return {"outcome": "FIX AND RE-MEASURE",
                "reason": f"'{name}' beats the dumb competitor but missed {missed} of {of} cases that matter; the limit written in advance was {limit}."}
    return {"outcome": "SHIP, AND RE-MEASURE ON CHANGE",
            "reason": f"'{name}' beats the dumb competitor and missed {missed} of {of} cases that matter; the limit written in advance was {limit}."}


# ---------------------------------------------------------------------- sample

def draw_sample(rows: list[dict], n: int, stratify: str | None, min_per_stratum: int, seed: int) -> list[dict]:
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
    strata: dict[str, list[dict]] = defaultdict(list)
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

def breakdown(sheet: dict, column: str, n_boot: int = 2000, seed: int = 0, vs: str | None = None) -> list[dict]:
    """Accuracy of every system, and of the competitor, inside each value of a column (for example the field)."""
    if column not in sheet["columns"]:
        raise SheetError(f"--by: the sheet has no column '{column}'")
    values = sheet["columns"][column]
    labels, weights, groups = sheet["labels"], sheet["weights"], sheet["groups"]
    class_weight: dict[str, float] = defaultdict(float)
    for lab, w in zip(labels, weights):
        class_weight[lab] += w
    majority = max(sorted(class_weight), key=lambda k: class_weight[k])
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

        def acc(h):
            return lambda rows: weighted_mean([h[i] for i in rows], [sub_w[i] for i in rows])

        def diff(h):
            return lambda rows: weighted_mean([h[i] - local_base[i] for i in rows], [sub_w[i] for i in rows])
        stats = {"base": acc(local_base)}
        for name, h in local.items():
            stats[f"acc:{name}"], stats[f"diff:{name}"] = acc(h), diff(h)
        cis = cluster_bootstrap(sub_groups, sub_w, {}, stats, n_boot=n_boot, seed=seed)
        everything = list(range(len(idx)))
        entry = {"group": value, "cases": len(idx), "baseline": {
            "name": base_name, "accuracy": round(stats["base"](everything), 4), "ci95": [round(x, 4) for x in cis["base"]]},
            "systems": {}}
        for name in local:
            d = cis[f"diff:{name}"]
            entry["systems"][name] = {
                "accuracy": round(stats[f"acc:{name}"](everything), 4),
                "ci95": [round(x, 4) for x in cis[f"acc:{name}"]],
                "diff_vs_baseline": round(stats[f"diff:{name}"](everything), 4),
                "diff_ci95": [round(x, 4) for x in d],
                "beats_baseline": d[0] > 0,
            }
        out.append(entry)
    return out
