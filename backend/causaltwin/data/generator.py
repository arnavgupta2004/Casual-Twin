"""Reproducible synthetic telemetry generation.

Episode seeding lives in :mod:`causaltwin.simulator.episodes`; this module turns
simulations into telemetry tables and CSV files.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from pathlib import Path

import pandas as pd

from causaltwin.simulator.digital_twin import DigitalTwin, SimulationResult
from causaltwin.simulator.do_operator import Intervention
from causaltwin.simulator.episodes import DEFAULT_EPISODE_STEPS, build_batch, episode_id, episode_rng
from causaltwin.simulator.parameters import DEFAULT_PARAMETERS, SimulationParameters
from causaltwin.simulator.scenarios import ScenarioName

logger = logging.getLogger(__name__)

__all__ = [
    "DEFAULT_EPISODE_STEPS",
    "build_batch",
    "episode_id",
    "episode_rng",
    "generate_dataset",
    "generate_episode",
    "generate_episodes",
    "generate_scenario",
    "save_csv",
    "simulate_episodes",
]


def simulate_episodes(
    scenario: ScenarioName | str,
    n_episodes: int,
    seed: int,
    n_steps: int = DEFAULT_EPISODE_STEPS,
    params: SimulationParameters = DEFAULT_PARAMETERS,
    interventions: Sequence[Intervention] = (),
) -> SimulationResult:
    """Simulate ``n_episodes`` episodes of a scenario (optionally under interventions)."""
    batch = build_batch(scenario, n_episodes, seed, n_steps, params)
    return DigitalTwin(params).simulate(batch, interventions)


def generate_episode(
    scenario: ScenarioName | str = ScenarioName.NORMAL_OPERATION,
    seed: int = 0,
    episode_index: int = 0,
    n_steps: int = DEFAULT_EPISODE_STEPS,
    params: SimulationParameters = DEFAULT_PARAMETERS,
    view: str = "observed",
) -> pd.DataFrame:
    """Generate a single episode as a telemetry DataFrame."""
    batch = build_batch(scenario, 1, seed, n_steps, params, first_index=episode_index)
    return DigitalTwin(params).simulate(batch).to_frame(view)


def generate_scenario(
    scenario: ScenarioName | str,
    n_episodes: int,
    seed: int = 0,
    n_steps: int = DEFAULT_EPISODE_STEPS,
    params: SimulationParameters = DEFAULT_PARAMETERS,
    view: str = "observed",
) -> pd.DataFrame:
    """Generate ``n_episodes`` episodes of one fault scenario."""
    return simulate_episodes(scenario, n_episodes, seed, n_steps, params).to_frame(view)


def generate_episodes(
    scenarios: Iterable[ScenarioName | str],
    n_episodes_per_scenario: int,
    seed: int = 0,
    n_steps: int = DEFAULT_EPISODE_STEPS,
    params: SimulationParameters = DEFAULT_PARAMETERS,
    view: str = "observed",
) -> pd.DataFrame:
    """Generate episodes for several scenarios and concatenate them."""
    frames = []
    for scenario in scenarios:
        logger.info(
            "generating scenario",
            extra={"scenario": ScenarioName(scenario).value, "n_episodes": n_episodes_per_scenario},
        )
        frames.append(generate_scenario(scenario, n_episodes_per_scenario, seed, n_steps, params, view))
    if not frames:
        raise ValueError("at least one scenario is required")
    return pd.concat(frames, ignore_index=True)


def generate_dataset(
    n_episodes_per_scenario: int = 10,
    seed: int = 0,
    n_steps: int = DEFAULT_EPISODE_STEPS,
    params: SimulationParameters = DEFAULT_PARAMETERS,
    view: str = "observed",
) -> pd.DataFrame:
    """Generate the combined dataset covering all five scenarios."""
    return generate_episodes(tuple(ScenarioName), n_episodes_per_scenario, seed, n_steps, params, view)


def save_csv(frame: pd.DataFrame, path: Path) -> Path:
    """Write a telemetry frame to CSV (creating parent directories)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, float_format="%.6g")
    logger.info("wrote csv", extra={"path": str(path), "rows": len(frame)})
    return path
