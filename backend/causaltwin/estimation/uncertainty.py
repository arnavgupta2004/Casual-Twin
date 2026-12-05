"""Episode-level paired inference.

Unit of analysis: the **episode**. Each episode contributes one paired
difference ``D_i`` (e.g. response under the high arm minus response under the
low arm, both simulated with the same exogenous noise). Rows inside an episode
are never resampled independently.

What the intervals mean. They quantify Monte Carlo variation across sampled
simulator episodes (operating context, structural and sensor noise). They are
conditional on the structural equations being exactly right and say nothing
about uncertainty in the equations, the coefficients, omitted variables or the
gap between the simulator and a real compressor. They are **not** epistemic
uncertainty intervals.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from numpy.typing import NDArray
from scipy import stats

FloatArray = NDArray[np.float64]

#: Differences whose absolute value never exceeds this are treated as exact zeros.
EXACT_ZERO_TOLERANCE = 1e-12


@dataclass(frozen=True)
class PairedSummary:
    """Paired mean difference with a Student-t interval.

    ``p_value`` is the two-sided paired t-test of mean zero. When every
    difference is identical (zero variance) the t-test is undefined: the
    p-value is then 1.0 if the common value is zero and 0.0 otherwise, and the
    interval collapses to that value.
    """

    n: int
    mean: float
    sd: float | None
    se: float | None
    ci_low: float | None
    ci_high: float | None
    p_value: float | None
    max_abs: float
    exact_zero: bool
    confidence: float

    @property
    def ci_width(self) -> float | None:
        return None if self.ci_low is None or self.ci_high is None else self.ci_high - self.ci_low

    def as_dict(self, prefix: str = "") -> dict[str, float | int | bool | None]:
        d = asdict(self)
        d["ci_width"] = self.ci_width
        return {f"{prefix}{k}": v for k, v in d.items()}


def paired_summary(diffs: FloatArray, confidence: float = 0.95) -> PairedSummary:
    """Mean, SD, SE, t-interval and p-value of per-episode paired differences."""
    d = np.asarray(diffs, dtype=np.float64).ravel()
    if d.size == 0:
        raise ValueError("no paired differences")
    if not np.all(np.isfinite(d)):
        raise ValueError("paired differences contain NaN or inf")
    n = int(d.size)
    mean = float(d.mean())
    max_abs = float(np.max(np.abs(d)))
    exact_zero = max_abs <= EXACT_ZERO_TOLERANCE
    if n < 2:
        return PairedSummary(n, mean, None, None, None, None, None, max_abs, exact_zero, confidence)
    sd = float(d.std(ddof=1))
    se = sd / np.sqrt(n)
    if se <= EXACT_ZERO_TOLERANCE:
        p = 1.0 if abs(mean) <= EXACT_ZERO_TOLERANCE else 0.0
        return PairedSummary(n, mean, sd, se, mean, mean, p, max_abs, exact_zero, confidence)
    tcrit = float(stats.t.ppf(0.5 + confidence / 2, df=n - 1))
    p = float(2 * stats.t.sf(abs(mean) / se, df=n - 1))
    return PairedSummary(n, mean, sd, float(se), mean - tcrit * se, mean + tcrit * se, p, max_abs, exact_zero,
                         confidence)


def paired_summaries(diffs: FloatArray, confidence: float = 0.95) -> dict[str, FloatArray]:
    """Vectorised :func:`paired_summary` over rows of ``diffs`` (shape ``(cells, n)``)."""
    d = np.asarray(diffs, dtype=np.float64)
    if d.ndim != 2 or d.shape[1] < 2:
        raise ValueError("diffs must have shape (cells, n >= 2)")
    n = d.shape[1]
    mean = d.mean(axis=1)
    sd = d.std(axis=1, ddof=1)
    se = sd / np.sqrt(n)
    max_abs = np.abs(d).max(axis=1)
    tcrit = float(stats.t.ppf(0.5 + confidence / 2, df=n - 1))
    degenerate = se <= EXACT_ZERO_TOLERANCE
    with np.errstate(divide="ignore", invalid="ignore"):
        tstat = np.where(degenerate, 0.0, np.abs(mean) / np.where(degenerate, 1.0, se))
    p = 2 * stats.t.sf(tstat, df=n - 1)
    p = np.where(degenerate, np.where(np.abs(mean) <= EXACT_ZERO_TOLERANCE, 1.0, 0.0), p)
    half = np.where(degenerate, 0.0, tcrit * se)
    return {"n": np.full(d.shape[0], n), "mean": mean, "sd": sd, "se": se, "ci_low": mean - half,
            "ci_high": mean + half, "p_value": p, "max_abs": max_abs,
            "exact_zero": max_abs <= EXACT_ZERO_TOLERANCE}


def bootstrap_indices(n: int, replicates: int, seed: int) -> NDArray[np.int64]:
    """Episode indices for ``replicates`` bootstrap samples (with replacement), deterministic in ``seed``.

    The same index matrix is applied to both arms (and to every cell that
    shares the episodes), so pairing is preserved by construction.
    """
    if n < 2:
        raise ValueError("bootstrap needs at least 2 episodes")
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    return rng.integers(0, n, size=(replicates, n))


def bootstrap_mean_ci(diffs: FloatArray, indices: NDArray[np.int64], confidence: float = 0.95,
                      chunk: int = 256) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Percentile bootstrap interval of the mean for each row of ``diffs`` (shape ``(cells, n)``).

    Returns ``(ci_low, ci_high, bootstrap_se)`` arrays of length ``cells``.
    """
    d = np.asarray(diffs, dtype=np.float64)
    if d.ndim == 1:
        d = d[None, :]
    if indices.max() >= d.shape[1]:
        raise ValueError("bootstrap indices exceed the number of episodes")
    lo_q, hi_q = 100 * (0.5 - confidence / 2), 100 * (0.5 + confidence / 2)
    lows, highs, ses = [], [], []
    for start in range(0, d.shape[0], chunk):
        block = d[start:start + chunk]
        means = block[:, indices].mean(axis=2)  # (cells, replicates)
        lows.append(np.percentile(means, lo_q, axis=1))
        highs.append(np.percentile(means, hi_q, axis=1))
        ses.append(means.std(axis=1, ddof=1))
    return np.concatenate(lows), np.concatenate(highs), np.concatenate(ses)


def bootstrap_ratio_ci(numer: FloatArray, denom: FloatArray, indices: NDArray[np.int64],
                       confidence: float = 0.95) -> tuple[float | None, float | None]:
    """Percentile bootstrap interval of ``mean(numer) / mean(denom)`` (e.g. relative risk reduction).

    Returns ``(None, None)`` if any replicate has a non-positive denominator mean.
    """
    num = np.asarray(numer, dtype=np.float64)[indices].mean(axis=1)
    den = np.asarray(denom, dtype=np.float64)[indices].mean(axis=1)
    if np.any(den <= 0):
        return None, None
    r = num / den
    return (float(np.percentile(r, 100 * (0.5 - confidence / 2))),
            float(np.percentile(r, 100 * (0.5 + confidence / 2))))


def relative_reduction(baseline_mean: float, absolute_reduction: float, min_denominator: float = 1e-9) -> float | None:
    """``absolute_reduction / baseline_mean``; ``None`` when the baseline mean is not a valid denominator."""
    if not np.isfinite(baseline_mean) or baseline_mean <= min_denominator:
        return None
    return float(absolute_reduction / baseline_mean)


def bh_adjust(p_values: FloatArray) -> FloatArray:
    """Benjamini-Hochberg adjusted p-values (q-values); NaN entries are ignored and stay NaN."""
    p = np.asarray(p_values, dtype=np.float64)
    out = np.full_like(p, np.nan)
    ok = np.isfinite(p)
    if ok.any():
        out[ok] = stats.false_discovery_control(np.clip(p[ok], 0.0, 1.0), method="bh")
    return out
