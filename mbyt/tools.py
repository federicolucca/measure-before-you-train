"""The tools around the core measurement. Standard library only.

dumb         competitors that do not read the input
threshold    a decision threshold chosen for a written cost, judged on cases it did not see
calibration  does the system's confidence say anything?
stability    same question twice, same answer?
agree        agreement between annotators
"""
from __future__ import annotations

import random
from collections import Counter

from .core import SheetError, _flag
from .stats import cohen_kappa, percentile, wilson


# ------------------------------------------------------------------------ dumb

def add_dumb(fields: list[str], rows: list[dict], key: str | None = None, seed: int = 0) -> list[str]:
    """Adds competitors that never look at the input. Returns the names added.

    majority  always the most common label of the sheet
    random    a label drawn uniformly among the labels of the sheet
    memory    the right answer of the previous case with the same key (sender, customer,
              document type); the majority label when the key is new. Needs --key.
              It uses earlier labels, as a person who remembers the last decision would.
    """
    labels = [(r.get("label") or "").strip() for r in rows]
    if not all(labels):
        raise SheetError("every row needs a label before the dumb competitors can be added")
    counts = Counter(labels)
    majority = max(sorted(counts), key=lambda k: counts[k])
    classes = sorted(counts)
    rng = random.Random(seed)
    added = ["dumb_majority", "dumb_random"]
    for r in rows:
        r["pred.dumb_majority"] = majority
        r["pred.dumb_random"] = rng.choice(classes)
    if key:
        if key not in fields:
            raise SheetError(f"no column '{key}' to use as key for the memory competitor")
        last: dict[str, str] = {}
        for r, lab in zip(rows, labels):
            k = (r.get(key) or "").strip()
            r["pred.dumb_memory"] = last.get(k, majority)
            last[k] = lab
        added.append("dumb_memory")
    for name in added:
        if f"pred.{name}" not in fields:
            fields.append(f"pred.{name}")
    return added


# ------------------------------------------------------------------- threshold

def _column(fields, rows, name, kind):
    col = f"{kind}.{name}"
    if col not in fields:
        raise SheetError(f"the sheet has no '{col}' column")
    out = []
    for r in rows:
        raw = (r.get(col) or "").strip()
        try:
            out.append(float(raw))
        except ValueError:
            raise SheetError(f"row {r.get('id')}: '{col}' must be a number between 0 and 1, found '{raw}'") from None
    return out


def group_folds(groups: list[str], k: int, seed: int) -> list[tuple[list[int], list[int]]]:
    """K folds that never split a group."""
    unique = sorted(set(groups))
    if len(unique) < k:
        raise SheetError(f"only {len(unique)} groups: not enough for {k} folds")
    random.Random(seed).shuffle(unique)
    fold_of = {g: i % k for i, g in enumerate(unique)}
    folds = []
    for f in range(k):
        test = [i for i, g in enumerate(groups) if fold_of[g] == f]
        train = [i for i, g in enumerate(groups) if fold_of[g] != f]
        folds.append((train, test))
    return folds


def best_threshold(scores, matters, idx, cost_miss, cost_alarm) -> float:
    """Lowest-cost threshold on the given cases. Ties go to the lower (more cautious) threshold."""
    candidates = sorted({0.0, 1.0001, *(scores[i] for i in idx)})
    best_t, best_cost = candidates[0], None
    for t in candidates:
        miss = sum(1 for i in idx if matters[i] and scores[i] < t)
        alarm = sum(1 for i in idx if not matters[i] and scores[i] >= t)
        cost = cost_miss * miss + cost_alarm * alarm
        if best_cost is None or cost < best_cost:
            best_t, best_cost = t, cost
    return best_t


def threshold(fields, rows, name, cost_miss=10.0, cost_alarm=1.0, k=5, seed=0) -> dict:
    """The system acts when its score is at or above a threshold.

    The threshold is chosen for the written cost on k-1 folds and judged on the fold left out,
    so every case is judged by a threshold that was chosen without it.
    """
    if "matters" not in fields:
        raise SheetError("the sheet has no 'matters' column")
    scores = _column(fields, rows, name, "score")
    matters = [_flag(r.get("matters", ""), "matters", r.get("id", "?")) for r in rows]
    groups = [(r.get("thread") or "").strip() or r["id"] for r in rows]
    everything = list(range(len(rows)))

    def count(acted):
        miss = sum(1 for i in everything if matters[i] and not acted[i])
        alarm = sum(1 for i in everything if not matters[i] and acted[i])
        return {"missed": miss, "false_alarms": alarm, "cost": cost_miss * miss + cost_alarm * alarm}

    fixed = [s >= 0.5 for s in scores]
    tuned = [False] * len(rows)
    chosen = []
    for train, test in group_folds(groups, k, seed):
        t = best_threshold(scores, matters, train, cost_miss, cost_alarm)
        chosen.append(round(t, 4))
        for i in test:
            tuned[i] = scores[i] >= t
    return {
        "system": name,
        "cost_rule": f"{cost_miss:g} x missed case that matters + {cost_alarm:g} x false alarm",
        "cases": len(rows),
        "cases_that_matter": sum(matters),
        "folds": k,
        "at_0.5": count(fixed),
        "cost_chosen": count(tuned),
        "thresholds_per_fold": chosen,
        "threshold_on_all_cases": round(best_threshold(scores, matters, everything, cost_miss, cost_alarm), 4),
        "acted": [int(x) for x in tuned],
    }


# ----------------------------------------------------------------- calibration

def calibration(fields, rows, name, bins=10) -> dict:
    """Compares how sure the system says it is with how often it is right."""
    if f"pred.{name}" not in fields:
        raise SheetError(f"the sheet has no 'pred.{name}' column")
    conf = _column(fields, rows, name, "conf")
    hit = [int((r.get(f"pred.{name}") or "").strip() == (r.get("label") or "").strip()) for r in rows]
    n = len(rows)
    table, ece = [], 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i in range(n) if (lo <= conf[i] < hi) or (b == bins - 1 and conf[i] == 1.0)]
        if not idx:
            continue
        acc = sum(hit[i] for i in idx) / len(idx)
        mean_conf = sum(conf[i] for i in idx) / len(idx)
        ece += len(idx) / n * abs(acc - mean_conf)
        table.append({"from": lo, "to": hi, "cases": len(idx), "mean_confidence": round(mean_conf, 4),
                      "accuracy": round(acc, 4)})
    right = [conf[i] for i in range(n) if hit[i]]
    wrong = [conf[i] for i in range(n) if not hit[i]]
    return {
        "system": name,
        "cases": n,
        "accuracy": round(sum(hit) / n, 4),
        "mean_confidence": round(sum(conf) / n, 4),
        "ece": round(ece, 4),
        "mean_confidence_when_right": round(sum(right) / len(right), 4) if right else None,
        "mean_confidence_when_wrong": round(sum(wrong) / len(wrong), 4) if wrong else None,
        "bins": table,
    }


# ------------------------------------------------------------------- stability

def stability(fields, rows, name) -> dict:
    """Same cases asked twice: how often does the answer change?"""
    a_col, b_col = f"pred.{name}", f"repeat.{name}"
    for col in (a_col, b_col):
        if col not in fields:
            raise SheetError(f"the sheet has no '{col}' column")
    pairs = [(r["id"], (r.get(a_col) or "").strip(), (r.get(b_col) or "").strip(), (r.get("label") or "").strip())
             for r in rows if (r.get(b_col) or "").strip()]
    if not pairs:
        raise SheetError(f"no case has a second answer in '{b_col}'")
    same = sum(1 for _, a, b, _ in pairs if a == b)
    n = len(pairs)
    lo, hi = wilson(same, n)
    return {
        "system": name,
        "cases_asked_twice": n,
        "same_answer": same,
        "same_answer_rate": round(same / n, 4),
        "ci95": [round(lo, 4), round(hi, 4)],
        "accuracy_first": round(sum(1 for _, a, _, lab in pairs if a == lab) / n, 4),
        "accuracy_second": round(sum(1 for _, _, b, lab in pairs if b == lab) / n, 4),
        "changed_ids": [i for i, a, b, _ in pairs if a != b],
    }


# ----------------------------------------------------------------------- agree

def fleiss_kappa(columns: list[list[str]]) -> float:
    n, m = len(columns[0]), len(columns)
    totals: Counter = Counter()
    per_item = []
    for i in range(n):
        counts = Counter(c[i] for c in columns)
        totals.update(counts)
        per_item.append((sum(v * v for v in counts.values()) - m) / (m * (m - 1)))
    expected = sum((v / (n * m)) ** 2 for v in totals.values())
    if expected == 1:
        return 1.0
    return (sum(per_item) / n - expected) / (1 - expected)


def _boot(fn, columns, n_boot, seed):
    rng = random.Random(seed)
    n = len(columns[0])
    values = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        values.append(fn([[c[i] for i in idx] for c in columns]))
    values.sort()
    return [round(percentile(values, 0.025), 3), round(percentile(values, 0.975), 3)]


def agree(raters: dict[str, dict[str, str]], n_boot=2000, seed=0) -> dict:
    """raters: name -> {case id -> label}. Uses the cases labelled by everybody."""
    names = list(raters)
    if len(names) < 2:
        raise SheetError("agreement needs at least two annotators")
    common = sorted(set.intersection(*(set(k for k, v in raters[n].items() if v) for n in names)))
    if not common:
        raise SheetError("no case was labelled by all annotators")
    cols = {n: [raters[n][i] for i in common] for n in names}
    pairs = []
    for x in range(len(names)):
        for y in range(x + 1, len(names)):
            a, b = cols[names[x]], cols[names[y]]
            same = sum(1 for p, q in zip(a, b) if p == q)
            pairs.append({"a": names[x], "b": names[y], "same_label": same,
                          "same_label_rate": round(same / len(common), 4),
                          "kappa": round(cohen_kappa(a, b), 3),
                          "ci95": _boot(lambda c: cohen_kappa(c[0], c[1]), [a, b], n_boot, seed)})
    out = {"cases_labelled_by_all": len(common), "pairs": pairs,
           "disagreements": [{"id": i, **{n: raters[n][i] for n in names}}
                             for i in common if len({raters[n][i] for n in names}) > 1]}
    if len(names) >= 3:
        columns = [cols[n] for n in names]
        out["fleiss_kappa"] = round(fleiss_kappa(columns), 3)
        out["fleiss_ci95"] = _boot(fleiss_kappa, columns, n_boot, seed)
    return out
