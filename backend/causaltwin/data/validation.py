"""Dataset validation and descriptive statistics.

``validate_telemetry`` checks structural integrity (schema, finiteness,
physical ranges, timestep continuity). The ``describe_*`` helpers produce the
descriptive statistics used by ``scripts/validate_simulator.py``.

The correlation matrix is descriptive only: it is not evidence of causation.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from causaltwin.data.schemas import SCENARIO_LABELS, TELEMETRY_COLUMNS, telemetry_schema
from causaltwin.simulator.variables import VARIABLE_INDEX, VARIABLE_NAMES


class DataValidationError(ValueError):
    """Raised when a telemetry frame violates the dataset contract."""


@dataclass
class ValidationReport:
    """Outcome of :func:`validate_telemetry`."""

    n_rows: int
    n_episodes: int
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when no error was found."""
        return not self.errors

    def raise_if_invalid(self) -> None:
        """Raise :class:`DataValidationError` listing every error."""
        if self.errors:
            raise DataValidationError("; ".join(self.errors))


def validate_telemetry(frame: pd.DataFrame, tolerance: float = 1e-9) -> ValidationReport:
    """Check schema, numeric validity, physical ranges and time continuity."""
    report = ValidationReport(n_rows=len(frame), n_episodes=frame["episode_id"].nunique() if "episode_id" in frame else 0)
    missing = [c for c in TELEMETRY_COLUMNS if c not in frame.columns]
    if missing:
        report.errors.append(f"missing columns: {missing}")
        return report
    for column in telemetry_schema():
        series = frame[column.name]
        if column.kind in ("integer", "float") and not pd.api.types.is_numeric_dtype(series):
            report.errors.append(f"column '{column.name}' is not numeric")
    numeric = frame[list(VARIABLE_NAMES)].to_numpy(dtype=float)
    if not np.isfinite(numeric).all():
        bad = [VARIABLE_NAMES[j] for j in np.where(~np.isfinite(numeric).all(axis=0))[0]]
        report.errors.append(f"non-finite values in: {bad}")
    for name in VARIABLE_NAMES:
        spec = VARIABLE_INDEX[name]
        values = frame[name].to_numpy(dtype=float)
        if values.min() < spec.valid_min - tolerance or values.max() > spec.valid_max + tolerance:
            report.errors.append(
                f"'{name}' outside [{spec.valid_min}, {spec.valid_max}]: "
                f"observed [{values.min():.4g}, {values.max():.4g}]"
            )
    if not set(frame["failure_event"].unique()) <= {0, 1}:
        report.errors.append("failure_event must be binary")
    unknown = set(frame["scenario"].unique()) - set(SCENARIO_LABELS)
    if unknown:
        report.errors.append(f"unknown scenario labels: {sorted(unknown)}")
    for episode, group in frame.groupby("episode_id", sort=False):
        steps = group["timestep"].to_numpy()
        if not np.array_equal(steps, np.arange(len(steps))):
            report.errors.append(f"episode '{episode}' has non-contiguous timesteps")
            break
        if group["scenario"].nunique() != 1:
            report.errors.append(f"episode '{episode}' mixes scenario labels")
            break
    return report


def scenario_risk_summary(frame: pd.DataFrame) -> pd.DataFrame:
    """Scenario-wise distribution of failure risk and failure-event frequency."""
    grouped = frame.groupby("scenario")
    summary = grouped["failure_risk"].describe(percentiles=[0.05, 0.25, 0.5, 0.75, 0.95])
    episodes = frame.groupby(["scenario", "episode_id"])
    summary["events_per_episode"] = episodes["failure_event"].sum().groupby("scenario").mean()
    summary["episodes_with_event"] = (episodes["failure_event"].sum() > 0).groupby("scenario").mean()
    summary["event_rate_per_step"] = grouped["failure_event"].mean()
    return summary.reindex([s for s in SCENARIO_LABELS if s in summary.index])


def variable_summary(frame: pd.DataFrame) -> pd.DataFrame:
    """Range and distribution of every variable, pooled over scenarios."""
    rows = []
    for name in VARIABLE_NAMES:
        values = frame[name].to_numpy(dtype=float)
        spec = VARIABLE_INDEX[name]
        rows.append(
            {
                "variable": name,
                "unit": spec.unit,
                "min": values.min(),
                "p05": np.quantile(values, 0.05),
                "mean": values.mean(),
                "p95": np.quantile(values, 0.95),
                "max": values.max(),
                "std": values.std(ddof=1),
                "valid_min": spec.valid_min,
                "valid_max": spec.valid_max,
            }
        )
    return pd.DataFrame(rows).set_index("variable")


def correlation_matrix(frame: pd.DataFrame, method: str = "spearman") -> pd.DataFrame:
    """Pooled correlation matrix (DESCRIPTIVE ONLY; correlation is not causation)."""
    columns = [c for c in VARIABLE_NAMES if frame[c].std() > 0]
    return frame[columns].corr(method=method)
