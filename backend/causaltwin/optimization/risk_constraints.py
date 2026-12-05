"""Two kinds of guardrail, kept strictly apart.

* **Model-derived alarm warnings.** The synthetic failure-risk model contains
  reference values (e.g. ``risk_pressure_ref_bar = 3.0``). If an action moves a
  variable's window mean beyond such a reference, a warning is attached. These
  are *warnings about the synthetic model*, never safety violations, and they
  never remove an action from the feasible set by themselves (the risk effect
  already includes them).
* **Operator-defined hard limits.** Only limits an engineer has supplied and
  that passed validation are enforced. An action that violates one is
  REJECTED_CONSTRAINT. No limit exists unless it is configured.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from causaltwin.optimization.config import (
    MODEL_REFERENCE_NOTE,
    MODEL_REFERENCES,
    ModelReference,
)
from causaltwin.optimization.schemas import HardLimit


def _beyond(value: float, ref: ModelReference) -> bool:
    return value > ref.reference if ref.direction == "above" else value < ref.reference


def _worse(row: pd.Series, ref: ModelReference) -> bool:
    """The action moves the variable in its stress direction, with a CI excluding zero."""
    lo, hi = row["ci_low"], row["ci_high"]
    if pd.isna(lo) or pd.isna(hi):
        return False
    return bool(lo > 0) if ref.direction == "above" else bool(hi < 0)


def model_alarm_warnings(variable_effects: pd.DataFrame) -> pd.DataFrame:
    """Warnings where an action's intervened window mean is beyond a model reference.

    ``kind``:
      * ``NEW_EXCEEDANCE``: baseline mean within the reference, intervened mean beyond it;
      * ``WORSENED_EXCEEDANCE``: both beyond, and the action moves it further (CI excludes 0).
    """
    rows = []
    for ref in MODEL_REFERENCES:
        sub = variable_effects[variable_effects["variable"] == ref.variable]
        for _, r in sub.iterrows():
            b_beyond = _beyond(r["baseline_window_mean"], ref)
            i_beyond = _beyond(r["intervened_window_mean"], ref)
            if not i_beyond:
                continue
            if not b_beyond:
                kind = "NEW_EXCEEDANCE"
            elif _worse(r, ref):
                kind = "WORSENED_EXCEEDANCE"
            else:
                continue
            rows.append({
                "scenario": r["scenario"], "action_id": r["action_id"], "code": ref.code, "kind": kind,
                "variable": ref.variable, "unit": r["unit"], "model_reference": ref.reference,
                "reference_direction": ref.direction, "model_parameter": ref.parameter,
                "baseline_mean": r["baseline_window_mean"], "intervened_mean": r["intervened_window_mean"],
                "estimated_change": r["mean_change"], "change_ci_low": r["ci_low"], "change_ci_high": r["ci_high"],
                "n_episodes": r["n_episodes"], "note": MODEL_REFERENCE_NOTE,
            })
    cols = ["scenario", "action_id", "code", "kind", "variable", "unit", "model_reference", "reference_direction",
            "model_parameter", "baseline_mean", "intervened_mean", "estimated_change", "change_ci_low",
            "change_ci_high", "n_episodes", "note"]
    return pd.DataFrame(rows, columns=cols)


def _check(limit: HardLimit, peak: float, trough: float, mean_hi: float, mean_lo: float) -> list[str]:
    out = []
    if limit.statistic == "any_episode_peak":
        hi_val, lo_val, what = peak, trough, "episode extreme"
    else:
        hi_val, lo_val, what = mean_hi, mean_lo, "window-mean confidence bound"
    if limit.maximum is not None and hi_val > limit.maximum:
        out.append(f"{limit.variable} {what} {hi_val:.4g} {limit.unit} > maximum {limit.maximum:g}")
    if limit.minimum is not None and lo_val < limit.minimum:
        out.append(f"{limit.variable} {what} {lo_val:.4g} {limit.unit} < minimum {limit.minimum:g}")
    return out


def hard_limit_status(variable_effects: pd.DataFrame, scenario: str, action_id: str,
                      limits: tuple[HardLimit, ...]) -> dict[str, Any]:
    """Whether ``action_id`` in ``scenario`` satisfies every configured hard limit."""
    if not limits:
        return {"hard_constraints_configured": False, "hard_constraints_satisfied": True, "violations": [],
                "baseline_violations": []}
    sub = variable_effects[(variable_effects["scenario"] == scenario) & (variable_effects["action_id"] == action_id)]
    viol, base_viol = [], []
    for lim in limits:
        r = sub[sub["variable"] == lim.variable]
        if r.empty:
            raise ValueError(f"no evidence on {lim.variable} for {action_id} in {scenario}")
        r = r.iloc[0]
        for msg in _check(lim, r["intervened_peak_max"], r["intervened_trough_min"], r["intervened_mean_ci_high"],
                          r["intervened_mean_ci_low"]):
            viol.append({"variable": lim.variable, "detail": msg, "source": lim.source, "rationale": lim.rationale})
        for msg in _check(lim, r["baseline_peak_max"], r["baseline_trough_min"], r["baseline_window_mean"],
                          r["baseline_window_mean"]):
            base_viol.append({"variable": lim.variable, "detail": "baseline: " + msg})
    return {"hard_constraints_configured": True, "hard_constraints_satisfied": not viol, "violations": viol,
            "baseline_violations": base_viol}


def baseline_limit_status(variable_effects: pd.DataFrame, scenario: str, limits: tuple[HardLimit, ...]) -> dict[str, Any]:
    """Hard-limit status of doing nothing (worst baseline across this scenario's experiments)."""
    if not limits:
        return {"hard_constraints_configured": False, "hard_constraints_satisfied": True, "violations": []}
    sub = variable_effects[variable_effects["scenario"] == scenario]
    viol = []
    for lim in limits:
        r = sub[sub["variable"] == lim.variable]
        if r.empty:
            raise ValueError(f"no evidence on {lim.variable} in {scenario}")
        peak, trough = r["baseline_peak_max"].max(), r["baseline_trough_min"].min()
        mean = r["baseline_window_mean"]
        for msg in _check(lim, peak, trough, mean.max(), mean.min()):
            viol.append({"variable": lim.variable, "detail": "no intervention: " + msg, "source": lim.source,
                         "rationale": lim.rationale})
    return {"hard_constraints_configured": True, "hard_constraints_satisfied": not viol, "violations": viol}
