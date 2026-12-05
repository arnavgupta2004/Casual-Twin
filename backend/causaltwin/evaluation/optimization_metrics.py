"""Calibration metrics for the Phase 4 intervals (EVALUATION ONLY).

The decision engine's intervals are compared with the means of an independent,
much larger reference experiment. As in Phase 3, the reference is itself an
estimate, so calibrated 95% intervals are expected to cover it with
probability ``2 Phi(1.96 / sqrt(1 + n/N)) - 1`` (``n`` main episodes,
``N`` reference episodes), reported per row.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

INTERVALS = {
    "t": ("t_ci_low", "t_ci_high"),
    "bootstrap": ("bootstrap_ci_low", "bootstrap_ci_high"),
    "envelope": ("conservative_lower", "conservative_upper"),
    "decision": ("decision_lower", "decision_upper"),
}


def interval_coverage(diagnostics: pd.DataFrame, reference: pd.DataFrame, confidence: float = 0.95) -> dict[str, Any]:
    """Coverage of each interval type against the reference means, overall and by reliability class."""
    j = diagnostics.merge(reference[["scenario", "action_id", "reference_mean", "reference_n_episodes"]],
                          on=["scenario", "action_id"])
    z = stats.norm.ppf(0.5 + confidence / 2)
    ratio = j["n_episodes"] / j["reference_n_episodes"]
    j["expected_if_calibrated"] = 2 * stats.norm.cdf(z / np.sqrt(1 + ratio)) - 1
    tol = 1e-12
    for name, (lo, hi) in INTERVALS.items():
        j[f"covers_{name}"] = (j[lo] - tol <= j["reference_mean"]) & (j["reference_mean"] <= j[hi] + tol)

    def block(g: pd.DataFrame) -> dict[str, Any]:
        return {"cells": len(g), "expected_if_calibrated_mean": float(g["expected_if_calibrated"].mean()),
                **{f"{k}_coverage": float(g[f"covers_{k}"].mean()) for k in INTERVALS}}

    return {"overall": block(j),
            "by_reliability": {str(k): block(g) for k, g in j.groupby("reliability")},
            "by_scenario": {str(k): block(g) for k, g in j.groupby("scenario")},
            "by_evidence_stage": {str(k): block(g) for k, g in j.groupby("evidence_stage")},
            "note": "reference = independent larger experiment with its own seed; intervals reflect Monte Carlo "
                    "variation only", "cells": j}
