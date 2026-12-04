"""Episode construction: deterministic per-episode seeding, context and noise sampling.

Randomness is derived per episode from ``(seed, scenario, episode_index)``
through :class:`numpy.random.SeedSequence`, so an episode is identical no
matter how many other episodes are generated alongside it or in which order.
"""

from __future__ import annotations

import numpy as np

from causaltwin.simulator.dynamics import EpisodeBatch, sample_noise, stack_episodes
from causaltwin.simulator.parameters import DEFAULT_PARAMETERS, SimulationParameters
from causaltwin.simulator.scenarios import ScenarioName, get_scenario, sample_episode_context

DEFAULT_EPISODE_STEPS = 720  # 12 hours at one-minute resolution
_SCENARIO_ORDER: tuple[ScenarioName, ...] = tuple(ScenarioName)


def episode_id(scenario: ScenarioName | str, seed: int, index: int) -> str:
    """Stable identifier of episode ``index`` of ``scenario`` under ``seed``."""
    name = ScenarioName(scenario).value.lower()
    return f"{name}-s{seed}-e{index:04d}"


def episode_rng(seed: int, scenario: ScenarioName | str, index: int) -> np.random.Generator:
    """Independent generator for one episode, derived from the global seed."""
    if seed < 0 or index < 0:
        raise ValueError("seed and episode index must be non-negative")
    scenario_code = _SCENARIO_ORDER.index(ScenarioName(scenario))
    sequence = np.random.SeedSequence(entropy=seed, spawn_key=(scenario_code, index))
    return np.random.default_rng(sequence)


def build_batch(
    scenario: ScenarioName | str,
    n_episodes: int,
    seed: int,
    n_steps: int = DEFAULT_EPISODE_STEPS,
    params: SimulationParameters = DEFAULT_PARAMETERS,
    first_index: int = 0,
) -> EpisodeBatch:
    """Sample contexts and noise for ``n_episodes`` episodes of one scenario."""
    if n_episodes < 1:
        raise ValueError("n_episodes must be >= 1")
    get_scenario(scenario)  # validates the name
    ids, contexts, noises = [], [], []
    for index in range(first_index, first_index + n_episodes):
        rng = episode_rng(seed, scenario, index)
        contexts.append(sample_episode_context(scenario, rng, n_steps, params))
        noises.append(sample_noise(rng, params.warmup_steps + n_steps))
        ids.append(episode_id(scenario, seed, index))
    return stack_episodes(ids, contexts, noises)
