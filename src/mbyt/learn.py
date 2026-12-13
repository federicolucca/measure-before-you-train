"""Tools that train a small classical model. They need scikit-learn:  pip install "measure-before-you-train[sklearn]"

baseline   TF-IDF + logistic regression, the cheapest serious competitor
curve      how many labels are enough: accuracy against the number of labelled cases
"""

from __future__ import annotations

import random
import warnings
from collections import Counter
from typing import Any

from .core import Row, SheetError, _flag

Folds = list[tuple[Any, Any]]


def _sklearn() -> tuple[Any, Any, Any, Any, Any]:
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import GroupKFold, StratifiedGroupKFold
        from sklearn.pipeline import Pipeline
    except ImportError:
        raise SheetError("this tool needs scikit-learn:  pip install scikit-learn") from None
    return TfidfVectorizer, LogisticRegression, GroupKFold, StratifiedGroupKFold, Pipeline


def _model() -> Any:
    TfidfVectorizer, LogisticRegression, _, _, Pipeline = _sklearn()
    return Pipeline(
        [
            ("tfidf", TfidfVectorizer(sublinear_tf=True, ngram_range=(1, 2), max_features=20000)),
            ("lr", LogisticRegression(max_iter=2000, class_weight="balanced", random_state=0)),
        ]
    )


def _inputs(fields: list[str], rows: list[Row], text_col: str) -> tuple[list[str], list[str], list[str]]:
    for col in ("id", "label", text_col):
        if col not in fields:
            raise SheetError(f"the sheet has no '{col}' column")
    texts = [r.get(text_col) or "" for r in rows]
    labels = [(r.get("label") or "").strip() for r in rows]
    if not all(labels):
        raise SheetError("every row needs a label")
    groups = [(r.get("thread") or "").strip() or r["id"] for r in rows]
    return texts, labels, groups


def _folds(y: list[str] | list[int], groups: list[str], k: int, seed: int) -> Folds:
    _, _, GroupKFold, StratifiedGroupKFold, _ = _sklearn()
    k = min(k, len(set(groups)))
    if k < 2:
        raise SheetError("not enough groups to hold cases out")
    index = list(range(len(y)))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return list(StratifiedGroupKFold(n_splits=k, shuffle=True, random_state=seed).split(index, y, groups))
        except ValueError:
            return list(GroupKFold(n_splits=k).split(index, y, groups))


def add_baseline(
    fields: list[str], rows: list[Row], text_col: str = "text", name: str = "tfidf_lr", k: int = 5, seed: int = 0
) -> dict[str, Any]:
    """Adds the answers of a TF-IDF + logistic regression to the sheet.

    Every answer is given by a model trained on the other folds, and a group is never split
    between training and test, so the column can be measured like any other system.
    """
    texts, labels, groups = _inputs(fields, rows, text_col)
    if len(set(labels)) < 2:
        raise SheetError("the baseline needs at least two different labels")
    folds = _folds(labels, groups, k, seed)
    pred: list[Any] = [None] * len(rows)
    conf = [0.0] * len(rows)
    for train, test in folds:
        model = _model().fit([texts[i] for i in train], [labels[i] for i in train])
        proba = model.predict_proba([texts[i] for i in test])
        for row, p in zip(test, proba):
            best = max(range(len(p)), key=lambda j: p[j])
            pred[row], conf[row] = model.classes_[best], float(p[best])
    added = [f"pred.{name}", f"conf.{name}"]
    for r, p, c in zip(rows, pred, conf):
        r[f"pred.{name}"], r[f"conf.{name}"] = p, f"{c:.4f}"

    if "matters" in fields:
        matters = [_flag(r.get("matters", ""), "matters", r["id"]) for r in rows]
        if 0 < sum(matters) < len(matters):
            score = [0.0] * len(rows)
            for train, test in _folds(matters, groups, k, seed):
                y = [matters[i] for i in train]
                if len(set(y)) < 2:
                    continue
                model = _model().fit([texts[i] for i in train], y)
                positive = list(model.classes_).index(1)
                for row, p in zip(test, model.predict_proba([texts[i] for i in test])):
                    score[row] = float(p[positive])
            for r, s in zip(rows, score):
                r[f"score.{name}"], r[f"acted.{name}"] = f"{s:.4f}", int(s >= 0.5)
            added += [f"score.{name}", f"acted.{name}"]
    for column in added:
        if column not in fields:
            fields.append(column)
    return {"system": name, "folds": len(folds), "columns": added}


def curve(
    fields: list[str],
    rows: list[Row],
    text_col: str = "text",
    sizes: list[int] | None = None,
    repeats: int = 10,
    test_share: float = 0.3,
    seed: int = 0,
) -> dict[str, Any]:
    """Accuracy of the baseline against the number of labelled cases it was trained on.

    For each repeat the groups are shuffled, a share is set aside as test, and the model is
    trained on nested subsets of the rest. The floor is the majority label of each training
    subset, scored on the same test cases.
    """
    texts, labels, groups = _inputs(fields, rows, text_col)
    unique = sorted(set(groups))
    n_test_groups = max(1, round(len(unique) * test_share))
    max_train = len(rows) - round(len(rows) * test_share)
    sizes = sorted({s for s in (sizes or [25, 50, 100, 150, 200, 300, 500]) if s < max_train})
    if not sizes:
        raise SheetError("not enough cases for a learning curve")
    points: dict[int, dict[str, list[float]]] = {s: {"model": [], "floor": []} for s in sizes}
    for rep in range(repeats):
        order = unique[:]
        random.Random(seed + rep).shuffle(order)
        test_groups = set(order[:n_test_groups])
        test = [i for i, g in enumerate(groups) if g in test_groups]
        rank = {g: j for j, g in enumerate(order)}
        train = sorted((i for i, g in enumerate(groups) if g not in test_groups), key=lambda i: (rank[groups[i]], i))
        y_test = [labels[i] for i in test]
        for s in sizes:
            if s > len(train):
                continue
            subset = train[:s]
            y = [labels[i] for i in subset]
            counts = Counter(y)
            majority = max(sorted(counts), key=lambda c: counts[c])
            points[s]["floor"].append(sum(1 for t in y_test if t == majority) / len(y_test))
            if len(counts) < 2:
                points[s]["model"].append(points[s]["floor"][-1])
                continue
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                predicted = _model().fit([texts[i] for i in subset], y).predict([texts[i] for i in test])
            points[s]["model"].append(sum(1 for p, t in zip(predicted, y_test) if p == t) / len(y_test))
    out = []
    for s in sizes:
        m, f = points[s]["model"], points[s]["floor"]
        if not m:
            continue
        out.append(
            {
                "labels": s,
                "repeats": len(m),
                "accuracy": round(sum(m) / len(m), 4),
                "lowest": round(min(m), 4),
                "highest": round(max(m), 4),
                "floor": round(sum(f) / len(f), 4),
            }
        )
    return {"test_share": test_share, "repeats": repeats, "points": out}
