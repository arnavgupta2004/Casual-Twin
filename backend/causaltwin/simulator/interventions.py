"""Paired baseline-versus-intervention experiments on the digital twin.

A comparison simulates the *same* episodes twice: once factually and once
with some structural equations replaced by ``do()`` constants. Both runs share
the episode context and every exogenous noise draw (common random numbers),
so any difference between the two trajectories is caused by the
intervention alone. Variables that are not causal descendants of the
intervened variables are therefore bit-for-bit identical in both runs.

Validity note: these are interventional effects *in the synthetic SCM*. They
are exact ground truth for the digital twin; they are not evidence about any
real compressor.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from causaltwin.simulator.digital_twin import DigitalTwin, SimulationResult
from causaltwin.simulator.episodes import DEFAULT_EPISODE_STEPS, build_batch
from causaltwin.simulator.do_operator import Intervention, InterventionError, validate_interventions
from causaltwin.simulator.graph import descendants
from causaltwin.simulator.parameters import DEFAULT_PARAMETERS, SimulationParameters
from causaltwin.simulator.scenarios import ScenarioName
from causaltwin.simulator.variables import VARIABLE_NAMES

__all__ = [
    "Intervention",
    "InterventionComparison",
    "InterventionRanking",
    "RankedIntervention",
    "VariableChange",
    "compare_interventions",
    "simulate_baseline",
    "simulate_intervention",
]

_CHANGE_TOLERANCE = 0.0  # paired runs share noise, so non-descendants must match exactly


@dataclass(frozen=True)
class VariableChange:
    """Effect of an intervention on one variable over the evaluation window (latent values)."""

    variable: str
    baseline_mean: float
    intervened_mean: float
    mean_difference: float
    max_abs_difference: float
    is_ground_truth_descendant: bool
    changed: bool


@dataclass(frozen=True)
class EffectEstimate:
    """Paired Monte Carlo estimate of the reduction in mean failure risk.

    The uncertainty reflects variation across simulated episodes (exogenous
    context and noise) only, not uncertainty about the model itself.
    """

    baseline_risk: float
    intervened_risk: float
    absolute_risk_reduction: float
    relative_risk_reduction: float | None
    std_error: float | None
    ci95_low: float | None
    ci95_high: float | None
    n_episodes: int


def _paired_effect(baseline: np.ndarray, intervened: np.ndarray) -> EffectEstimate:
    diff = baseline - intervened
    n = diff.size
    base_mean = float(baseline.mean())
    arr = float(diff.mean())
    rrr = arr / base_mean if base_mean > 0 else None
    if n > 1:
        se = float(diff.std(ddof=1) / np.sqrt(n))
        half = float(stats.t.ppf(0.975, df=n - 1) * se)
        low, high = arr - half, arr + half
    else:
        se = low = high = None
    return EffectEstimate(
        baseline_risk=base_mean,
        intervened_risk=float(intervened.mean()),
        absolute_risk_reduction=arr,
        relative_risk_reduction=rrr,
        std_error=se,
        ci95_low=low,
        ci95_high=high,
        n_episodes=n,
    )


def _window_slice(start: int, end: int | None, n_steps: int) -> slice:
    end = n_steps if end is None else end
    if not (0 <= start < end <= n_steps):
        raise InterventionError(f"invalid evaluation window [{start}, {end}) for {n_steps} steps")
    return slice(start, end)


def _variable_changes(
    baseline: SimulationResult, intervened: SimulationResult, window: slice, targets: Sequence[str]
) -> tuple[VariableChange, ...]:
    affected: set[str] = set(targets)
    for target in targets:
        affected |= descendants(target)
    changes = []
    for name in VARIABLE_NAMES:
        b = baseline.latent[name][window]
        i = intervened.latent[name][window]
        max_abs = float(np.max(np.abs(i - b)))
        changes.append(
            VariableChange(
                variable=name,
                baseline_mean=float(b.mean()),
                intervened_mean=float(i.mean()),
                mean_difference=float(i.mean() - b.mean()),
                max_abs_difference=max_abs,
                is_ground_truth_descendant=name in affected,
                changed=max_abs > _CHANGE_TOLERANCE,
            )
        )
    return tuple(changes)


@dataclass(frozen=True)
class InterventionComparison:
    """Result of a paired baseline-versus-intervention simulation."""

    scenario: str
    seed: int
    interventions: tuple[Intervention, ...]
    evaluation_start: int
    evaluation_end: int
    baseline: SimulationResult
    intervened: SimulationResult
    effect: EffectEstimate
    final_step_effect: EffectEstimate
    per_episode: pd.DataFrame
    downstream_changes: tuple[VariableChange, ...]

    @property
    def baseline_risk(self) -> float:
        """Mean failure risk over the evaluation window without intervention."""
        return self.effect.baseline_risk

    @property
    def intervened_risk(self) -> float:
        """Mean failure risk over the evaluation window under the intervention."""
        return self.effect.intervened_risk

    @property
    def absolute_risk_reduction(self) -> float:
        """``baseline_risk - intervened_risk`` (positive = intervention helps)."""
        return self.effect.absolute_risk_reduction

    @property
    def relative_risk_reduction(self) -> float | None:
        """``absolute_risk_reduction / baseline_risk``."""
        return self.effect.relative_risk_reduction

    def baseline_frame(self, view: str = "latent") -> pd.DataFrame:
        """Baseline telemetry as a DataFrame."""
        return self.baseline.to_frame(view)

    def intervened_frame(self, view: str = "latent") -> pd.DataFrame:
        """Intervened telemetry as a DataFrame."""
        return self.intervened.to_frame(view)

    def summary(self) -> dict[str, Any]:
        """JSON-serializable summary without the full telemetry."""
        return {
            "scenario": self.scenario,
            "seed": self.seed,
            "interventions": [
                {"variable": iv.variable, "value": iv.value, "start_step": iv.start_step,
                 "end_step": iv.end_step, "notation": iv.describe()}
                for iv in self.interventions
            ],
            "evaluation_window": [self.evaluation_start, self.evaluation_end],
            "window_mean_risk": self.effect.__dict__,
            "final_step_risk": self.final_step_effect.__dict__,
            "downstream_changes": [c.__dict__ for c in self.downstream_changes],
        }


def simulate_baseline(
    scenario: ScenarioName | str,
    n_episodes: int = 1,
    seed: int = 0,
    n_steps: int | None = None,
    params: SimulationParameters = DEFAULT_PARAMETERS,
) -> SimulationResult:
    """Factual simulation of ``n_episodes`` episodes of ``scenario``."""
    batch = build_batch(scenario, n_episodes, seed, n_steps or DEFAULT_EPISODE_STEPS, params)
    return DigitalTwin(params).simulate(batch)


def simulate_intervention(
    scenario: ScenarioName | str,
    interventions: Sequence[Intervention],
    n_episodes: int = 1,
    seed: int = 0,
    n_steps: int | None = None,
    params: SimulationParameters = DEFAULT_PARAMETERS,
    evaluation_start: int | None = None,
    evaluation_end: int | None = None,
) -> InterventionComparison:
    """Paired factual and interventional simulation of the same episodes.

    Args:
        scenario: Scenario to simulate.
        interventions: Joint hard interventions (applied simultaneously).
        n_episodes: Number of paired episodes (Monte Carlo sample size).
        seed: Global seed; episodes are derived deterministically from it.
        n_steps: Recorded steps per episode (default 720).
        params: Model parameters.
        evaluation_start: First step of the risk-evaluation window
            (default: earliest intervention start).
        evaluation_end: End of the window, exclusive (default: episode end).
    """
    interventions = tuple(interventions)
    if not interventions:
        raise InterventionError("at least one intervention is required")
    steps = n_steps or DEFAULT_EPISODE_STEPS
    validate_interventions(interventions, steps)
    start = min(iv.start_step for iv in interventions) if evaluation_start is None else evaluation_start
    window = _window_slice(start, evaluation_end, steps)

    batch = build_batch(scenario, n_episodes, seed, steps, params)
    twin = DigitalTwin(params)
    baseline = twin.simulate(batch)
    intervened = twin.simulate(batch, interventions)
    return _build_comparison(scenario, seed, interventions, window, baseline, intervened)


def _build_comparison(
    scenario: ScenarioName | str,
    seed: int,
    interventions: tuple[Intervention, ...],
    window: slice,
    baseline: SimulationResult,
    intervened: SimulationResult,
) -> InterventionComparison:
    base_risk = baseline.latent["failure_risk"][window]
    int_risk = intervened.latent["failure_risk"][window]
    per_episode = pd.DataFrame(
        {
            "episode_id": baseline.episode_ids,
            "baseline_mean_risk": base_risk.mean(axis=0),
            "intervened_mean_risk": int_risk.mean(axis=0),
            "baseline_final_risk": base_risk[-1],
            "intervened_final_risk": int_risk[-1],
            "baseline_failure_events": baseline.latent["failure_event"][window].sum(axis=0),
            "intervened_failure_events": intervened.latent["failure_event"][window].sum(axis=0),
        }
    )
    return InterventionComparison(
        scenario=ScenarioName(scenario).value,
        seed=seed,
        interventions=interventions,
        evaluation_start=window.start,
        evaluation_end=window.stop,
        baseline=baseline,
        intervened=intervened,
        effect=_paired_effect(base_risk.mean(axis=0), int_risk.mean(axis=0)),
        final_step_effect=_paired_effect(base_risk[-1], int_risk[-1]),
        per_episode=per_episode,
        downstream_changes=_variable_changes(
            baseline, intervened, window, [iv.variable for iv in interventions]
        ),
    )


@dataclass(frozen=True)
class RankedIntervention:
    """One candidate of an intervention ranking."""

    label: str
    comparison: InterventionComparison


@dataclass(frozen=True)
class InterventionRanking:
    """Candidates sorted by absolute reduction of window-mean failure risk (largest first)."""

    scenario: str
    seed: int
    n_episodes: int
    evaluation_start: int
    evaluation_end: int
    baseline: SimulationResult
    candidates: tuple[RankedIntervention, ...]

    def table(self) -> pd.DataFrame:
        """Tabular summary of the ranking."""
        rows = []
        for rank, cand in enumerate(self.candidates, start=1):
            e = cand.comparison.effect
            rows.append(
                {
                    "rank": rank,
                    "label": cand.label,
                    "interventions": "; ".join(iv.describe() for iv in cand.comparison.interventions),
                    "baseline_risk": e.baseline_risk,
                    "intervened_risk": e.intervened_risk,
                    "absolute_risk_reduction": e.absolute_risk_reduction,
                    "relative_risk_reduction": e.relative_risk_reduction,
                    "arr_ci95_low": e.ci95_low,
                    "arr_ci95_high": e.ci95_high,
                }
            )
        return pd.DataFrame(rows)


def compare_interventions(
    scenario: ScenarioName | str,
    candidates: Mapping[str, Sequence[Intervention]],
    n_episodes: int = 20,
    seed: int = 0,
    n_steps: int | None = None,
    params: SimulationParameters = DEFAULT_PARAMETERS,
    evaluation_start: int | None = None,
    evaluation_end: int | None = None,
) -> InterventionRanking:
    """Evaluate several candidate interventions against one shared factual baseline.

    Every candidate is simulated on the same episodes with the same exogenous
    noise as the baseline and is scored on the same evaluation window
    (default: from the earliest start among all candidates to the episode end),
    so the candidates are directly comparable.
    """
    if not candidates:
        raise InterventionError("at least one candidate intervention set is required")
    steps = n_steps or DEFAULT_EPISODE_STEPS
    for label, ivs in candidates.items():
        if not ivs:
            raise InterventionError(f"candidate '{label}' has no interventions")
        validate_interventions(tuple(ivs), steps)
    start = (
        min(iv.start_step for ivs in candidates.values() for iv in ivs)
        if evaluation_start is None else evaluation_start
    )
    window = _window_slice(start, evaluation_end, steps)

    batch = build_batch(scenario, n_episodes, seed, steps, params)
    twin = DigitalTwin(params)
    baseline = twin.simulate(batch)
    ranked = [
        RankedIntervention(
            label,
            _build_comparison(scenario, seed, tuple(ivs), window, baseline, twin.simulate(batch, tuple(ivs))),
        )
        for label, ivs in candidates.items()
    ]
    ranked.sort(key=lambda r: r.comparison.absolute_risk_reduction, reverse=True)
    return InterventionRanking(
        scenario=ScenarioName(scenario).value,
        seed=seed,
        n_episodes=n_episodes,
        evaluation_start=window.start,
        evaluation_end=window.stop,
        baseline=baseline,
        candidates=tuple(ranked),
    )
