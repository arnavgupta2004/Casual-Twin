"""Turn long-format telemetry into validated, per-episode analysis arrays.

Episodes are independent realisations. They are kept as *separate* series
throughout: concatenating them would create artificial transitions from the
last step of one episode to the first step of the next. Nothing is ever
dropped silently; every validation problem raises
:class:`TelemetryValidationError`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from causaltwin.discovery.config import (
    DISCOVERY_VARIABLES,
    EXCLUDED_OUTCOME_COLUMNS,
    METADATA_COLUMNS,
)


class TelemetryValidationError(ValueError):
    """Raised when telemetry cannot be used for discovery as-is."""


def select_discovery_variables(variables: Sequence[str] = DISCOVERY_VARIABLES) -> tuple[str, ...]:
    """Validate a feature list: no outcomes, no metadata, no duplicates."""
    variables = tuple(variables)
    forbidden = set(variables) & (set(EXCLUDED_OUTCOME_COLUMNS) | set(METADATA_COLUMNS))
    if forbidden:
        raise TelemetryValidationError(f"columns not allowed as discovery features: {sorted(forbidden)}")
    if len(set(variables)) != len(variables):
        raise TelemetryValidationError("duplicate discovery variables")
    if not variables:
        raise TelemetryValidationError("no discovery variables selected")
    return variables


@dataclass(frozen=True)
class EpisodeData:
    """Independent episodes as arrays of shape ``(T_e, N)`` with a shared variable order.

    Attributes:
        arrays: One array per episode, rows ordered by timestep.
        episode_ids: Episode identifiers, aligned with ``arrays``.
        scenarios: Scenario label of each episode (grouping only, never a feature).
        var_names: Column order of every array.
        start_steps: First timestep of each array (non-zero after windowing).
        provenance: Free-form description of where the data came from.
    """

    arrays: tuple[np.ndarray, ...]
    episode_ids: tuple[str, ...]
    scenarios: tuple[str, ...]
    var_names: tuple[str, ...]
    start_steps: tuple[int, ...]
    provenance: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        n = len(self.arrays)
        if not (len(self.episode_ids) == len(self.scenarios) == len(self.start_steps) == n):
            raise TelemetryValidationError("misaligned episode metadata")
        if len(set(self.episode_ids)) != n:
            raise TelemetryValidationError("duplicate episode ids")
        for arr in self.arrays:
            if arr.ndim != 2 or arr.shape[1] != len(self.var_names):
                raise TelemetryValidationError("episode arrays must have shape (T, N)")

    @property
    def n_episodes(self) -> int:
        return len(self.arrays)

    @property
    def n_variables(self) -> int:
        return len(self.var_names)

    @property
    def steps_per_episode(self) -> tuple[int, ...]:
        return tuple(a.shape[0] for a in self.arrays)

    @property
    def total_samples(self) -> int:
        return int(sum(self.steps_per_episode))

    def scenario_counts(self) -> dict[str, int]:
        return dict(pd.Series(self.scenarios, dtype=object).value_counts().sort_index())

    def subset(self, indices: Sequence[int], provenance_note: str | None = None) -> EpisodeData:
        """Episodes at ``indices`` (episodes, never rows, are the resampling unit)."""
        idx = list(indices)
        prov = dict(self.provenance)
        if provenance_note:
            prov["subset"] = provenance_note
        return EpisodeData(
            arrays=tuple(self.arrays[i] for i in idx),
            episode_ids=tuple(self.episode_ids[i] for i in idx),
            scenarios=tuple(self.scenarios[i] for i in idx),
            var_names=self.var_names,
            start_steps=tuple(self.start_steps[i] for i in idx),
            provenance=prov,
        )

    def for_scenarios(self, scenarios: Sequence[str]) -> EpisodeData:
        keep = set(scenarios)
        idx = [i for i, s in enumerate(self.scenarios) if s in keep]
        if not idx:
            raise TelemetryValidationError(f"no episodes for scenarios {sorted(keep)}")
        return self.subset(idx, provenance_note=f"scenarios={sorted(keep)}")

    def window(self, start: int, stop: int) -> EpisodeData:
        """Keep timesteps ``start <= t < stop`` of every episode (each stays contiguous)."""
        if not 0 <= start < stop:
            raise TelemetryValidationError("window requires 0 <= start < stop")
        arrays, starts = [], []
        for arr, s0 in zip(self.arrays, self.start_steps, strict=True):
            lo, hi = start - s0, stop - s0
            if lo < 0 or hi > arr.shape[0]:
                raise TelemetryValidationError(
                    f"window [{start}, {stop}) outside episode range [{s0}, {s0 + arr.shape[0]})"
                )
            arrays.append(arr[lo:hi])
            starts.append(start)
        prov = dict(self.provenance)
        prov["window"] = [start, stop]
        return EpisodeData(tuple(arrays), self.episode_ids, self.scenarios, self.var_names, tuple(starts), prov)

    def as_tigramite_dict(self) -> dict[int, np.ndarray]:
        """``{dataset_index: (T, N) array}`` for Tigramite's ``analysis_mode='multiple'``."""
        return {i: arr for i, arr in enumerate(self.arrays)}


def prepare_episodes(
    frame: pd.DataFrame,
    variables: Sequence[str] = DISCOVERY_VARIABLES,
    expected_steps: int | None = 720,
    scenarios: Sequence[str] | None = None,
    provenance: dict[str, object] | None = None,
) -> EpisodeData:
    """Validate long-format telemetry and split it into independent episodes.

    Checks, each raising :class:`TelemetryValidationError`:
    required columns present; selected values numeric and finite; one scenario
    per episode; no duplicated timesteps; timesteps contiguous (no gaps);
    episode length equal to ``expected_steps`` when given.

    Rows are sorted by timestep inside each episode; episodes keep the order of
    first appearance in ``frame``.
    """
    variables = select_discovery_variables(variables)
    required = ["episode_id", "scenario", "timestep", *variables]
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise TelemetryValidationError(f"telemetry is missing columns: {missing}")
    if frame.empty:
        raise TelemetryValidationError("telemetry is empty")
    if scenarios is not None:
        frame = frame[frame["scenario"].isin(list(scenarios))]
        if frame.empty:
            raise TelemetryValidationError(f"no rows for scenarios {list(scenarios)}")

    values = frame[list(variables)]
    non_numeric = [c for c in variables if not pd.api.types.is_numeric_dtype(values[c])]
    if non_numeric:
        raise TelemetryValidationError(f"non-numeric discovery columns: {non_numeric}")
    finite = np.isfinite(values.to_numpy(dtype=float))
    if not finite.all():
        bad_rows = int((~finite.all(axis=1)).sum())
        bad_cols = [variables[j] for j in np.where(~finite.all(axis=0))[0]]
        raise TelemetryValidationError(
            f"{bad_rows} rows contain NaN/inf in {bad_cols}; refusing to drop them silently"
        )

    arrays, ids, scen, starts = [], [], [], []
    for eid, group in frame.groupby("episode_id", sort=False):
        labels = group["scenario"].unique()
        if len(labels) != 1:
            raise TelemetryValidationError(f"episode {eid} has several scenario labels: {list(labels)}")
        steps = group["timestep"].to_numpy()
        if pd.Series(steps).duplicated().any():
            raise TelemetryValidationError(f"episode {eid} has duplicated timesteps")
        order = np.argsort(steps, kind="stable")
        steps = steps[order]
        if np.any(np.diff(steps) != 1):
            gaps = int(np.sum(np.diff(steps) != 1))
            raise TelemetryValidationError(f"episode {eid} has {gaps} gap(s) in its timesteps")
        if expected_steps is not None and len(steps) != expected_steps:
            raise TelemetryValidationError(
                f"episode {eid} has {len(steps)} timesteps, expected {expected_steps}"
            )
        arrays.append(group[list(variables)].to_numpy(dtype=float)[order])
        ids.append(str(eid))
        scen.append(str(labels[0]))
        starts.append(int(steps[0]))

    prov = {"source": "observed telemetry DataFrame"} if provenance is None else dict(provenance)
    return EpisodeData(tuple(arrays), tuple(ids), tuple(scen), variables, tuple(starts), prov)


def load_telemetry_csv(path: str, **kwargs: object) -> EpisodeData:
    """Read an observed-telemetry CSV written by the Phase 1 generator and validate it."""
    frame = pd.read_csv(path)
    return prepare_episodes(frame, provenance={"source": "csv", "path": str(path)}, **kwargs)  # type: ignore[arg-type]
