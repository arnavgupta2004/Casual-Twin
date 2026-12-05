"""Episode-level diagnostics, the conservative interval envelope and reliability classes.

Phase 3 found that nominal 95% intervals cover a high-precision reference only
about 80% of the time when paired differences are heavy-tailed or
zero-inflated, and about 70% in COOLING_BLOCKAGE. The decision engine therefore
does not take a single interval at face value:

1. **Envelope.** ``conservative_lower = min(t_low, bootstrap_low)`` and
   ``conservative_upper = max(t_high, bootstrap_high)``. This is deliberately
   wider than either interval; it is *not* a calibrated 95% procedure.
2. **Reliability class** from pre-declared rules (sample size, heavy tails,
   zero inflation, t/bootstrap disagreement, interval width, documented
   scenario undercoverage).
3. **Decision bounds.** For HIGHER_RELIABILITY the envelope is used. For any
   other class the distance from the point estimate to each envelope bound is
   multiplied by ``DecisionPolicy.reduced_reliability_inflation`` (a heuristic
   correction documented in :mod:`causaltwin.optimization.config`).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import stats

from causaltwin.estimation.uncertainty import (
    EXACT_ZERO_TOLERANCE,
    bootstrap_indices,
    bootstrap_mean_ci,
    paired_summary,
)
from causaltwin.optimization.config import DecisionPolicy, ReliabilityThresholds

HIGHER_RELIABILITY = "HIGHER_RELIABILITY"
REDUCED_RELIABILITY = "REDUCED_RELIABILITY"
INSUFFICIENT_SAMPLE = "INSUFFICIENT_SAMPLE"
CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"

FLAG_SMALL_SAMPLE = "SMALL_SAMPLE"
FLAG_HEAVY_TAIL = "HEAVY_TAILED_DIFFERENCES"
FLAG_SKEWED = "STRONGLY_SKEWED_DIFFERENCES"
FLAG_ZERO_INFLATED = "ZERO_INFLATED_DIFFERENCES"
FLAG_DISAGREEMENT = "T_BOOTSTRAP_DISAGREEMENT"
FLAG_WIDE = "WIDE_INTERVAL"
FLAG_UNDERCOVERAGE = "DOCUMENTED_SCENARIO_UNDERCOVERAGE"
FLAG_SIGN_UNRESOLVED = "SIGN_NOT_RESOLVED"

ENVELOPE_NOTE = ("Conservative envelope = [min(t, bootstrap) lower, max(t, bootstrap) upper]. Deliberately wider than "
                 "either interval; not a guaranteed 95% confidence procedure. Intervals reflect Monte Carlo variation "
                 "across simulated episodes only.")


@dataclass(frozen=True)
class EpisodeDiagnostics:
    n: int
    mean: float
    sd: float
    se: float
    skewness: float
    excess_kurtosis: float
    zero_fraction: float
    median: float
    mad: float
    t_ci_low: float
    t_ci_high: float
    bootstrap_ci_low: float
    bootstrap_ci_high: float
    conservative_lower: float
    conservative_upper: float
    t_bootstrap_disagreement_se: float

    @property
    def envelope_width(self) -> float:
        return self.conservative_upper - self.conservative_lower


def episode_diagnostics(diffs: np.ndarray, *, confidence: float, bootstrap_replicates: int,
                        bootstrap_seed: int) -> EpisodeDiagnostics:
    """Distribution diagnostics and both intervals for one vector of paired risk reductions."""
    d = np.asarray(diffs, dtype=float)
    if d.ndim != 1 or d.size < 2:
        raise ValueError("need a 1-D vector of at least 2 paired differences")
    if not np.isfinite(d).all():
        raise ValueError("paired differences must be finite")
    s = paired_summary(d, confidence)
    idx = bootstrap_indices(d.size, bootstrap_replicates, bootstrap_seed)
    b_lo, b_hi, _ = bootstrap_mean_ci(d, idx, confidence)
    t_lo = float(s.ci_low if s.ci_low is not None else s.mean)
    t_hi = float(s.ci_high if s.ci_high is not None else s.mean)
    b_lo_f, b_hi_f = float(b_lo[0]), float(b_hi[0])
    degenerate = np.ptp(d) <= EXACT_ZERO_TOLERANCE * max(1.0, abs(float(d.mean())))
    if degenerate:
        skew, kurt = 0.0, 0.0
    else:
        skew = float(stats.skew(d, bias=False))
        kurt = float(stats.kurtosis(d, fisher=True, bias=False))
    se = float(s.se or 0.0)
    disagreement = 0.0 if se == 0 else max(abs(t_lo - b_lo_f), abs(t_hi - b_hi_f)) / se
    return EpisodeDiagnostics(
        n=int(d.size), mean=float(s.mean), sd=float(s.sd or 0.0), se=se, skewness=skew, excess_kurtosis=kurt,
        zero_fraction=float((np.abs(d) <= EXACT_ZERO_TOLERANCE).mean()), median=float(np.median(d)),
        mad=float(stats.median_abs_deviation(d, scale="normal")), t_ci_low=t_lo, t_ci_high=t_hi,
        bootstrap_ci_low=b_lo_f, bootstrap_ci_high=b_hi_f, conservative_lower=min(t_lo, b_lo_f),
        conservative_upper=max(t_hi, b_hi_f), t_bootstrap_disagreement_se=float(disagreement),
    )


def reliability_flags(diag: EpisodeDiagnostics, scenario: str, th: ReliabilityThresholds) -> list[str]:
    """Pre-declared reliability flags for one estimate."""
    flags = []
    if diag.n < th.min_episodes:
        flags.append(FLAG_SMALL_SAMPLE)
    if diag.excess_kurtosis > th.heavy_tail_excess_kurtosis:
        flags.append(FLAG_HEAVY_TAIL)
    if abs(diag.skewness) > th.heavy_tail_abs_skewness:
        flags.append(FLAG_SKEWED)
    if th.zero_inflation_fraction <= diag.zero_fraction < 1.0:
        flags.append(FLAG_ZERO_INFLATED)
    if diag.t_bootstrap_disagreement_se > th.max_t_bootstrap_disagreement_se:
        flags.append(FLAG_DISAGREEMENT)
    if diag.envelope_width > th.wide_interval_width:
        flags.append(FLAG_WIDE)
    cov = th.documented_coverage.get(scenario)
    if cov is not None and cov < th.min_documented_coverage:
        flags.append(FLAG_UNDERCOVERAGE)
    return flags


def needs_confirmation(diag: EpisodeDiagnostics, flags: list[str]) -> bool:
    """Pre-declared screening rule: any reliability flag, or an envelope that straddles zero."""
    straddles = diag.conservative_lower <= 0 <= diag.conservative_upper and diag.envelope_width > 0
    return bool(flags) or straddles


def classify_reliability(diag: EpisodeDiagnostics, flags: list[str], confirmation_pending: bool,
                         th: ReliabilityThresholds) -> str:
    """Reliability class of the estimate a decision will be based on."""
    if diag.n < th.min_episodes:
        return INSUFFICIENT_SAMPLE
    if flags and confirmation_pending:
        return CONFIRMATION_REQUIRED
    if flags:
        return REDUCED_RELIABILITY
    return HIGHER_RELIABILITY


def decision_bounds(diag: EpisodeDiagnostics, reliability: str, policy: DecisionPolicy) -> tuple[float, float]:
    """Bounds the decision rules use: the envelope, inflated unless reliability is HIGHER."""
    if reliability == HIGHER_RELIABILITY:
        return diag.conservative_lower, diag.conservative_upper
    k = policy.reduced_reliability_inflation
    lo = diag.mean - k * (diag.mean - diag.conservative_lower)
    hi = diag.mean + k * (diag.conservative_upper - diag.mean)
    return float(lo), float(hi)
