"""Paired effect estimators on independent episodes.

Two estimands, kept apart everywhere:

* **Pulse total response** ``E[Y(t+h) | do(X=high)] - E[Y(t+h) | do(X=low)]`` for a one-step
  pulse at ``t``. It is a *total* interventional effect: it travels through every causal
  path from X to Y, direct or mediated, including lagged feedback. It is not a direct
  structural coefficient and a nonzero value does not show that an X -> Y edge exists.
* **Action risk reduction** ``mean(risk_baseline - risk_action)`` over the evaluation
  window, for a sustained action compared with its own paired baseline.

Both are estimated from per-episode paired differences, with Student-t and episode
bootstrap intervals (see :mod:`causaltwin.estimation.uncertainty` for what the
intervals do and do not cover).
"""

from __future__ import annotations

import warnings
from collections.abc import Sequence

import numpy as np
import pandas as pd
from scipy import stats

from causaltwin.estimation.config import InferenceConfig
from causaltwin.estimation.response_studies import ActionStudyRun, PulseStudyResult
from causaltwin.estimation.uncertainty import (
    bh_adjust,
    bootstrap_indices,
    bootstrap_mean_ci,
    bootstrap_ratio_ci,
    paired_summaries,
    paired_summary,
    relative_reduction,
)

EFFECT_TYPE_PULSE = "total_interventional_response"
EFFECT_TYPE_ACTION = "total_effect_on_window_mean_failure_risk"
CI_NOTE = "Monte Carlo variation across simulated episodes only; conditional on the structural model"

#: Per-cell response status at one horizon.
STATUS_DETECTED = "DETECTED"        # significant after FDR and |standardized| >= materiality threshold
STATUS_EXACT_ZERO = "EXACT_ZERO"    # identical in both arms in every paired episode
STATUS_NEGLIGIBLE = "NEGLIGIBLE"    # CI lies inside +/- threshold (standardized)
STATUS_INCONCLUSIVE = "INCONCLUSIVE"

#: Excess kurtosis above which per-episode effects are treated as heavy-tailed.
HEAVY_TAIL_KURTOSIS = 5.0
RELIABILITY_STANDARD = "standard"
RELIABILITY_REDUCED = "reduced: heavy-tailed or zero-inflated episode effects"


def tail_diagnostics(flat: np.ndarray) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Per-row excess kurtosis, fraction of exactly-zero episodes, and an interval-reliability label.

    t and percentile-bootstrap intervals assume the episode mean is close to normal. When per-episode
    effects are heavy-tailed or a mix of exact zeros and nonzero values (e.g. a response that only
    occurs in episodes where a fault has started), these intervals can be too narrow at n = 50.
    """
    zero_frac = (np.abs(flat) <= 1e-12).mean(axis=1)
    with np.errstate(all="ignore"), warnings.catch_warnings():
        # near-constant rows trigger a precision warning; their kurtosis is masked just below
        warnings.simplefilter("ignore", RuntimeWarning)
        kurt = stats.kurtosis(flat, axis=1)
    kurt = np.where(np.ptp(flat, axis=1) > 0, kurt, np.nan)
    reduced = ((zero_frac > 0) & (zero_frac < 1)) | (np.nan_to_num(kurt, nan=0.0) > HEAVY_TAIL_KURTOSIS)
    return kurt, zero_frac, [RELIABILITY_REDUCED if r else RELIABILITY_STANDARD for r in reduced]


def _scenario_seed(base: int, index: int) -> int:
    return int(np.random.SeedSequence([base, index]).generate_state(1)[0])


def response_status(q: float, std_mean: float, std_low: float, std_high: float, exact_zero: bool,
                    alpha: float, threshold: float) -> str:
    """Classify one paired response (standardized scale) at one horizon."""
    if exact_zero:
        return STATUS_EXACT_ZERO
    if np.isfinite(q) and q < alpha and abs(std_mean) >= threshold:
        return STATUS_DETECTED
    if -threshold < std_low and std_high < threshold:
        return STATUS_NEGLIGIBLE
    return STATUS_INCONCLUSIVE


def pulse_response_table(result: PulseStudyResult, inference: InferenceConfig = InferenceConfig()) -> pd.DataFrame:
    """Long-format intervention-response tensor: one row per view x scenario x source x target x horizon.

    ``q_value`` is the Benjamini-Hochberg adjustment over all non-trivial rows of a view
    (rows where the target is the source itself at horizon 0 are excluded: their response
    is the imposed contrast, not an estimate).
    """
    cfg = result.config
    lv = result.levels.set_index(["scenario", "variable"])
    frames = []
    for view in cfg.views:
        diffs = result.diffs(view)
        rows = []
        for si, scenario in enumerate(cfg.scenarios):
            n = diffs.shape[-1]
            idx = bootstrap_indices(n, inference.bootstrap_replicates, _scenario_seed(inference.bootstrap_seed, si))
            for xi, source in enumerate(cfg.sources):
                block = diffs[si, xi]  # (responses, horizons, n)
                if np.isnan(block).all():
                    continue
                flat = block.reshape(-1, n)
                s = paired_summaries(flat, inference.confidence)
                b_lo, b_hi, b_se = bootstrap_mean_ci(flat, idx, inference.confidence)
                kurt, zfrac, reliab = tail_diagnostics(flat)
                hi_mean = result.arms[view]["high"][si, xi].reshape(-1, n).mean(axis=1)
                lo_mean = result.arms[view]["low"][si, xi].reshape(-1, n).mean(axis=1)
                src = lv.loc[(scenario, source)]
                for k in range(flat.shape[0]):
                    yi, hi_ = divmod(k, len(cfg.horizons))
                    target = cfg.responses[yi]
                    scale = float(lv.loc[(scenario, target), "scale_sd"])
                    rows.append({
                        "view": view, "scenario": scenario, "source": source, "target": target,
                        "horizon": cfg.horizons[hi_], "target_unit": lv.loc[(scenario, target), "unit"],
                        "low_level": float(src["low"]), "high_level": float(src["high"]),
                        "source_unit": src["unit"], "level_delta": float(src["delta"]),
                        "mean_high_arm": hi_mean[k], "mean_low_arm": lo_mean[k],
                        "effect_mean": s["mean"][k], "effect_sd": s["sd"][k], "effect_se": s["se"][k],
                        "ci95_low": s["ci_low"][k], "ci95_high": s["ci_high"][k],
                        "bootstrap_ci95_low": b_lo[k], "bootstrap_ci95_high": b_hi[k], "bootstrap_se": b_se[k],
                        "p_value": s["p_value"][k], "n_episodes": int(s["n"][k]),
                        "max_abs_episode_diff": s["max_abs"][k], "exact_zero": bool(s["exact_zero"][k]),
                        "per_unit_effect": s["mean"][k] / float(src["delta"]),
                        "target_scale_sd": scale,
                        "standardized_effect": s["mean"][k] / scale if scale > 0 else np.nan,
                        "standardized_ci95_low": s["ci_low"][k] / scale if scale > 0 else np.nan,
                        "standardized_ci95_high": s["ci_high"][k] / scale if scale > 0 else np.nan,
                        "is_imposed_contrast": target == source and cfg.horizons[hi_] < cfg.duration,
                        "episode_effect_excess_kurtosis": kurt[k], "fraction_zero_episodes": zfrac[k],
                        "interval_reliability": reliab[k],
                    })
        frame = pd.DataFrame(rows)
        test = ~frame["is_imposed_contrast"]
        frame["q_value"] = np.nan
        frame.loc[test, "q_value"] = bh_adjust(frame.loc[test, "p_value"].to_numpy())
        frame["response_status"] = [
            "IMPOSED" if imp else response_status(q, m, lo, hi, z, inference.fdr_alpha, inference.materiality_threshold)
            for imp, q, m, lo, hi, z in zip(frame["is_imposed_contrast"], frame["q_value"],
                                            frame["standardized_effect"], frame["standardized_ci95_low"],
                                            frame["standardized_ci95_high"], frame["exact_zero"], strict=True)]
        frames.append(frame)
    out = pd.concat(frames, ignore_index=True)
    out["effect_type"] = EFFECT_TYPE_PULSE
    out["pulse_onset"] = cfg.onset
    out["pulse_duration"] = cfg.duration
    out["ci_note"] = CI_NOTE
    return out


def summarise_response_matrix(table: pd.DataFrame, view: str = "latent") -> dict[str, object]:
    """Counts of detected / zero / negligible / inconclusive responses by horizon, plus notable cells."""
    t = table[(table["view"] == view) & (table["response_status"] != "IMPOSED")]
    by_h = (t.groupby(["horizon", "response_status"]).size().unstack(fill_value=0)
            .reset_index().to_dict(orient="records"))
    ci_zero = t[(t["ci95_low"] <= 0) & (t["ci95_high"] >= 0) & ~t["exact_zero"]]
    # scenario dependence: a pair/horizon detected in some scenarios but not all
    det = t.assign(det=t["response_status"] == STATUS_DETECTED).groupby(["source", "target", "horizon"])["det"]
    n_det = det.sum()
    scen_dep = n_det[(n_det > 0) & (n_det < det.size())]
    first = (t[t["response_status"] == STATUS_DETECTED].groupby(["source", "target"])["horizon"].min()
             .rename("first_detected_horizon").reset_index())
    never = t.groupby(["source", "target"])["response_status"].apply(lambda s: not (s == STATUS_DETECTED).any())
    return {
        "view": view,
        "cells": len(t),
        "status_by_horizon": by_h,
        "cells_with_ci_including_zero_not_exact_zero": len(ci_zero),
        "same_step_detected_pairs": int((first["first_detected_horizon"] == 0).sum()),
        "first_detected_at_horizon_1_pairs": int((first["first_detected_horizon"] == 1).sum()),
        "first_detected_after_horizon_1_pairs": int((first["first_detected_horizon"] > 1).sum()),
        "pairs_never_detected": int(never.sum()),
        "scenario_dependent_pair_horizons": len(scen_dep),
        "note": "Detected = total interventional response, not a direct edge. Not detected = not detected "
                "under this experiment (pulse size, episodes, horizons), not proof of zero effect.",
    }


# --------------------------------------------------------------------------------------
# Action studies
# --------------------------------------------------------------------------------------


def action_effect_row(scenario: str, action_id: str, variable: str, value: float, per_episode: pd.DataFrame,
                      inference: InferenceConfig, boot_seed: int, window: tuple[int, int],
                      runtime: float | None) -> dict[str, object]:
    """Paired risk-reduction summary for one action in one scenario (or pooled)."""
    base = per_episode["baseline_mean_risk"].to_numpy()
    act = per_episode["intervened_mean_risk"].to_numpy()
    d = base - act
    s = paired_summary(d, inference.confidence)
    idx = bootstrap_indices(d.size, inference.bootstrap_replicates, boot_seed)
    b_lo, b_hi, b_se = bootstrap_mean_ci(d, idx, inference.confidence)
    r_lo, r_hi = bootstrap_ratio_ci(d, base, idx, inference.confidence)
    rrr = relative_reduction(float(base.mean()), s.mean)
    if s.ci_low is not None and s.ci_low > 0:
        direction = "REDUCES_RISK"
    elif s.ci_high is not None and s.ci_high < 0:
        direction = "INCREASES_RISK"
    else:
        direction = "NOT_DISTINGUISHABLE_FROM_ZERO"
    return {
        "scenario": scenario, "action_id": action_id, "intervention_variable": variable,
        "intervention_value": value, "evaluation_window": f"[{window[0]}, {window[1]})",
        "n_episodes": s.n, "baseline_mean_risk": float(base.mean()), "intervened_mean_risk": float(act.mean()),
        "absolute_risk_reduction": s.mean, "relative_risk_reduction": rrr,
        "ci95_low": s.ci_low, "ci95_high": s.ci_high,
        "bootstrap_ci95_low": float(b_lo[0]), "bootstrap_ci95_high": float(b_hi[0]),
        "rrr_bootstrap_ci95_low": r_lo, "rrr_bootstrap_ci95_high": r_hi,
        "std_error": s.se, "bootstrap_se": float(b_se[0]), "episode_effect_sd": s.sd,
        "ci95_width": s.ci_width, "p_value": s.p_value, "effect_direction": direction,
        "runtime_seconds": runtime, "effect_type": EFFECT_TYPE_ACTION, "ci_note": CI_NOTE,
    }


def action_effects_table(runs: Sequence[ActionStudyRun], inference: InferenceConfig,
                         window: tuple[int, int]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per-scenario and pooled action effects, plus the per-episode table."""
    rows = []
    per_ep = pd.concat([r.per_episode for r in runs], ignore_index=True)
    for k, r in enumerate(runs):
        rows.append(action_effect_row(r.scenario, r.action.action_id, r.action.variable, r.action.value,
                                      r.per_episode, inference, _scenario_seed(inference.bootstrap_seed, 1000 + k),
                                      window, r.runtime_seconds))
    for j, (aid, grp) in enumerate(per_ep.groupby("action_id", sort=False)):
        a = next(r.action for r in runs if r.action.action_id == aid)
        rt = sum(r.runtime_seconds for r in runs if r.action.action_id == aid)
        rows.append(action_effect_row("POOLED", aid, a.variable, a.value, grp, inference,
                                      _scenario_seed(inference.bootstrap_seed, 5000 + j), window, rt))
    return pd.DataFrame(rows), per_ep


def scenario_heterogeneity(effects: pd.DataFrame) -> pd.DataFrame:
    """Across-scenario summary per action; harmful scenarios are never averaged away."""
    rows = []
    for aid, g in effects.groupby("action_id", sort=False):
        per = g[g["scenario"] != "POOLED"]
        pooled = g[g["scenario"] == "POOLED"].iloc[0]
        arr = per["absolute_risk_reduction"].to_numpy()
        worst = per.loc[per["absolute_risk_reduction"].idxmin()]
        best = per.loc[per["absolute_risk_reduction"].idxmax()]
        helps = per[per["effect_direction"] == "REDUCES_RISK"]["scenario"].tolist()
        harms = per[per["effect_direction"] == "INCREASES_RISK"]["scenario"].tolist()
        signs = set(np.sign(arr[np.abs(arr) > 0]))
        rows.append({
            "action_id": aid, "intervention_variable": pooled["intervention_variable"],
            "intervention_value": pooled["intervention_value"], "n_scenarios": len(per),
            "pooled_ate_risk_reduction": pooled["absolute_risk_reduction"],
            "pooled_ci95_low": pooled["ci95_low"], "pooled_ci95_high": pooled["ci95_high"],
            **{f"ate_{s}": v for s, v in zip(per["scenario"], arr, strict=True)},
            "across_scenario_variance": float(np.var(arr, ddof=1)) if len(arr) > 1 else None,
            "across_scenario_range": float(arr.max() - arr.min()),
            "worst_case_scenario": worst["scenario"], "worst_case_risk_reduction": worst["absolute_risk_reduction"],
            "worst_case_ci95_low": worst["ci95_low"], "worst_case_ci95_high": worst["ci95_high"],
            "best_case_scenario": best["scenario"], "best_case_risk_reduction": best["absolute_risk_reduction"],
            "sign_consistent": len(signs) <= 1,
            "n_scenarios_helps": len(helps), "n_scenarios_harms": len(harms),
            "n_scenarios_not_distinguishable": len(per) - len(helps) - len(harms),
            "scenarios_helps": ";".join(helps), "scenarios_harms": ";".join(harms),
        })
    return pd.DataFrame(rows)


def sample_size_sensitivity(per_episode: pd.DataFrame, sizes: Sequence[int], inference: InferenceConfig) -> pd.DataFrame:
    """Effect estimate and interval width using the first ``n`` episodes of each scenario (nested prefixes)."""
    rows = []
    for (aid, scenario), g in per_episode.groupby(["action_id", "scenario"], sort=False):
        g = g.reset_index(drop=True)
        for k, n in enumerate(sizes):
            if n > len(g):
                continue
            sub = g.iloc[:n]
            d = (sub["baseline_mean_risk"] - sub["intervened_mean_risk"]).to_numpy()
            s = paired_summary(d, inference.confidence)
            idx = bootstrap_indices(n, inference.bootstrap_replicates, _scenario_seed(inference.bootstrap_seed, 9000 + k))
            b_lo, b_hi, _ = bootstrap_mean_ci(d, idx, inference.confidence)
            rows.append({"action_id": aid, "scenario": scenario, "n_episodes": n,
                         "absolute_risk_reduction": s.mean, "ci95_low": s.ci_low, "ci95_high": s.ci_high,
                         "ci95_width": s.ci_width, "bootstrap_ci95_low": float(b_lo[0]),
                         "bootstrap_ci95_high": float(b_hi[0]), "episode_effect_sd": s.sd})
    return pd.DataFrame(rows)


def downstream_changes_table(runs: Sequence[ActionStudyRun], inference: InferenceConfig) -> pd.DataFrame:
    """Paired change of each variable's window mean under each action (total effects, latent)."""
    rows = []
    for r in runs:
        for var, g in r.downstream.groupby("variable", sort=False):
            s = paired_summary(g["change"].to_numpy(), inference.confidence)
            rows.append({"scenario": r.scenario, "action_id": r.action.action_id, "variable": var,
                         "unit": g["unit"].iloc[0], "baseline_window_mean": g["baseline_window_mean"].mean(),
                         "intervened_window_mean": g["intervened_window_mean"].mean(),
                         "mean_change": s.mean, "ci95_low": s.ci_low, "ci95_high": s.ci_high,
                         "exact_zero": s.exact_zero, "effect_type": "total_effect_on_window_mean"})
    return pd.DataFrame(rows)
