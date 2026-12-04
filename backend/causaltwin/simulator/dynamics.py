"""Exogenous drivers of the digital twin: episode context and noise.

A simulated episode is fully determined by

* an :class:`EpisodeContext` -- slowly varying exogenous schedules (diurnal
  ambient target, production load setpoint, fault progression rates) and
  initial states, sampled once per episode from its scenario, and
* a noise bank -- every exogenous noise draw ``U_X,t`` for every structural
  equation and every sensor, pre-sampled before the simulation starts.

Pre-sampling is what makes paired (common-random-number) counterfactual
comparisons possible: a baseline run and an intervened run of the same
episode consume exactly the same ``U``; only the replaced mechanisms differ.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

from causaltwin.simulator.structural_equations import CONTEXT_KEYS, LAGGED_VARIABLES, MECHANISMS, NoiseKind
from causaltwin.simulator.variables import VARIABLES

FloatArray = NDArray[np.float64]

DIURNAL_PERIOD_STEPS = 1440  # one day at one-minute resolution


def structural_noise_key(variable: str) -> str:
    """Noise-bank key of the structural noise of ``variable``."""
    return f"structural:{variable}"


def sensor_noise_key(variable: str) -> str:
    """Noise-bank key of the measurement noise of ``variable``."""
    return f"sensor:{variable}"


def _noise_layout() -> tuple[tuple[str, NoiseKind], ...]:
    layout: list[tuple[str, NoiseKind]] = []
    for mechanism in MECHANISMS:
        if mechanism.noise is not NoiseKind.NONE:
            layout.append((structural_noise_key(mechanism.name), mechanism.noise))
    for spec in VARIABLES:
        if spec.sensor_noise_sd > 0:
            layout.append((sensor_noise_key(spec.name), NoiseKind.NORMAL))
    return tuple(layout)


NOISE_LAYOUT: tuple[tuple[str, NoiseKind], ...] = _noise_layout()


def sample_noise(rng: np.random.Generator, n_total_steps: int) -> dict[str, FloatArray]:
    """Draw every exogenous noise series for one episode.

    Draws happen in the fixed order of :data:`NOISE_LAYOUT`, so the same
    generator state always yields the same noise bank.
    """
    bank: dict[str, FloatArray] = {}
    for key, kind in NOISE_LAYOUT:
        if kind is NoiseKind.NORMAL:
            bank[key] = rng.standard_normal(n_total_steps)
        elif kind is NoiseKind.UNIFORM:
            bank[key] = rng.random(n_total_steps)
        else:  # pragma: no cover - NONE never reaches the layout
            raise ValueError(f"unsupported noise kind {kind}")
    return bank


@dataclass(frozen=True)
class EpisodeContext:
    """Exogenous context of a single episode.

    Attributes:
        scenario: Scenario label the context was sampled from.
        n_steps: Number of recorded timesteps.
        warmup_steps: Number of burn-in steps simulated before recording.
        schedules: Exogenous schedules of length ``warmup_steps + n_steps``.
        initial_state: Values of the lagged variables at internal step -1.
        sampled_parameters: The scenario parameters drawn for this episode (provenance).
    """

    scenario: str
    n_steps: int
    warmup_steps: int
    schedules: Mapping[str, FloatArray]
    initial_state: Mapping[str, float]
    sampled_parameters: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        n_total = self.n_steps + self.warmup_steps
        missing = set(CONTEXT_KEYS) - set(self.schedules)
        if missing:
            raise ValueError(f"episode context is missing schedules: {sorted(missing)}")
        for key, values in self.schedules.items():
            if values.shape != (n_total,):
                raise ValueError(f"schedule '{key}' has shape {values.shape}, expected ({n_total},)")
        missing_init = set(LAGGED_VARIABLES) - set(self.initial_state)
        if missing_init:
            raise ValueError(f"episode context is missing initial states: {sorted(missing_init)}")


@dataclass(frozen=True)
class EpisodeBatch:
    """Episodes stacked column-wise for lock-step simulation.

    Arrays have shape ``(warmup_steps + n_steps, n_episodes)`` for schedules and
    noise, and ``(n_episodes,)`` for initial states.
    """

    episode_ids: tuple[str, ...]
    scenarios: tuple[str, ...]
    n_steps: int
    warmup_steps: int
    schedules: Mapping[str, FloatArray]
    initial_state: Mapping[str, FloatArray]
    noise: Mapping[str, FloatArray]
    contexts: tuple[EpisodeContext, ...]

    @property
    def n_episodes(self) -> int:
        """Number of episodes in the batch."""
        return len(self.episode_ids)

    @property
    def n_total_steps(self) -> int:
        """Warm-up plus recorded steps."""
        return self.warmup_steps + self.n_steps


def stack_episodes(
    episode_ids: Sequence[str],
    contexts: Sequence[EpisodeContext],
    noises: Sequence[Mapping[str, FloatArray]],
) -> EpisodeBatch:
    """Stack per-episode contexts and noise banks into an :class:`EpisodeBatch`."""
    if not contexts:
        raise ValueError("cannot stack an empty list of episodes")
    if not (len(episode_ids) == len(contexts) == len(noises)):
        raise ValueError("episode_ids, contexts and noises must have equal length")
    n_steps = {c.n_steps for c in contexts}
    warmups = {c.warmup_steps for c in contexts}
    if len(n_steps) != 1 or len(warmups) != 1:
        raise ValueError("all episodes in a batch must share n_steps and warmup_steps")
    schedules = {k: np.stack([c.schedules[k] for c in contexts], axis=1) for k in CONTEXT_KEYS}
    initial = {
        k: np.array([c.initial_state[k] for c in contexts], dtype=np.float64) for k in LAGGED_VARIABLES
    }
    noise = {key: np.stack([n[key] for n in noises], axis=1) for key, _ in NOISE_LAYOUT}
    return EpisodeBatch(
        episode_ids=tuple(episode_ids),
        scenarios=tuple(c.scenario for c in contexts),
        n_steps=n_steps.pop(),
        warmup_steps=warmups.pop(),
        schedules=schedules,
        initial_state=initial,
        noise=noise,
        contexts=tuple(contexts),
    )


# ---------------------------------------------------------------------------
# schedule builders
# ---------------------------------------------------------------------------


def diurnal_profile(n_total: int, mean: float, amplitude: float, phase_steps: float) -> FloatArray:
    """Sinusoidal daily ambient-temperature target."""
    t = np.arange(n_total, dtype=np.float64)
    return mean + amplitude * np.sin(2.0 * np.pi * (t + phase_steps) / DIURNAL_PERIOD_STEPS)


def piecewise_setpoint(
    rng: np.random.Generator,
    n_total: int,
    base: float,
    step_sd: float,
    min_dwell: int,
    max_dwell: int,
    low: float,
    high: float,
) -> FloatArray:
    """Production-schedule setpoint: piecewise constant with random dwell times.

    Levels are ``base + N(0, step_sd)`` clipped to ``[low, high]``. The plant's
    load mechanism tracks this setpoint with first-order dynamics, so the
    recorded load has no instantaneous jumps.
    """
    out = np.empty(n_total, dtype=np.float64)
    t = 0
    while t < n_total:
        dwell = int(rng.integers(min_dwell, max_dwell + 1))
        level = float(np.clip(base + step_sd * rng.standard_normal(), low, high))
        out[t : t + dwell] = level
        t += dwell
    return out


def onset_rate(n_total: int, onset_index: int, rate: float) -> FloatArray:
    """Rate schedule that is zero before ``onset_index`` and ``rate`` afterwards."""
    out = np.zeros(n_total, dtype=np.float64)
    out[max(onset_index, 0) :] = rate
    return out


def ramp(n_total: int, start_index: int, length: int, start_value: float, end_value: float) -> FloatArray:
    """Additive linear ramp from ``start_value`` to ``end_value`` over ``length`` steps."""
    out = np.full(n_total, start_value, dtype=np.float64)
    end_index = start_index + max(length, 1)
    idx = np.arange(n_total)
    in_ramp = (idx >= start_index) & (idx < end_index)
    out[in_ramp] = start_value + (end_value - start_value) * (idx[in_ramp] - start_index) / max(length, 1)
    out[idx >= end_index] = end_value
    return out
