"""Shared fixtures: cached simulations so the suite stays fast."""

from __future__ import annotations

import numpy as np
import pytest

from causaltwin.data.generator import build_batch
from causaltwin.simulator.digital_twin import DigitalTwin, SimulationResult
from causaltwin.simulator.dynamics import EpisodeBatch
from causaltwin.simulator.scenarios import ScenarioName

N_EPISODES = 12
N_STEPS = 720


@pytest.fixture(scope="session")
def twin() -> DigitalTwin:
    return DigitalTwin()


@pytest.fixture(scope="session")
def batches() -> dict[ScenarioName, EpisodeBatch]:
    return {s: build_batch(s, N_EPISODES, seed=11, n_steps=N_STEPS) for s in ScenarioName}


@pytest.fixture(scope="session")
def results(twin: DigitalTwin, batches: dict[ScenarioName, EpisodeBatch]) -> dict[ScenarioName, SimulationResult]:
    return {s: twin.simulate(b) for s, b in batches.items()}


def last_window_means(result: SimulationResult, variable: str, steps: int = 120) -> np.ndarray:
    """Per-episode mean of a latent variable over the final ``steps`` timesteps."""
    return result.latent[variable][-steps:].mean(axis=0)
