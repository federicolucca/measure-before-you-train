"""The tools around the core measurement. Standard library only.

dumb         competitors that do not read the input
threshold    a decision threshold chosen for a written cost, judged on cases it did not see
calibration  does the system's confidence say anything?
stability    same question twice, same answer? (and the same question k times)
agree        agreement between annotators
passall      a group passes only if every row in it is right
judge        check an automated judge against human labels, and correct the rate it measures
transitions  where the first failure appears in an agent that works in steps
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from collections.abc import Callable
from typing import Any

from .core import Row, Sheet, SheetError, _flag
from .stats import cohen_kappa, percentile, wilson

# ------------------------------------------------------------------------ dumb


def add_dumb(fields: list[str], rows: list[Row], key: str | None = None, seed: int = 0) -> list[str]:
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


def _column(fields: list[str], rows: list[Row], name: str, kind: str) -> list[float]:
    col = f"{kind}.{name}"
    if col not in fields:
        raise SheetError(f"the sheet has no '{col}' column")
    out: list[float] = []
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


def best_threshold(
    scores: list[float], matters: list[int], idx: list[int], cost_miss: float, cost_alarm: float
) -> float:
    """Lowest-cost threshold on the given cases. Ties go to the lower (more cautious) threshold."""
    candidates = sorted({0.0, 1.0001, *(scores[i] for i in idx)})
    best_t: float = candidates[0]
    best_cost: float | None = None
    for t in candidates:
        miss = sum(1 for i in idx if matters[i] and scores[i] < t)
        alarm = sum(1 for i in idx if not matters[i] and scores[i] >= t)
        cost = cost_miss * miss + cost_alarm * alarm
        if best_cost is None or cost < best_cost:
            best_t, best_cost = t, cost
    return best_t


def threshold(
    fields: list[str],
    rows: list[Row],
    name: str,
    cost_miss: float = 10.0,
    cost_alarm: float = 1.0,
    k: int = 5,
    seed: int = 0,
) -> dict[str, Any]:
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

    def count(acted: list[bool]) -> dict[str, float]:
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


def calibration(fields: list[str], rows: list[Row], name: str, bins: int = 10) -> dict[str, Any]:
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
        table.append(
            {"from": lo, "to": hi, "cases": len(idx), "mean_confidence": round(mean_conf, 4), "accuracy": round(acc, 4)}
        )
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


def stability(fields: list[str], rows: list[Row], name: str) -> dict[str, Any]:
    """Same cases asked twice: how often does the answer change?"""
    a_col, b_col = f"pred.{name}", f"repeat.{name}"
    for col in (a_col, b_col):
        if col not in fields:
            raise SheetError(f"the sheet has no '{col}' column")
    pairs = [
        (r["id"], (r.get(a_col) or "").strip(), (r.get(b_col) or "").strip(), (r.get("label") or "").strip())
        for r in rows
        if (r.get(b_col) or "").strip()
    ]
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
    totals: Counter[str] = Counter()
    per_item = []
    for i in range(n):
        counts = Counter(c[i] for c in columns)
        totals.update(counts)
        per_item.append((sum(v * v for v in counts.values()) - m) / (m * (m - 1)))
    expected = sum((v / (n * m)) ** 2 for v in totals.values())
    if expected == 1:
        return 1.0
    return (sum(per_item) / n - expected) / (1 - expected)


def _boot(fn: Callable[[list[list[str]]], float], columns: list[list[str]], n_boot: int, seed: int) -> list[float]:
    rng = random.Random(seed)
    n = len(columns[0])
    values = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        values.append(fn([[c[i] for i in idx] for c in columns]))
    values.sort()
    return [round(percentile(values, 0.025), 3), round(percentile(values, 0.975), 3)]


def agree(raters: dict[str, dict[str, str]], n_boot: int = 2000, seed: int = 0) -> dict[str, Any]:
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
            pairs.append(
                {
                    "a": names[x],
                    "b": names[y],
                    "same_label": same,
                    "same_label_rate": round(same / len(common), 4),
                    "kappa": round(cohen_kappa(a, b), 3),
                    "ci95": _boot(lambda c: cohen_kappa(c[0], c[1]), [a, b], n_boot, seed),
                }
            )
    out: dict[str, Any] = {
        "cases_labelled_by_all": len(common),
        "pairs": pairs,
        "disagreements": [
            {"id": i, **{n: raters[n][i] for n in names}} for i in common if len({raters[n][i] for n in names}) > 1
        ],
    }
    if len(names) >= 3:
        columns = [cols[n] for n in names]
        out["fleiss_kappa"] = round(fleiss_kappa(columns), 3)
        out["fleiss_ci95"] = _boot(fleiss_kappa, columns, n_boot, seed)
    return out


# ------------------------------------------------------------ stability, k runs


def stability_runs(fields: list[str], rows: list[Row], names: list[str]) -> dict[str, Any]:
    """The same cases run k times: one 'pred.<run>' column per run of the same system."""
    if len(names) < 2:
        raise SheetError("--runs needs at least two runs")
    cols = [f"pred.{n}" for n in names]
    for col in cols:
        if col not in fields:
            raise SheetError(f"the sheet has no '{col}' column")
    cases = [r for r in rows if all((r.get(c) or "").strip() for c in cols)]
    if not cases:
        raise SheetError("no case has an answer in every run")
    n = len(cases)
    answers = [[(r.get(c) or "").strip() for c in cols] for r in cases]
    labels = [(r.get("label") or "").strip() for r in cases]
    acc = [sum(1 for a, lab in zip(answers, labels) if a[k] == lab) / n for k in range(len(cols))]
    same = sum(1 for a in answers if len(set(a)) == 1)
    every = sum(1 for a, lab in zip(answers, labels) if all(x == lab for x in a))
    once = sum(1 for a, lab in zip(answers, labels) if any(x == lab for x in a))
    lo, hi = wilson(same, n)
    return {
        "runs": list(names),
        "cases": n,
        "accuracy_per_run": [round(x, 4) for x in acc],
        "accuracy_mean": round(sum(acc) / len(acc), 4),
        "accuracy_lowest": round(min(acc), 4),
        "accuracy_highest": round(max(acc), 4),
        "same_answer_in_every_run": same,
        "same_answer_rate": round(same / n, 4),
        "ci95": [round(lo, 4), round(hi, 4)],
        "right_every_time": every,
        "right_at_least_once": once,
        "changed_ids": [r["id"] for r, a in zip(cases, answers) if len(set(a)) > 1],
    }


# --------------------------------------------------------------------- passall


def passall(
    sheet: Sheet,
    vs: str | None = None,
    field: str | None = None,
    blocking: list[str] | None = None,
    n_boot: int = 2000,
    seed: int = 0,
) -> dict[str, Any]:
    """A group (a document, a conversation, a case with several checks) passes only if every row is right.

    One row is one check: a field of a document, a criterion of an answer. 'thread' says which rows
    belong together. vs: a system on the sheet used as the competitor; without it the competitor is
    'always the most common label', which is no competitor for free values.
    blocking: only the rows whose 'field' is in this list (the checks that block a release).
    """
    labels, groups = sheet["labels"], sheet["groups"]
    if vs is not None and vs not in sheet["pred"]:
        raise SheetError(f"--vs: the sheet has no system '{vs}'. Known: {', '.join(sheet['pred'])}")
    if (field or blocking) and (field or "field") not in sheet["columns"]:
        raise SheetError(f"the sheet has no '{field or 'field'}' column")
    field = field or ("field" if "field" in sheet["columns"] else None)
    keep = list(range(len(labels)))
    if blocking and field is not None:  # field is always set here: checked above
        wanted = set(blocking)
        values = set(sheet["columns"][field])
        unknown = wanted - values
        if unknown:
            raise SheetError(f"--blocking: no rows with {field} = {', '.join(sorted(unknown))}")
        keep = [i for i in keep if sheet["columns"][field][i] in wanted]
    counts = Counter(labels[i] for i in keep)
    majority = max(sorted(counts), key=lambda k: counts[k])
    competitor = vs or f"always {majority}"
    right: dict[str, list[bool]] = {}
    right[competitor] = [(sheet["pred"][vs][i] if vs else majority) == labels[i] for i in range(len(labels))]
    for name, pred in sheet["pred"].items():
        if name != vs:
            right[name] = [p == lab for p, lab in zip(pred, labels)]

    rows_of: dict[str, list[int]] = defaultdict(list)
    for i in keep:
        rows_of[groups[i]].append(i)
    keys = sorted(rows_of)
    passed = {name: [all(h[i] for i in rows_of[g]) for g in keys] for name, h in right.items()}
    rng = random.Random(seed)
    draws: dict[str, list[float]] = defaultdict(list)
    for _ in range(n_boot):
        pick = [rng.randrange(len(keys)) for _ in keys]
        base = sum(passed[competitor][j] for j in pick) / len(pick)
        for name, p in passed.items():
            rate = sum(p[j] for j in pick) / len(pick)
            draws[name].append(rate)
            if name != competitor:
                draws["diff:" + name].append(rate - base)
    for v in draws.values():
        v.sort()

    def ci(name: str) -> list[float]:
        return [round(percentile(draws[name], 0.025), 4), round(percentile(draws[name], 0.975), 4)]

    out: dict[str, Any] = {
        "groups": len(keys),
        "rows": len(keep),
        "competitor": competitor,
        "blocking": list(blocking) if blocking else None,
        "bootstrap": {"resamples": n_boot, "seed": seed, "unit": "group"},
        "systems": {},
    }
    base_rate = sum(passed[competitor]) / len(keys)
    for name, p in passed.items():
        entry: dict[str, Any] = {
            "groups_passing": sum(p),
            "pass_all_rate": round(sum(p) / len(keys), 4),
            "ci95": ci(name),
        }
        if name != competitor:
            entry["diff_vs_competitor"] = round(sum(p) / len(keys) - base_rate, 4)
            entry["diff_ci95"] = ci("diff:" + name)
        if field:
            fails: Counter[str] = Counter()
            alone: Counter[str] = Counter()
            for g in keys:
                wrong = sorted({sheet["columns"][field][i] for i in rows_of[g] if not right[name][i]})
                fails.update(wrong)
                if len(wrong) == 1:
                    alone[wrong[0]] += 1
            entry["groups_failing_on"] = {
                k: {"groups": fails[k], "only_this_check": alone[k]}
                for k in sorted(fails, key=lambda k: (-fails[k], k))
            }
        out["systems"][name] = entry
    return out


# ----------------------------------------------------------------------- judge


def _rates(pairs: list[tuple[int, int]]) -> dict[str, Any]:
    """pairs: (human says failure, judge says failure). Positive = a failure is present."""
    pos = [j for h, j in pairs if h]
    neg = [j for h, j in pairs if not h]
    tp, tn = sum(pos), sum(1 - j for j in neg)
    out = {
        "cases": len(pairs),
        "failures": len(pos),
        "good": len(neg),
        "caught": tp,
        "false_alarms": len(neg) - tn,
        "tpr": round(tp / len(pos), 4) if pos else None,
        "tnr": round(tn / len(neg), 4) if neg else None,
        "tpr_ci95": [round(x, 4) for x in wilson(tp, len(pos))] if pos else None,
        "tnr_ci95": [round(x, 4) for x in wilson(tn, len(neg))] if neg else None,
    }
    return out


def corrected_rate(observed: float, tpr: float, tnr: float) -> float | None:
    """Rogan and Gladen (1978): the true failure rate from the rate a judge reports, given its TPR and TNR."""
    j = tpr + tnr - 1
    if j <= 0:
        return None
    return min(1.0, max(0.0, (observed + tnr - 1) / j))


def judge(
    fields: list[str],
    rows: list[Row],
    name: str,
    fail: str = "fail",
    test_share: float = 0.5,
    seed: int = 0,
    n_boot: int = 2000,
    apply_rows: list[Row] | None = None,
) -> dict[str, Any]:
    """Check a judge (an LLM, a classifier, a rule) against human labels, then correct what it measures.

    The labelled rows need 'label' (the human verdict) and 'pred.<name>' (the judge's verdict).
    A failure is the value given by 'fail'. The groups ('thread', or 'id') are split once into a
    development part, where the judge may be tuned, and a test part, which is used only once here.
    A column 'split' with dev/test overrides the random split. apply_rows: rows judged by the same judge
    without human labels (production); their failure rate is corrected with the test TPR and TNR.
    """
    col = f"pred.{name}"
    if col not in fields:
        raise SheetError(f"the sheet has no '{col}' column")
    data = []
    for r in rows:
        lab, verdict = (r.get("label") or "").strip(), (r.get(col) or "").strip()
        if not lab or not verdict:
            raise SheetError(f"row {r.get('id')}: needs both 'label' and '{col}'")
        group = (r.get("thread") or "").strip() or r["id"]
        data.append((group, int(lab == fail), int(verdict == fail), (r.get("split") or "").strip().lower()))
    if not any(h for _, h, _, _ in data):
        raise SheetError(f"no row has label '{fail}': say which value means a failure with --fail")
    if "split" in fields and all(s in ("dev", "test") for *_, s in data):
        test_of = {g: s == "test" for g, _, _, s in data}
        how = "column 'split'"
    else:
        unique = sorted({g for g, *_ in data})
        random.Random(seed).shuffle(unique)
        cut = round(len(unique) * test_share)
        test_groups = set(unique[:cut])
        test_of = {g: g in test_groups for g in unique}
        how = f"{round(100 * test_share)}% of the groups at random (seed {seed})"
    dev = [(h, j) for g, h, j, _ in data if not test_of[g]]
    test = [(h, j) for g, h, j, _ in data if test_of[g]]
    if not test or not any(h for h, _ in test) or all(h for h, _ in test):
        raise SheetError("the test part needs both failures and good cases: label more, or change the split")
    out: dict[str, Any] = {
        "judge": name,
        "failure_value": fail,
        "split": how,
        "dev": _rates(dev) if dev else None,
        "test": _rates(test),
        "warnings": [],
    }
    t = out["test"]
    j_index = t["tpr"] + t["tnr"] - 1
    out["youden_j"] = round(j_index, 4)
    if j_index < 0.2:
        out["warnings"].append(
            f"TPR + TNR - 1 is {j_index:.2f}: the judge barely separates failures from good cases, "
            "and any correction is unstable. Do not use it."
        )
    if out["dev"] and out["dev"]["tpr"] is not None and out["dev"]["tnr"] is not None:
        for k in ("tpr", "tnr"):
            if out["dev"][k] - t[k] > 0.10:
                out["warnings"].append(
                    f"{k.upper()} is {100 * (out['dev'][k] - t[k]):.0f} points lower on test than "
                    "on dev: the judge may be tuned to the development cases."
                )
    if apply_rows is not None:
        verdicts = []
        for r in apply_rows:
            v = (r.get(col) or "").strip()
            if v:
                verdicts.append(((r.get("thread") or "").strip() or r.get("id", ""), int(v == fail)))
        if not verdicts:
            raise SheetError(f"--apply: no row has an answer in '{col}'")
        observed = sum(v for _, v in verdicts) / len(verdicts)
        point = corrected_rate(observed, t["tpr"], t["tnr"])
        test_by: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for g, h, jv, _ in data:
            if test_of[g]:
                test_by[g].append((h, jv))
        prod_by: dict[str, list[int]] = defaultdict(list)
        for g, v in verdicts:
            prod_by[g].append(v)
        tk, pk = sorted(test_by), sorted(prod_by)
        rng = random.Random(seed)
        draws, skipped = [], 0
        for _ in range(n_boot):
            pairs = [p for _ in tk for p in test_by[tk[rng.randrange(len(tk))]]]
            pos = [jv for h, jv in pairs if h]
            neg = [jv for h, jv in pairs if not h]
            prod = [v for _ in pk for v in prod_by[pk[rng.randrange(len(pk))]]]
            if not pos or not neg:
                skipped += 1
                continue
            c = corrected_rate(sum(prod) / len(prod), sum(pos) / len(pos), sum(1 - x for x in neg) / len(neg))
            if c is None:
                skipped += 1
                continue
            draws.append(c)
        draws.sort()
        lo, hi = wilson(sum(v for _, v in verdicts), len(verdicts))
        out["applied"] = {
            "cases": len(verdicts),
            "judged_failures": sum(v for _, v in verdicts),
            "observed_rate": round(observed, 4),
            "observed_ci95": [round(lo, 4), round(hi, 4)],
            "corrected_rate": None if point is None else round(point, 4),
            "corrected_ci95": (
                [round(percentile(draws, 0.025), 4), round(percentile(draws, 0.975), 4)] if draws else None
            ),
            "resamples_skipped": skipped,
            "note": "interval from resampling both the test cases (TPR, TNR) and the judged cases, by group",
        }
    return out


# ----------------------------------------------------------------- transitions


def transitions(
    fields: list[str],
    rows: list[Row],
    states: list[str] | None = None,
    last_col: str = "last_ok",
    first_col: str = "first_fail",
) -> dict[str, Any]:
    """Failure transition matrix for an agent that works in steps.

    One row per case. 'first_fail' is the state where the first error appears (empty when the case
    succeeded end to end); 'last_ok' is the last state that succeeded before it ('start' if none).
    Rows of the matrix: last state that succeeded. Columns: state of the first failure.
    """
    for col in (last_col, first_col):
        if col not in fields:
            raise SheetError(f"the sheet has no '{col}' column")
    failed = [
        ((r.get(last_col) or "").strip() or "start", (r.get(first_col) or "").strip(), r.get("id", ""))
        for r in rows
        if (r.get(first_col) or "").strip()
    ]
    order: list[str] = ["start"] if states else []
    for s in states or []:
        if s not in order:
            order.append(s)
    for last, first, _ in failed:
        for s in (last, first):
            if s not in order:
                if states:
                    raise SheetError(f"state '{s}' is not in --states")
                order.append(s)
    if "start" in order:
        order.remove("start")
        order.insert(0, "start")
    cells = Counter((last, first) for last, first, _ in failed)
    row_states = [s for s in order if any(k[0] == s for k in cells)]
    col_states = [s for s in order if any(k[1] == s for k in cells)]
    matrix = [[cells.get((a, b), 0) for b in col_states] for a in row_states]
    top = sorted(cells.items(), key=lambda kv: (-kv[1], order.index(kv[0][0]), order.index(kv[0][1])))[:3]
    return {
        "cases": len(rows),
        "succeeded": len(rows) - len(failed),
        "failed": len(failed),
        "rows_last_ok": row_states,
        "columns_first_fail": col_states,
        "matrix": matrix,
        "row_totals": [sum(r) for r in matrix],
        "column_totals": [sum(matrix[i][j] for i in range(len(row_states))) for j in range(len(col_states))],
        "hottest": [
            {"last_ok": a, "first_fail": b, "cases": n, "ids": [i for x, y, i in failed if (x, y) == (a, b)][:10]}
            for (a, b), n in top
        ],
    }
