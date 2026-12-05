"""Interventional experiments on the digital twin: calibration, pulses, sustained contrasts, actions.

The simulator is used here as an *experimental system*: the code sets inputs
(``do()`` interventions) and reads outputs (trajectories). It never reads the
structural equations, the ground-truth graph or the simulator's own
descendant labels. Everything downstream (estimators, audit, association
analysis) works from the trajectories this module returns.

Pairing. ``build_batch`` derives each episode's context and its complete
exogenous noise bank (structural *and* measurement noise) from
``(seed, scenario, episode index)``. Simulating one batch twice with different
interventions therefore gives two arms that share every exogenous draw; the
arms can differ only through the intervention. :func:`check_pairing` verifies
this on every run: before the intervention onset both arms must be
bit-for-bit identical.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from causaltwin.estimation.action_catalog import ActionTemplate, get_action
from causaltwin.estimation.config import (
    ActionStudyConfig,
    AssociationConfig,
    CalibrationConfig,
    PulseStudyConfig,
)
from causaltwin.simulator.digital_twin import DigitalTwin, SimulationResult
from causaltwin.simulator.do_operator import Intervention
from causaltwin.simulator.episodes import build_batch
from causaltwin.simulator.interventions import simulate_intervention
from causaltwin.simulator.variables import VARIABLE_INDEX

FloatArray = NDArray[np.float64]
_DEGENERATE_SPAN = 1e-9


class PairingError(RuntimeError):
    """Raised when two arms of a paired experiment are not genuinely paired."""


# --------------------------------------------------------------------------------------
# Calibration: intervention levels from a separate dataset
# --------------------------------------------------------------------------------------


def simulate_observational(scenario: str, n_episodes: int, seed: int, n_steps: int = 720) -> SimulationResult:
    """Factual (no intervention) simulation of one scenario."""
    return DigitalTwin().simulate(build_batch(scenario, n_episodes, seed, n_steps))


def calibrate_levels(variables: Sequence[str], responses: Sequence[str], scenarios: Sequence[str],
                     cfg: CalibrationConfig = CalibrationConfig()) -> pd.DataFrame:
    """Scenario-specific low/high intervention levels and response scales.

    For every scenario a calibration dataset (``cfg.seed``, never used for
    estimation) is simulated. From its *observed* telemetry:

    * ``low``/``high`` = the ``cfg.low_quantile``/``cfg.high_quantile`` quantiles of each source
      variable over all timesteps and episodes, validated against the physical range;
    * ``scale_sd`` = the observed standard deviation of each response variable (used to
      standardize effects).

    ``status`` is ``ok``, ``clipped`` (quantile moved into the physical range) or
    ``degenerate`` (low and high coincide, so no contrast can be formed; e.g. a
    controller output that is saturated in that scenario).
    """
    rows = []
    for scenario in scenarios:
        obs = simulate_observational(scenario, cfg.episodes_per_scenario, cfg.seed, cfg.n_steps).observed
        for name in dict.fromkeys([*variables, *responses]):
            spec = VARIABLE_INDEX[name]
            values = obs[name].ravel()
            q_low, q_high = (float(np.quantile(values, q)) for q in (cfg.low_quantile, cfg.high_quantile))
            low = float(np.clip(q_low, spec.valid_min, spec.valid_max))
            high = float(np.clip(q_high, spec.valid_min, spec.valid_max))
            status = "clipped" if (low != q_low or high != q_high) else "ok"
            if high - low <= _DEGENERATE_SPAN * max(1.0, abs(high)):
                status = "degenerate"
            rows.append({
                "scenario": scenario, "variable": name, "unit": spec.unit,
                "is_source": name in variables, "low": low, "high": high, "delta": high - low,
                "quantile_low": cfg.low_quantile, "quantile_high": cfg.high_quantile,
                "raw_quantile_low": q_low, "raw_quantile_high": q_high,
                "valid_min": spec.valid_min, "valid_max": spec.valid_max,
                "scale_sd": float(values.std(ddof=1)), "scale_source": "observed calibration telemetry",
                "status": status, "calibration_seed": cfg.seed,
                "calibration_episodes": cfg.episodes_per_scenario,
            })
    return pd.DataFrame(rows)


def check_level_ranges(levels: pd.DataFrame) -> None:
    """Every usable level must lie inside its variable's physical range."""
    use = levels[levels["is_source"] & (levels["status"] != "degenerate")]
    bad = use[(use["low"] < use["valid_min"]) | (use["high"] > use["valid_max"]) | (use["low"] >= use["high"])]
    if not bad.empty:
        raise ValueError(f"invalid intervention levels:\n{bad[['scenario', 'variable', 'low', 'high']]}")


# --------------------------------------------------------------------------------------
# Pairing checks
# --------------------------------------------------------------------------------------


def check_pairing(a: SimulationResult, b: SimulationResult, onset: int) -> float:
    """Verify two arms are paired; return the max abs pre-onset difference (must be 0)."""
    if a.episode_ids != b.episode_ids or a.scenarios != b.scenarios:
        raise PairingError("arms simulate different episodes")
    worst = 0.0
    for view in (a.latent, a.observed):
        other = b.latent if view is a.latent else b.observed
        for name, arr in view.items():
            if onset > 0:
                worst = max(worst, float(np.max(np.abs(arr[:onset] - other[name][:onset]))))
    if worst != 0.0:
        raise PairingError(f"arms differ before the intervention onset (max |diff| = {worst})")
    return worst


# --------------------------------------------------------------------------------------
# One-step pulse study
# --------------------------------------------------------------------------------------


@dataclass
class PulseStudyResult:
    """Responses of every target at every horizon, for both arms, by view.

    ``arms[view][arm]`` has shape ``(scenarios, sources, responses, horizons, episodes)``;
    entries are NaN where the source's levels are degenerate in that scenario.
    """

    config: PulseStudyConfig
    levels: pd.DataFrame
    arms: dict[str, dict[str, FloatArray]]
    episode_ids: dict[str, tuple[str, ...]]
    pairing_max_pre_onset_diff: float
    runtime_seconds: float
    skipped: list[dict[str, str]] = field(default_factory=list)

    def diffs(self, view: str) -> FloatArray:
        """``Y(high) - Y(low)`` per episode, same shape as the arms."""
        return self.arms[view]["high"] - self.arms[view]["low"]

    def axis(self, name: str) -> tuple[Any, ...]:
        c = self.config
        return {"scenario": c.scenarios, "source": c.sources, "response": c.responses, "horizon": c.horizons}[name]


def pulse_interventions(source: str, low: float, high: float, onset: int, duration: int) -> tuple[Intervention, Intervention]:
    """The two arms of a one-step (or ``duration``-step) pulse."""
    end = onset + duration
    return Intervention(source, low, onset, end), Intervention(source, high, onset, end)


def run_pulse_study(cfg: PulseStudyConfig, levels: pd.DataFrame | None = None) -> PulseStudyResult:
    """Run ``do(X=low)`` and ``do(X=high)`` pulses for every source on the same episodes of every scenario."""
    t0 = time.perf_counter()
    if levels is None:
        levels = calibrate_levels(cfg.sources, cfg.responses, cfg.scenarios, cfg.calibration)
    check_level_ranges(levels)
    lv = levels.set_index(["scenario", "variable"])
    shape = (len(cfg.scenarios), len(cfg.sources), len(cfg.responses), len(cfg.horizons), cfg.episodes_per_scenario)
    arms = {v: {"low": np.full(shape, np.nan), "high": np.full(shape, np.nan)} for v in cfg.views}
    steps = np.array([cfg.onset + h for h in cfg.horizons])
    twin = DigitalTwin()
    ids: dict[str, tuple[str, ...]] = {}
    worst = 0.0
    skipped: list[dict[str, str]] = []
    for si, scenario in enumerate(cfg.scenarios):
        batch = build_batch(scenario, cfg.episodes_per_scenario, cfg.seed, cfg.n_steps)
        ids[scenario] = batch.episode_ids
        for xi, source in enumerate(cfg.sources):
            row = lv.loc[(scenario, source)]
            if row["status"] == "degenerate":
                skipped.append({"scenario": scenario, "source": source, "reason": "degenerate calibration levels"})
                continue
            iv_low, iv_high = pulse_interventions(source, float(row["low"]), float(row["high"]), cfg.onset, cfg.duration)
            res = {"low": twin.simulate(batch, (iv_low,)), "high": twin.simulate(batch, (iv_high,))}
            worst = max(worst, check_pairing(res["low"], res["high"], cfg.onset))
            for view in cfg.views:
                for arm, r in res.items():
                    values = r.latent if view == "latent" else r.observed
                    for yi, target in enumerate(cfg.responses):
                        arms[view][arm][si, xi, yi] = values[target][steps]
    return PulseStudyResult(cfg, levels, arms, ids, worst, time.perf_counter() - t0, skipped)


# --------------------------------------------------------------------------------------
# Sustained two-level contrast (for the association comparison)
# --------------------------------------------------------------------------------------


def run_sustained_contrast(source: str, target: str, scenario: str, low: float, high: float,
                           cfg: AssociationConfig) -> dict[str, Any]:
    """``do(X=high)`` vs ``do(X=low)`` from ``cfg.onset`` to the end; per-episode mean of Y over that window.

    Returns latent per-episode window means for both arms (paired) and the levels.
    """
    batch = build_batch(scenario, cfg.sustained_episodes_per_scenario, cfg.sustained_seed, cfg.n_steps)
    twin = DigitalTwin()
    lo = twin.simulate(batch, (Intervention(source, low, cfg.onset, None),))
    hi = twin.simulate(batch, (Intervention(source, high, cfg.onset, None),))
    check_pairing(lo, hi, cfg.onset)
    window = slice(cfg.onset, cfg.n_steps)
    return {"low_arm": lo.latent[target][window].mean(axis=0), "high_arm": hi.latent[target][window].mean(axis=0),
            "low": low, "high": high, "episode_ids": batch.episode_ids}


# --------------------------------------------------------------------------------------
# Sustained action studies (baseline vs action)
# --------------------------------------------------------------------------------------


@dataclass
class ActionStudyRun:
    """Per-episode paired outcome of one action template in one scenario."""

    scenario: str
    action: ActionTemplate
    per_episode: pd.DataFrame
    downstream: pd.DataFrame
    runtime_seconds: float
    pairing_max_pre_onset_diff: float


def run_action_study(scenario: str, action_id: str, cfg: ActionStudyConfig,
                     n_episodes: int | None = None) -> ActionStudyRun:
    """Baseline versus ``do(action)`` from ``cfg.onset`` to the episode end, on identical episodes.

    Uses the Phase 1 :func:`simulate_intervention`. Every action in a scenario
    is run with the same seed, so all actions are evaluated on the same
    episodes and each has its own paired baseline. Only trajectories are read
    from the comparison object.
    """
    action = get_action(action_id)
    n = n_episodes or cfg.episodes_per_scenario
    t0 = time.perf_counter()
    comp = simulate_intervention(scenario, [action.intervention(cfg.onset)], n_episodes=n, seed=cfg.seed,
                                 n_steps=cfg.n_steps, evaluation_start=cfg.evaluation_start,
                                 evaluation_end=cfg.evaluation_end)
    worst = check_pairing(comp.baseline, comp.intervened, cfg.onset)
    window = slice(cfg.evaluation_start, cfg.evaluation_end)
    base_risk = comp.baseline.latent["failure_risk"][window]
    int_risk = comp.intervened.latent["failure_risk"][window]
    if np.any((base_risk < 0) | (base_risk > 1) | (int_risk < 0) | (int_risk > 1)):
        raise ValueError("failure_risk left [0, 1]")
    per_episode = pd.DataFrame({
        "scenario": scenario, "action_id": action.action_id, "episode_id": comp.baseline.episode_ids,
        "baseline_mean_risk": base_risk.mean(axis=0), "intervened_mean_risk": int_risk.mean(axis=0),
    })
    per_episode["risk_reduction"] = per_episode["baseline_mean_risk"] - per_episode["intervened_mean_risk"]
    down = []
    for name in (*VARIABLE_INDEX,):
        if name == "failure_event":
            continue
        bw = comp.baseline.latent[name][window]
        iw = comp.intervened.latent[name][window]
        b, i = bw.mean(axis=0), iw.mean(axis=0)
        down.append(pd.DataFrame({"scenario": scenario, "action_id": action.action_id, "variable": name,
                                  "unit": VARIABLE_INDEX[name].unit, "episode_id": comp.baseline.episode_ids,
                                  "baseline_window_mean": b, "intervened_window_mean": i,
                                  "change": i - b,
                                  # window extremes per episode (used for operator-defined hard limits)
                                  "baseline_window_max": bw.max(axis=0), "baseline_window_min": bw.min(axis=0),
                                  "intervened_window_max": iw.max(axis=0), "intervened_window_min": iw.min(axis=0)}))
    return ActionStudyRun(scenario, action, per_episode, pd.concat(down, ignore_index=True),
                          time.perf_counter() - t0, worst)
