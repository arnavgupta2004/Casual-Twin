"""Validation of the effect estimators (EVALUATION ONLY).

Two checks:

* **Interval coverage.** The pulse experiment is repeated with many more episodes and an
  independent seed. Its means serve as high-precision reference values; we count how
  often the main run's 95% intervals contain them. The reference is itself an estimate
  (standard error about ``1/sqrt(k)`` of the main run's, ``k`` = episode ratio), so even
  perfectly calibrated intervals are expected to cover it with probability
  ``P(|Z| < 1.96 / sqrt(1 + 1/k))`` rather than 0.95; that expectation is reported too.
  Cells whose response is exactly zero in both runs are excluded (their intervals are
  degenerate and cover trivially). Containment uses a 1e-9 relative tolerance, because
  deterministic responses (identical in every episode) give point intervals that differ
  between runs only by floating-point rounding.
* **Reachability consistency** (see :mod:`causaltwin.evaluation.intervention_validation`).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

KEY = ["view", "scenario", "source", "target", "horizon"]


def interval_coverage(main: pd.DataFrame, reference: pd.DataFrame, confidence: float = 0.95) -> dict[str, Any]:
    """Fraction of main-run intervals that contain the high-precision reference mean."""
    m = main[main["response_status"] != "IMPOSED"]
    extra = [c for c in ("interval_reliability",) if c in reference]
    r = reference[reference["response_status"] != "IMPOSED"][[*KEY, "effect_mean", "n_episodes", "exact_zero", *extra]]
    j = m.merge(r, on=KEY, suffixes=("", "_ref"))
    j = j[~(j["exact_zero"] & j["exact_zero_ref"])]
    if j.empty:
        return {"cells": 0}
    k = float(j["n_episodes_ref"].iloc[0]) / float(j["n_episodes"].iloc[0])
    z = stats.norm.ppf(0.5 + confidence / 2)
    expected = float(2 * stats.norm.cdf(z / np.sqrt(1 + 1 / k)) - 1)
    # numerical tolerance: deterministic responses give point intervals that differ between runs
    # only by floating-point rounding
    tol = 1e-9 * np.maximum(1.0, j["effect_mean_ref"].abs())
    t_cov = (j["ci95_low"] - tol <= j["effect_mean_ref"]) & (j["effect_mean_ref"] <= j["ci95_high"] + tol)
    b_cov = ((j["bootstrap_ci95_low"] - tol <= j["effect_mean_ref"])
             & (j["effect_mean_ref"] <= j["bootstrap_ci95_high"] + tol))
    j = j.assign(deterministic=j["effect_sd"].fillna(0) <= 1e-9 * np.maximum(1.0, j["effect_mean"].abs()))
    def split(col: str) -> dict[str, dict[str, float | int]]:
        return {str(v): {"cells": len(g), "t_coverage": float(t_cov[g.index].mean()),
                         "bootstrap_coverage": float(b_cov[g.index].mean())} for v, g in j.groupby(col)}

    by_view = split("view")
    return {"cells": len(j), "episode_ratio_reference_to_main": k,
            "expected_coverage_if_calibrated": expected, "t_coverage": float(t_cov.mean()),
            "bootstrap_coverage": float(b_cov.mean()), "by_view": by_view,
            "by_interval_reliability_flag_from_main_run": split("interval_reliability") if "interval_reliability" in j else None,
            "by_tail_behaviour_seen_in_reference_run": split("interval_reliability_ref")
            if "interval_reliability_ref" in j else None,
            "by_scenario": split("scenario"), "by_deterministic_response": split("deterministic"), "by_horizon": split("horizon"),
            "note": "cells exactly zero in both runs excluded; reference = independent larger run"}


def bootstrap_reproducibility(a: pd.DataFrame, b: pd.DataFrame) -> dict[str, Any]:
    """Max absolute difference between two bootstrap interval tables computed with the same seed."""
    cols = ["bootstrap_ci95_low", "bootstrap_ci95_high"]
    diff = (a[cols].to_numpy() - b[cols].to_numpy())
    return {"rows": len(a), "max_abs_difference": float(np.nanmax(np.abs(diff))) if diff.size else 0.0}
