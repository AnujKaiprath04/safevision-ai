"""Uncertainty for the evaluation tables: percentile bootstrap confidence intervals and paired tests.

Every evaluation here is a sample (200 clips, 200 images, 34 questions), so a single number hides how much it
would move on another sample of the same size. The helpers resample the evaluated *units* (clips, boxes,
questions) with replacement and recompute the statistic, which needs no assumption about its distribution.

    lo, hi = bootstrap_ci(units, stat)                    # 95 % interval for stat(units)
    diff, lo, hi, p = paired_bootstrap(a, b, stat)        # same units scored two ways: is a - b different from 0?
    diff, lo, hi, p = bootstrap_diff(units, fn)          # both arms computed from the same units
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TypeVar

import numpy as np

T = TypeVar("T")
N_RESAMPLES = 2000
SEED = 2026


def bootstrap_ci(
    units: Sequence[T],
    stat: Callable[[Sequence[T]], float],
    n: int = N_RESAMPLES,
    level: float = 0.95,
    seed: int = SEED,
) -> tuple[float, float]:
    """Percentile bootstrap interval of stat over units resampled with replacement."""
    if not units:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    k = len(units)
    values = []
    for _ in range(n):
        idx = rng.integers(0, k, size=k)
        v = stat([units[i] for i in idx])
        if v is not None and not np.isnan(v):
            values.append(v)
    a = (1 - level) / 2
    return (float(np.quantile(values, a)), float(np.quantile(values, 1 - a)))


def bootstrap_diff(
    units: Sequence[T],
    diff: Callable[[Sequence[T]], float | None],
    n: int = N_RESAMPLES,
    level: float = 0.95,
    seed: int = SEED,
) -> tuple[float, float, float, float]:
    """A paired comparison whose two arms are both computed from the same units (e.g. two heatmaps per image).

    diff(units) returns arm A minus arm B. Returns (difference, ci_low, ci_high, p), with p the two-sided
    bootstrap p-value: twice the share of resampled differences on the far side of zero (capped at 1).
    """
    rng = np.random.default_rng(seed)
    k = len(units)
    ds = []
    for _ in range(n):
        idx = rng.integers(0, k, size=k)
        d = diff([units[i] for i in idx])
        if d is not None and not np.isnan(d):
            ds.append(d)
    arr = np.asarray(ds)
    q = (1 - level) / 2
    p = 2 * min(float(np.mean(arr <= 0)), float(np.mean(arr >= 0)))
    return (float(diff(units)), float(np.quantile(arr, q)), float(np.quantile(arr, 1 - q)), min(1.0, p))


def paired_bootstrap(
    a: Sequence[T],
    b: Sequence[T],
    stat: Callable[[Sequence[T]], float | None],
    n: int = N_RESAMPLES,
    level: float = 0.95,
    seed: int = SEED,
) -> tuple[float, float, float, float]:
    """stat(a) - stat(b) where a[i] and b[i] are the same unit scored two ways; see bootstrap_diff."""
    if len(a) != len(b):
        raise ValueError("paired samples must have the same length")
    pairs = list(zip(a, b, strict=True))

    def diff(ps):
        sa, sb = stat([x for x, _ in ps]), stat([y for _, y in ps])
        return None if sa is None or sb is None else sa - sb

    return bootstrap_diff(pairs, diff, n, level, seed)


def fmt_ci(value: float | None, ci: tuple[float, float], digits: int = 3) -> str:
    """'0.987 [0.97, 1.00]' style cell."""
    if value is None:
        return ""
    return f"{value:.{digits}f} [{ci[0]:.{max(digits - 1, 2)}f}, {ci[1]:.{max(digits - 1, 2)}f}]"


def fmt_p(p: float, n: int = N_RESAMPLES) -> str:
    """Bootstrap p-values below 1/n can't be resolved; say so instead of printing 0."""
    return f"< {1 / n:.4f}" if p == 0 else f"{p:.3f}"
