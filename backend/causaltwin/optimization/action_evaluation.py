"""Independent screening and confirmation experiments for the seven action templates.

Design (pre-declared; see docs/optimization_methodology.md):

1. **Screening.** Every action in every scenario, ``screening_episodes``
   paired episodes, seed ``screening_seed`` (never a Phase 3 seed). Within a
   scenario all actions share the same episodes, as in Phase 3.
2. **Flagging.** :func:`~causaltwin.optimization.uncertainty_policy.needs_confirmation`
   on the screening estimate: any reliability flag, or an envelope that
   straddles zero.
3. **Confirmation.** Each flagged combination is re-run from scratch with
   ``confirmation_episodes`` new episodes and seed ``confirmation_seed``.
4. **Final dataset.** A flagged combination is decided on its confirmation
   data **only**; the screening episodes are not pooled in (pooling after a
   data-dependent look would bias the interval). An unflagged combination is
   decided on its screening data. Neither choice depends on which result looks
   more favourable.

Simulation reuses Phase 3's :func:`~causaltwin.estimation.response_studies.run_action_study`
(the Phase 1 ``simulate_intervention`` with paired baselines). Large runs are
split into chunks; chunk ``k`` uses the seed derived from ``(seed, k)`` so that
every action in a scenario still sees the same episodes.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from causaltwin.estimation.action_catalog import get_action
from causaltwin.estimation.config import ActionStudyConfig
from causaltwin.estimation.response_studies import run_action_study
from causaltwin.estimation.uncertainty import paired_summary
from causaltwin.optimization.config import (
    DecisionPolicy,
    ExperimentConfig,
    ReliabilityThresholds,
)
from causaltwin.optimization.uncertainty_policy import (
    FLAG_SIGN_UNRESOLVED,
    classify_reliability,
    decision_bounds,
    episode_diagnostics,
    needs_confirmation,
    reliability_flags,
)

EFFECT_TYPE = "total_effect_of_sustained_action_on_window_mean_failure_risk"


def chunk_seeds(seed: int, n_episodes: int, chunk: int) -> list[tuple[int, int]]:
    """``[(chunk_seed, episodes), ...]`` covering ``n_episodes``; deterministic in ``seed``."""
    out, k, left = [], 0, n_episodes
    while left > 0:
        m = min(chunk, left)
        out.append((int(np.random.SeedSequence([seed, k]).generate_state(1)[0]), m))
        left -= m
        k += 1
    return out


def run_action_experiment(scenario: str, action_id: str, seed: int, n_episodes: int,
                          cfg: ExperimentConfig) -> tuple[pd.DataFrame, pd.DataFrame, list[int]]:
    """Paired baseline-vs-action episodes. Returns per-episode risks, per-episode variables, chunk seeds."""
    per, down, seeds = [], [], []
    for chunk_seed, m in chunk_seeds(seed, n_episodes, cfg.chunk_episodes):
        acfg = ActionStudyConfig(seed=chunk_seed, episodes_per_scenario=m, onset=cfg.onset,
                                 evaluation_start=cfg.onset, evaluation_end=cfg.evaluation_end,
                                 n_steps=cfg.evaluation_end)
        run = run_action_study(scenario, action_id, acfg)
        if run.pairing_max_pre_onset_diff != 0.0:
            raise RuntimeError(f"pairing broken for {action_id} in {scenario}")
        per.append(run.per_episode)
        down.append(run.downstream)
        seeds.append(chunk_seed)
    return pd.concat(per, ignore_index=True), pd.concat(down, ignore_index=True), seeds


def _boot_seed(base: int, si: int, ai: int, stage: int) -> int:
    return int(np.random.SeedSequence([base, si, ai, stage]).generate_state(1)[0])


def summarise(diffs: np.ndarray, scenario: str, si: int, ai: int, stage: int, cfg: ExperimentConfig,
              th: ReliabilityThresholds) -> tuple[Any, list[str]]:
    diag = episode_diagnostics(diffs, confidence=cfg.confidence, bootstrap_replicates=cfg.bootstrap_replicates,
                               bootstrap_seed=_boot_seed(cfg.bootstrap_seed, si, ai, stage))
    return diag, reliability_flags(diag, scenario, th)


def variable_effects(down: pd.DataFrame, confidence: float) -> pd.DataFrame:
    """Per-variable paired window-mean change and extremes for one action in one scenario."""
    rows = []
    for var, g in down.groupby("variable", sort=False):
        ch = paired_summary(g["change"].to_numpy(), confidence)
        im = paired_summary(g["intervened_window_mean"].to_numpy(), confidence)
        rows.append({
            "scenario": g["scenario"].iloc[0], "action_id": g["action_id"].iloc[0], "variable": var,
            "unit": g["unit"].iloc[0], "n_episodes": len(g),
            "baseline_window_mean": g["baseline_window_mean"].mean(),
            "intervened_window_mean": g["intervened_window_mean"].mean(),
            "mean_change": ch.mean, "ci_low": ch.ci_low, "ci_high": ch.ci_high, "change_exact_zero": ch.exact_zero,
            "intervened_mean_ci_low": im.ci_low, "intervened_mean_ci_high": im.ci_high,
            "intervened_peak_max": g["intervened_window_max"].max(),
            "intervened_peak_q95": g["intervened_window_max"].quantile(0.95),
            "intervened_trough_min": g["intervened_window_min"].min(),
            "intervened_trough_q05": g["intervened_window_min"].quantile(0.05),
            "baseline_peak_max": g["baseline_window_max"].max(),
            "baseline_trough_min": g["baseline_window_min"].min(),
            "effect_type": "total_effect_on_window_mean (latent)",
        })
    return pd.DataFrame(rows)


@dataclass
class ExperimentResult:
    diagnostics: pd.DataFrame          # one row per scenario-action: final evidence + screening summary
    per_episode: pd.DataFrame          # final-dataset paired risks (stage-labelled)
    screening_per_episode: pd.DataFrame
    variable_effects: pd.DataFrame     # final-dataset downstream changes and extremes
    timings: dict[str, float] = field(default_factory=dict)
    seeds: dict[str, Any] = field(default_factory=dict)


def _row(scenario: str, action_id: str, stage: str, seed: int, chunk: list[int], base: np.ndarray,
         act: np.ndarray, diag: Any, flags: list[str], pending: bool, th: ReliabilityThresholds,
         policy: DecisionPolicy) -> dict[str, Any]:
    a = get_action(action_id)
    rel = classify_reliability(diag, flags, pending, th)
    lo, hi = decision_bounds(diag, rel, policy)
    return {
        "scenario": scenario, "action_id": action_id, "intervention_variable": a.variable,
        "intervention_value": a.value, "evidence_stage": stage, "seed": seed,
        "chunk_seeds": ";".join(map(str, chunk)), "n_episodes": diag.n,
        "baseline_mean_risk": float(base.mean()), "intervened_mean_risk": float(act.mean()),
        "mean_risk_reduction": diag.mean, "sd": diag.sd, "se": diag.se, "skewness": diag.skewness,
        "excess_kurtosis": diag.excess_kurtosis, "zero_fraction": diag.zero_fraction, "median": diag.median,
        "mad": diag.mad, "t_ci_low": diag.t_ci_low, "t_ci_high": diag.t_ci_high,
        "bootstrap_ci_low": diag.bootstrap_ci_low, "bootstrap_ci_high": diag.bootstrap_ci_high,
        "t_bootstrap_disagreement_se": diag.t_bootstrap_disagreement_se,
        "conservative_lower": diag.conservative_lower, "conservative_upper": diag.conservative_upper,
        "envelope_width": diag.envelope_width, "decision_lower": lo, "decision_upper": hi,
        "reliability": rel, "reliability_flags": ";".join(flags), "effect_type": EFFECT_TYPE,
    }


def run_experiments(cfg: ExperimentConfig, th: ReliabilityThresholds, policy: DecisionPolicy,
                    log: Any = None) -> ExperimentResult:
    """Screening, adaptive confirmation and final evidence for every scenario-action combination."""
    say = log or (lambda *_: None)
    t0 = time.perf_counter()
    rows, final_per, screen_per, var_eff = [], [], [], []
    seeds: dict[str, Any] = {"screening": cfg.screening_seed, "confirmation": cfg.confirmation_seed,
                             "bootstrap": cfg.bootstrap_seed, "screening_chunks": {}, "confirmation_chunks": {}}
    t_screen = t_conf = 0.0
    n_confirmed = 0
    for si, scenario in enumerate(cfg.scenarios):
        for ai, action_id in enumerate(cfg.action_ids):
            ts = time.perf_counter()
            per, down, ch = run_action_experiment(scenario, action_id, cfg.screening_seed, cfg.screening_episodes, cfg)
            seeds["screening_chunks"][scenario] = ch
            d = per["risk_reduction"].to_numpy()
            sdiag, sflags = summarise(d, scenario, si, ai, 0, cfg, th)
            triggers = list(sflags)
            if needs_confirmation(sdiag, sflags) and not sflags:
                triggers.append(FLAG_SIGN_UNRESOLVED)
            flagged = bool(triggers)
            screen_per.append(per.assign(evidence_stage="screening"))
            t_screen += time.perf_counter() - ts
            screening_cols = {"screening_n_episodes": sdiag.n, "screening_mean": sdiag.mean,
                              "screening_conservative_lower": sdiag.conservative_lower,
                              "screening_conservative_upper": sdiag.conservative_upper,
                              "screening_flags": ";".join(sflags), "confirmation_triggers": ";".join(triggers),
                              "confirmation_run": False}
            if flagged and cfg.run_confirmation:
                tc = time.perf_counter()
                per, down, ch = run_action_experiment(scenario, action_id, cfg.confirmation_seed,
                                                      cfg.confirmation_episodes, cfg)
                seeds["confirmation_chunks"][scenario] = ch
                d = per["risk_reduction"].to_numpy()
                diag, flags = summarise(d, scenario, si, ai, 1, cfg, th)
                row = _row(scenario, action_id, "confirmation", cfg.confirmation_seed, ch,
                           per["baseline_mean_risk"].to_numpy(), per["intervened_mean_risk"].to_numpy(), diag, flags,
                           False, th, policy)
                screening_cols["confirmation_run"] = True
                n_confirmed += 1
                t_conf += time.perf_counter() - tc
                final_per.append(per.assign(evidence_stage="confirmation"))
            else:
                pending = flagged and not cfg.run_confirmation
                row = _row(scenario, action_id, "screening", cfg.screening_seed, ch,
                           per["baseline_mean_risk"].to_numpy(), per["intervened_mean_risk"].to_numpy(), sdiag,
                           sflags, pending, th, policy)
                final_per.append(per.assign(evidence_stage="screening"))
            rows.append({**row, **screening_cols})
            var_eff.append(variable_effects(down, cfg.confidence))
            say(f"{scenario:<19} {action_id:<20} stage={row['evidence_stage']:<12} n={row['n_episodes']:<4} "
                f"ARR={row['mean_risk_reduction']:+.4f} [{row['conservative_lower']:+.4f}, "
                f"{row['conservative_upper']:+.4f}] {row['reliability']}")
    return ExperimentResult(
        pd.DataFrame(rows), pd.concat(final_per, ignore_index=True), pd.concat(screen_per, ignore_index=True),
        pd.concat(var_eff, ignore_index=True),
        {"screening_s": t_screen, "confirmation_s": t_conf, "total_s": time.perf_counter() - t0,
         "combinations_confirmed": n_confirmed}, seeds)


def replication_against_phase3(diagnostics: pd.DataFrame, phase3_effects: pd.DataFrame) -> pd.DataFrame:
    """Does the independent final estimate agree with the exploratory Phase 3 estimate?"""
    p3 = phase3_effects[phase3_effects["scenario"] != "POOLED"].set_index(["scenario", "action_id"])
    rows = []
    for r in diagnostics.itertuples(index=False):
        q = p3.loc[(r.scenario, r.action_id)]
        p3_lo = min(q["ci95_low"], q["bootstrap_ci95_low"])
        p3_hi = max(q["ci95_high"], q["bootstrap_ci95_high"])
        rows.append({"scenario": r.scenario, "action_id": r.action_id,
                     "phase3_n_episodes": int(q["n_episodes"]), "phase3_mean": float(q["absolute_risk_reduction"]),
                     "phase3_envelope_low": p3_lo, "phase3_envelope_high": p3_hi,
                     "final_n_episodes": r.n_episodes, "final_mean": r.mean_risk_reduction,
                     "final_conservative_lower": r.conservative_lower, "final_conservative_upper": r.conservative_upper,
                     "same_sign": bool(np.sign(q["absolute_risk_reduction"]) == np.sign(r.mean_risk_reduction)),
                     "final_mean_inside_phase3_envelope": bool(p3_lo <= r.mean_risk_reduction <= p3_hi),
                     "envelopes_overlap": bool(p3_lo <= r.conservative_upper and r.conservative_lower <= p3_hi)})
    return pd.DataFrame(rows)
