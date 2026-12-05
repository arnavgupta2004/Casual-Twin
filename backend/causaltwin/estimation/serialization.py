"""Writing Phase 3 outputs and recording provenance."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from causaltwin import __version__ as causaltwin_version
from causaltwin.discovery.serialization import environment_info
from causaltwin.simulator.parameters import DEFAULT_PARAMETERS

REQUIRED_OUTPUTS = (
    "interventional_response_matrix.csv",
    "interventional_response_summary.json",
    "action_effects.csv",
    "action_effects_per_episode.csv",
    "candidate_edge_audit.csv",
    "association_vs_intervention.csv",
    "scenario_heterogeneity.csv",
    "bootstrap_intervals.csv",
    "per_scenario_edge_votes.csv",
    "run_metadata.json",
)


def _default(o: Any) -> Any:
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, Path):
        return str(o)
    if hasattr(o, "__dataclass_fields__"):
        return asdict(o)
    raise TypeError(f"not JSON serializable: {type(o).__name__}")


def _clean(o: Any) -> Any:
    """Replace non-finite floats with None so the JSON is strict."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, float) and not np.isfinite(o):
        return None
    return o


def write_json(obj: Any, path: Path) -> Path:
    """Strict JSON (no NaN/inf), numpy-aware."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(_clean(json.loads(json.dumps(obj, default=_default))), indent=2, allow_nan=False)
    path.write_text(text + "\n", encoding="utf-8")
    return path


def write_csv(frame: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)
    return path


def model_specification_fingerprint() -> dict[str, str]:
    """Package version plus a hash of the default simulation parameters."""
    params = json.dumps(asdict(DEFAULT_PARAMETERS), sort_keys=True, default=str)
    return {"causaltwin_version": causaltwin_version,
            "simulation_parameters_sha256": hashlib.sha256(params.encode()).hexdigest()[:16]}


def run_environment() -> dict[str, Any]:
    env = environment_info()
    env["packages"]["matplotlib"] = _version("matplotlib")
    return env


def _version(name: str) -> str | None:
    from importlib import metadata

    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None
