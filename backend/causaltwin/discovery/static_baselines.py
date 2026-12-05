"""Static comparison baselines (PC, GES) on a two-slice ``(t-1, t)`` design.

Ordinary PC/GES assume i.i.d. rows, which consecutive time steps are not. We
therefore take exactly **one transition per independent episode**: the 14
variables at ``t-1`` and at ``t`` for a fixed, documented ``t``. Rows are then
independent across episodes. Nodes are named ``"<variable>[t-1]"`` and
``"<variable>[t]"``.

Caveat: the ``t-1`` slice has unobserved parents at ``t-2``, so variables in
that slice can look dependent through their shared history. These baselines
are comparative only; PCMCI+ on the full series is the primary method.
"""

from __future__ import annotations

import time

import numpy as np

from causaltwin.discovery.config import StaticBaselineConfig
from causaltwin.discovery.data_adapter import EpisodeData, TelemetryValidationError
from causaltwin.discovery.graph_parser import parse_causallearn_graph
from causaltwin.discovery.result_schemas import DiscoveryResult

PREV, CURR = "[t-1]", "[t]"


def two_slice_names(var_names: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(f"{v}{PREV}" for v in var_names) + tuple(f"{v}{CURR}" for v in var_names)


def build_two_slice_samples(data: EpisodeData, transition_step: int) -> tuple[np.ndarray, tuple[str, ...]]:
    """One row per episode: ``[x_{t-1}, x_t]`` with ``t = transition_step`` (episode timestep)."""
    rows = []
    for arr, s0, eid in zip(data.arrays, data.start_steps, data.episode_ids, strict=True):
        k = transition_step - s0
        if k < 1 or k >= arr.shape[0]:
            raise TelemetryValidationError(
                f"transition step {transition_step} unavailable in episode {eid} "
                f"(timesteps {s0}..{s0 + arr.shape[0] - 1})"
            )
        rows.append(np.concatenate([arr[k - 1], arr[k]]))
    return np.vstack(rows), two_slice_names(data.var_names)


def _standardise(x: np.ndarray, names: tuple[str, ...]) -> np.ndarray:
    sd = x.std(axis=0)
    constant = [names[j] for j in np.where(sd <= 1e-12)[0]]
    if constant:
        raise TelemetryValidationError(f"constant columns in two-slice samples: {constant}")
    return (x - x.mean(axis=0)) / sd


def run_static_baseline(data: EpisodeData, config: StaticBaselineConfig = StaticBaselineConfig()) -> DiscoveryResult:
    """Run PC (Fisher-z) or GES (Gaussian BIC) on two-slice samples."""
    x, names = build_two_slice_samples(data, config.transition_step)
    if x.shape[0] < 5:
        raise TelemetryValidationError(f"only {x.shape[0]} episodes; need at least 5 transitions")
    x = _standardise(x, names)
    n_var = data.n_variables

    start = time.perf_counter()
    if config.method == "pc":
        from causallearn.graph.GraphNode import GraphNode
        from causallearn.search.ConstraintBased.PC import pc
        from causallearn.utils.PCUtils.BackgroundKnowledge import BackgroundKnowledge

        bk = None
        if config.temporal_tiers:
            bk = BackgroundKnowledge()
            for k, name in enumerate(names):
                bk.add_node_to_tier(GraphNode(name), 0 if k < n_var else 1)
        cg = pc(x, config.alpha, "fisherz", stable=True, background_knowledge=bk,
                node_names=list(names), show_progress=False)
        adjacency = np.asarray(cg.G.graph)
        settings = {"indep_test": "fisherz", "alpha": config.alpha, "stable": True,
                    "temporal_tiers": config.temporal_tiers}
    elif config.method == "ges":
        from causallearn.search.ScoreBased.GES import ges

        record = ges(x, score_func="local_score_BIC", node_names=list(names))
        adjacency = np.asarray(record["G"].graph)
        settings = {"score_func": "local_score_BIC (Gaussian, causal-learn default lambda)",
                    "temporal_tiers": False}
    else:
        raise ValueError(f"unknown static method {config.method!r}")
    runtime = time.perf_counter() - start

    return DiscoveryResult(
        method=f"two_slice/{config.method}",
        graph=parse_causallearn_graph(adjacency, names),
        runtime_seconds=runtime,
        n_episodes=data.n_episodes,
        total_samples=int(x.shape[0]),
        config={"static": config.to_dict(), "settings": settings},
        raw={"adjacency": adjacency},
        metadata={
            "design": "one (t-1, t) transition per independent episode",
            "transition_step": config.transition_step,
            "scenario_counts": data.scenario_counts(),
            "data_provenance": data.provenance,
        },
    )
