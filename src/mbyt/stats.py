"""Statistics used by the kit. Standard library only.

Planning uses a closed formula (Wilson interval).
Results use a bootstrap that resamples whole groups (threads), so that
near-duplicate cases do not make the interval look narrower than it is.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence

Z95 = 1.959963984540054

Statistic = Callable[[list[int]], float | None]
"""A statistic of a resample: takes row indices (with repetitions), returns a number or None."""


def wilson(successes: float, n: float, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for a proportion."""
    if n <= 0:
        return (0.0, 1.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def margin_at(n: int, p: float = 0.5) -> float:
    """Half-width of the 95% Wilson interval for an observed proportion p."""
    lo, hi = wilson(p * n, n)
    return (hi - lo) / 2


def weighted_mean(values: list[float], weights: list[float]) -> float:
    total = sum(weights)
    if total == 0:
        return float("nan")
    return sum(v * w for v, w in zip(values, weights)) / total


def percentile(sorted_values: list[float], q: float) -> float:
    if not sorted_values:
        return float("nan")
    pos = q * (len(sorted_values) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_values[lo]
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def cluster_bootstrap(
    groups: list[str],
    weights: list[float],
    columns: dict[str, list[float]],
    statistics: dict[str, Statistic],
    n_boot: int = 2000,
    seed: int = 0,
) -> dict[str, tuple[float, float]]:
    """Percentile bootstrap that resamples groups with replacement.

    columns: named per-row numeric columns.
    statistics: name -> function(rows) where rows is a list of row indices
                (with repetitions) and the function returns a float or None.
    Returns name -> (low, high) at 95%.
    """
    by_group: dict[str, list[int]] = defaultdict(list)
    for i, g in enumerate(groups):
        by_group[g].append(i)
    keys = sorted(by_group)
    rng = random.Random(seed)
    draws: dict[str, list[float]] = {name: [] for name in statistics}
    for _ in range(n_boot):
        rows: list[int] = []
        for _ in keys:
            rows.extend(by_group[keys[rng.randrange(len(keys))]])
        for name, fn in statistics.items():
            value = fn(rows)
            if value is not None and not math.isnan(value):
                draws[name].append(value)
    out = {}
    for name, values in draws.items():
        values.sort()
        out[name] = (percentile(values, 0.025), percentile(values, 0.975))
    return out


def grouped_bootstrap(
    groups: Sequence[str],
    statistics: Mapping[str, Callable[[list[int]], float | None]],
    *,
    n_boot: int = 2000,
    seed: int = 0,
) -> dict[str, tuple[float, float]]:
    """95% percentile bootstrap intervals that resample whole groups, the kit's own interval method.

    groups: one group key per row (rows of one group, e.g. the same seed or conversation, stay together).
    statistics: name -> function(rows) -> float or None, where rows is a list of row indices drawn with
        repetition; a None or NaN draw is left out.
    Returns name -> (low, high). The same groups, statistics and seed give the same intervals.

        mbyt.grouped_bootstrap(seeds, {"win rate": lambda rows: sum(won[i] for i in rows) / len(rows)})
    """
    if not groups:
        raise ValueError("groups is empty")
    if n_boot < 1:
        raise ValueError("n_boot must be at least 1")
    return cluster_bootstrap([str(g) for g in groups], [1.0] * len(groups), {}, dict(statistics), n_boot, seed)


def cohen_kappa(a: list[str], b: list[str]) -> float:
    """Cohen's kappa for two annotators on the same items."""
    if len(a) != len(b) or not a:
        raise ValueError("the two label lists must have the same, non-zero length")
    n = len(a)
    labels = sorted(set(a) | set(b))
    observed = sum(1 for x, y in zip(a, b) if x == y) / n
    expected = sum((a.count(lab) / n) * (b.count(lab) / n) for lab in labels)
    if expected == 1:
        return 1.0
    return (observed - expected) / (1 - expected)
