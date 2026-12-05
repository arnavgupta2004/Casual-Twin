"""Documented preprocessing of episode arrays.

Only two operations exist, both configured by
:class:`~causaltwin.discovery.config.PreprocessingConfig`:

* **Pooled z-scoring.** One mean and one SD per variable, computed over every
  time point of every analysed episode. Per-episode normalisation is not
  offered because it would remove between-episode differences (fault
  severity, load level) that are part of the causal signal. Because the map
  is affine and shared by all episodes, partial correlations are unchanged.
* **First differences** (sensitivity only). ``x_t - x_{t-1}`` inside each
  episode; the first step of each episode is dropped, never bridged across
  episodes. This asks a different causal question (about changes, not
  levels), so it is never the primary analysis.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from causaltwin.discovery.config import PreprocessingConfig
from causaltwin.discovery.data_adapter import EpisodeData, TelemetryValidationError


@dataclass(frozen=True)
class ScalingSummary:
    """Pooled statistics used for z-scoring (recorded in run metadata)."""

    means: dict[str, float]
    stds: dict[str, float]

    def to_dict(self) -> dict[str, dict[str, float]]:
        return {"means": self.means, "stds": self.stds}


def pooled_moments(data: EpisodeData) -> tuple[np.ndarray, np.ndarray]:
    stacked = np.concatenate(data.arrays, axis=0)
    return stacked.mean(axis=0), stacked.std(axis=0)


def first_difference(data: EpisodeData) -> EpisodeData:
    """Within-episode first differences; the first step of each episode is dropped."""
    if any(a.shape[0] < 3 for a in data.arrays):
        raise TelemetryValidationError("episodes too short to difference")
    arrays = tuple(np.diff(a, axis=0) for a in data.arrays)
    prov = dict(data.provenance)
    prov["transform"] = "first_difference"
    return EpisodeData(arrays, data.episode_ids, data.scenarios, data.var_names,
                       tuple(s + 1 for s in data.start_steps), prov)


def preprocess(data: EpisodeData, config: PreprocessingConfig) -> tuple[EpisodeData, ScalingSummary | None]:
    """Apply windowing, the optional transform and scaling, in that order."""
    if config.window is not None:
        data = data.window(*config.window)
    if config.transform == "first_difference":
        data = first_difference(data)
    elif config.transform != "levels":
        raise ValueError(f"unknown transform {config.transform!r}")

    if config.scaling == "none":
        return data, None
    if config.scaling != "pooled_zscore":
        raise ValueError(f"unknown scaling {config.scaling!r}")
    mean, std = pooled_moments(data)
    constant = [data.var_names[j] for j in np.where(std <= 1e-12)[0]]
    if constant:
        raise TelemetryValidationError(f"variables are constant in the analysed data: {constant}")
    arrays = tuple((a - mean) / std for a in data.arrays)
    prov = dict(data.provenance)
    prov["scaling"] = "pooled_zscore"
    scaled = EpisodeData(arrays, data.episode_ids, data.scenarios, data.var_names, data.start_steps, prov)
    summary = ScalingSummary(
        means={v: float(m) for v, m in zip(data.var_names, mean, strict=True)},
        stds={v: float(s) for v, s in zip(data.var_names, std, strict=True)},
    )
    return scaled, summary
