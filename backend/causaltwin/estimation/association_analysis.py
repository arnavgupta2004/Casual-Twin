"""Observational association versus interventional response.

Observational statistics (Pearson, Spearman, OLS slope) are computed from
*observed* telemetry of factual simulations only. They are associations and
are labelled as such. They are set next to the paired intervention responses
(pulse total response by horizon, and a sustained two-level contrast) for the
same pair, in both directions. The interpretation column is produced by fixed
rules from the numbers; no conclusion is hard-coded per pair.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd
from scipy import stats

from causaltwin.estimation.config import AssociationConfig, InferenceConfig
from causaltwin.estimation.response_studies import (
    run_sustained_contrast,
    simulate_observational,
)
from causaltwin.estimation.uncertainty import paired_summary


def observational_frame(scenarios: Sequence[str], cfg: AssociationConfig) -> pd.DataFrame:
    """Observed telemetry of factual episodes (separate seed)."""
    return pd.concat([simulate_observational(s, cfg.episodes_per_scenario, cfg.seed, cfg.n_steps).to_frame("observed")
                      for s in scenarios], ignore_index=True)


def association_stats(x: np.ndarray, y: np.ndarray) -> dict[str, float | int]:
    """Pearson, Spearman and OLS slope of y on x (associations, not causal effects)."""
    if x.size < 3 or np.std(x) == 0 or np.std(y) == 0:
        return {"observational_pearson": np.nan, "observational_spearman": np.nan,
                "observational_ols_slope": np.nan, "n_observations": int(x.size)}
    return {"observational_pearson": float(stats.pearsonr(x, y)[0]),
            "observational_spearman": float(stats.spearmanr(x, y)[0]),
            "observational_ols_slope": float(np.polyfit(x, y, 1)[0]), "n_observations": int(x.size)}


def _interpret(obs_rho: float, effect: float, lo: float | None, hi: float | None, exact_zero: bool) -> str:
    assoc = f"observational Spearman {obs_rho:+.2f}"
    if exact_zero:
        return (f"{assoc}, but the paired intervention changed the target by exactly 0 in every episode: "
                "the association is not produced by this direction of influence (common causes or reverse "
                "direction)")
    if lo is not None and hi is not None and lo <= 0 <= hi:
        return f"{assoc}; interventional response not distinguishable from zero under this experiment"
    sign_obs, sign_int = np.sign(obs_rho), np.sign(effect)
    if sign_obs != 0 and sign_obs != sign_int:
        return (f"{assoc}, but the interventional response has the OPPOSITE sign: correlation does not "
                "estimate the causal effect here")
    return f"{assoc}; interventional response has the same sign (total effect, not necessarily a direct edge)"


def association_vs_intervention(observed: pd.DataFrame, responses: pd.DataFrame, levels: pd.DataFrame,
                                pairs: Sequence[tuple[str, str]], cfg: AssociationConfig,
                                inference: InferenceConfig = InferenceConfig(),
                                horizons: Sequence[int] | None = None) -> pd.DataFrame:
    """Rows: pair x direction x scenario (incl. POOLED) x effect kind (pulse horizon / sustained)."""
    scenarios = list(dict.fromkeys(observed["scenario"]))
    lv = levels.set_index(["scenario", "variable"])
    lat = responses[responses["view"] == "latent"]
    rows = []
    for pair_id, (a, b) in enumerate(pairs):
        for source, target in ((a, b), (b, a)):
            sustained: dict[str, dict[str, object]] = {}
            pooled_units = []
            for scenario in scenarios:
                src = lv.loc[(scenario, source)]
                if src["status"] == "degenerate":
                    continue
                sc = run_sustained_contrast(source, target, scenario, float(src["low"]), float(src["high"]), cfg)
                d = sc["high_arm"] - sc["low_arm"]
                pooled_units.append(d / (sc["high"] - sc["low"]))
                sustained[scenario] = {"diff": d, "delta": sc["high"] - sc["low"]}
            for scenario in [*scenarios, "POOLED"]:
                obs = observed if scenario == "POOLED" else observed[observed["scenario"] == scenario]
                base = {"pair_id": f"P{pair_id + 1}:{a}~{b}", "source": source, "target": target,
                        "scenario": scenario, "association_view": "observed",
                        **association_stats(obs[source].to_numpy(), obs[target].to_numpy())}
                # pulse total responses (latent) at each horizon
                if scenario != "POOLED":
                    p = lat[(lat["scenario"] == scenario) & (lat["source"] == source) & (lat["target"] == target)]
                    if horizons is not None:
                        p = p[p["horizon"].isin(horizons)]
                    for r in p.itertuples(index=False):
                        rows.append({**base, "effect_type": "pulse_total_response", "effect_view": "latent",
                                     "horizon": r.horizon, "effect_mean": r.effect_mean, "ci95_low": r.ci95_low,
                                     "ci95_high": r.ci95_high, "per_unit_effect": r.per_unit_effect,
                                     "standardized_effect": r.standardized_effect, "n_episodes": r.n_episodes,
                                     "exact_zero": r.exact_zero, "response_status": r.response_status,
                                     "low_level": r.low_level, "high_level": r.high_level,
                                     "interpretation": _interpret(base["observational_spearman"], r.effect_mean,
                                                                  r.ci95_low, r.ci95_high, r.exact_zero)})
                # sustained contrast, per unit of the source
                if scenario == "POOLED":
                    if not pooled_units:
                        continue
                    s = paired_summary(np.concatenate(pooled_units), inference.confidence)
                    lo_level = hi_level = None
                else:
                    if scenario not in sustained:
                        continue
                    sd = sustained[scenario]
                    s = paired_summary(np.asarray(sd["diff"]) / float(sd["delta"]), inference.confidence)  # type: ignore[arg-type]
                    lo_level, hi_level = float(lv.loc[(scenario, source), "low"]), float(lv.loc[(scenario, source), "high"])
                rows.append({**base, "effect_type": "sustained_total_response_per_unit", "effect_view": "latent",
                             "horizon": None, "effect_mean": s.mean, "ci95_low": s.ci_low, "ci95_high": s.ci_high,
                             "per_unit_effect": s.mean, "standardized_effect": np.nan, "n_episodes": s.n,
                             "exact_zero": s.exact_zero, "response_status": None,
                             "low_level": lo_level, "high_level": hi_level,
                             "interpretation": _interpret(base["observational_spearman"], s.mean, s.ci_low,
                                                          s.ci_high, s.exact_zero)})
    out = pd.DataFrame(rows)
    out["sustained_window"] = f"[{cfg.onset}, {cfg.n_steps})"
    out["note"] = ("observational_* columns are associations in observed telemetry; effect_* columns are "
                   "total interventional responses in the synthetic model, not direct coefficients")
    return out


def correlation_vs_causation_report(table: pd.DataFrame) -> str:
    """Compact markdown: for each pair/direction, pooled association next to pooled sustained effect."""
    lines = ["# Correlation versus intervention (generated from experiment outputs)", "",
             ("Association = observed telemetry of factual runs. Effect = paired do() contrast in the synthetic "
              "model (total effect, latent values), per unit of the source, sustained from step 360 to 720."), "",
             "| Source -> target | Pearson | Spearman | OLS slope | Sustained effect per unit [95% CI] | Interpretation |",
             "|---|---:|---:|---:|---|---|"]
    t = table[(table["scenario"] == "POOLED") & (table["effect_type"] == "sustained_total_response_per_unit")]
    for r in t.itertuples(index=False):
        ci = "" if r.ci95_low is None or pd.isna(r.ci95_low) else f" [{r.ci95_low:.4g}, {r.ci95_high:.4g}]"
        lines.append(f"| {r.source} -> {r.target} | {r.observational_pearson:+.3f} | {r.observational_spearman:+.3f} "
                     f"| {r.observational_ols_slope:.4g} | {r.effect_mean:.4g}{ci} | {r.interpretation} |")
    return "\n".join(lines) + "\n"
