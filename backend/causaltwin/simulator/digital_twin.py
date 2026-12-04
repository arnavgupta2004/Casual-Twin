"""Forward simulation of the compressor cooling-loop structural causal model."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from causaltwin.simulator.do_operator import Intervention, validate_interventions
from causaltwin.simulator.dynamics import EpisodeBatch, sensor_noise_key, structural_noise_key
from causaltwin.simulator.parameters import DEFAULT_PARAMETERS, SimulationParameters
from causaltwin.simulator.structural_equations import MECHANISMS, NoiseKind, StepInputs
from causaltwin.simulator.variables import VARIABLE_INDEX, VARIABLE_NAMES

logger = logging.getLogger(__name__)

FloatArray = NDArray[np.float64]

ID_COLUMNS: tuple[str, ...] = ("episode_id", "scenario", "timestep", "time_minutes")


@dataclass(frozen=True)
class SimulationResult:
    """Recorded trajectories of a batch of episodes.

    ``latent`` holds the true structural values; ``observed`` holds what the
    plant's sensors would report (latent + measurement noise, clipped to the
    physical range). Both map variable name -> array of shape
    ``(n_steps, n_episodes)``. Warm-up steps are not included.
    """

    episode_ids: tuple[str, ...]
    scenarios: tuple[str, ...]
    latent: dict[str, FloatArray]
    observed: dict[str, FloatArray]
    interventions: tuple[Intervention, ...] = field(default_factory=tuple)
    dt_minutes: float = 1.0
    access_log: dict[str, frozenset[tuple[str, str]]] | None = None

    @property
    def n_steps(self) -> int:
        """Number of recorded timesteps."""
        return int(next(iter(self.latent.values())).shape[0])

    @property
    def n_episodes(self) -> int:
        """Number of episodes."""
        return len(self.episode_ids)

    def to_frame(self, view: str = "observed") -> pd.DataFrame:
        """Long-format telemetry: one row per (episode, timestep).

        Args:
            view: ``"observed"`` (sensor readings) or ``"latent"`` (true states).
        """
        if view not in ("observed", "latent"):
            raise ValueError("view must be 'observed' or 'latent'")
        values = self.observed if view == "observed" else self.latent
        n_steps, n_ep = self.n_steps, self.n_episodes
        timesteps = np.tile(np.arange(n_steps), n_ep)
        data: dict[str, object] = {
            "episode_id": np.repeat(np.array(self.episode_ids, dtype=object), n_steps),
            "scenario": np.repeat(np.array(self.scenarios, dtype=object), n_steps),
            "timestep": timesteps,
            "time_minutes": timesteps * self.dt_minutes,
        }
        for name in VARIABLE_NAMES:
            data[name] = values[name].T.reshape(-1)
        frame = pd.DataFrame(data)
        frame["failure_event"] = frame["failure_event"].astype(np.int64)
        return frame


class DigitalTwin:
    """Simulator of the structural causal model, with support for hard interventions."""

    def __init__(self, params: SimulationParameters = DEFAULT_PARAMETERS) -> None:
        self.params = params

    def simulate(
        self,
        batch: EpisodeBatch,
        interventions: Sequence[Intervention] = (),
        record_access: bool = False,
    ) -> SimulationResult:
        """Run every episode of ``batch`` forward in time.

        Args:
            batch: Episode contexts and pre-sampled exogenous noise.
            interventions: Joint hard interventions; each replaces the structural
                equation of its variable by a constant on its window. Steps refer
                to recorded timesteps (warm-up is always factual).
            record_access: Test hook that records which inputs each mechanism read;
                returned as ``SimulationResult.access_log``.

        Returns:
            Latent and observed trajectories over the recorded steps.
        """
        interventions = tuple(interventions)
        validate_interventions(interventions, batch.n_steps)
        p = self.params
        n_total, n_ep, warmup = batch.n_total_steps, batch.n_episodes, batch.warmup_steps

        forced = self._forced_values(interventions, batch)
        latent_full = {name: np.empty((n_total, n_ep), dtype=np.float64) for name in VARIABLE_NAMES}
        previous: dict[str, FloatArray] = {k: v.copy() for k, v in batch.initial_state.items()}
        access_log: dict[str, set[tuple[str, str]]] = {m.name: set() for m in MECHANISMS}

        for t in range(n_total):
            context_t = {key: values[t] for key, values in batch.schedules.items()}
            current: dict[str, FloatArray] = {}
            for mechanism in MECHANISMS:
                forced_series = forced.get(mechanism.name)
                if forced_series is not None and not np.isnan(forced_series[t]):
                    value = np.full(n_ep, forced_series[t], dtype=np.float64)
                else:
                    noise = (
                        None if mechanism.noise is NoiseKind.NONE
                        else batch.noise[structural_noise_key(mechanism.name)][t]
                    )
                    inputs = StepInputs(mechanism, current, previous, context_t, noise, p, record_access)
                    value = mechanism.equation(inputs)
                    if inputs.accessed is not None:
                        access_log[mechanism.name] |= inputs.accessed
                current[mechanism.name] = value
                latent_full[mechanism.name][t] = value
            previous = {name: current[name] for name in batch.initial_state}

        latent = {name: arr[warmup:].copy() for name, arr in latent_full.items()}
        observed = self._observe(latent, batch)
        logger.debug(
            "simulated batch",
            extra={"n_episodes": n_ep, "n_steps": batch.n_steps, "n_interventions": len(interventions)},
        )
        return SimulationResult(
            episode_ids=batch.episode_ids,
            scenarios=batch.scenarios,
            latent=latent,
            observed=observed,
            interventions=interventions,
            dt_minutes=p.dt_minutes,
            access_log={k: frozenset(v) for k, v in access_log.items()} if record_access else None,
        )

    @staticmethod
    def _forced_values(interventions: Sequence[Intervention], batch: EpisodeBatch) -> dict[str, FloatArray]:
        """Per-variable series over internal steps: forced value where active, NaN elsewhere."""
        forced: dict[str, FloatArray] = {}
        for iv in interventions:
            series = forced.setdefault(iv.variable, np.full(batch.n_total_steps, np.nan))
            mask = iv.active_mask(batch.n_steps)
            series[batch.warmup_steps :][mask] = iv.value
        return forced

    @staticmethod
    def _observe(latent: dict[str, FloatArray], batch: EpisodeBatch) -> dict[str, FloatArray]:
        """Apply measurement noise and clip readings to the physical range."""
        warmup = batch.warmup_steps
        observed: dict[str, FloatArray] = {}
        for name, values in latent.items():
            spec = VARIABLE_INDEX[name]
            if spec.sensor_noise_sd > 0:
                noise = batch.noise[sensor_noise_key(name)][warmup:]
                observed[name] = np.clip(values + spec.sensor_noise_sd * noise, spec.valid_min, spec.valid_max)
            else:
                observed[name] = values.copy()
        return observed
