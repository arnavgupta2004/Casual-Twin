"""Write discovery results to JSON/CSV and record the execution environment."""

from __future__ import annotations

import json
import platform
import sys
from importlib import metadata
from pathlib import Path
from typing import Any

import pandas as pd

from causaltwin.discovery.result_schemas import (
    DiscoveryResult,
    EdgeType,
    StaticEdge,
    StaticGraph,
    TimeSeriesEdge,
    TimeSeriesGraph,
)

TRACKED_PACKAGES = ("numpy", "pandas", "scipy", "tigramite", "causal-learn", "scikit-learn", "dcor", "numba")


def package_versions() -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for name in TRACKED_PACKAGES:
        try:
            out[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            out[name] = None
    return out


def environment_info() -> dict[str, Any]:
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor_count": __import__("os").cpu_count(),
        "packages": package_versions(),
    }


def graph_to_dict(graph: TimeSeriesGraph | StaticGraph) -> dict[str, Any]:
    kind = "time_series" if isinstance(graph, TimeSeriesGraph) else "static"
    return {"kind": kind, **graph.to_dict()}


def graph_from_dict(payload: dict[str, Any]) -> TimeSeriesGraph | StaticGraph:
    if payload["kind"] == "time_series":
        edges = tuple(
            TimeSeriesEdge(e["source"], e["target"], int(e["lag"]), EdgeType(e["edge_type"]), e["mark"],
                           e.get("statistic"), e.get("p_value"), e.get("q_value"))
            for e in payload["edges"]
        )
        return TimeSeriesGraph(tuple(payload["var_names"]), int(payload["tau_min"]), int(payload["tau_max"]), edges)
    edges_s = tuple(StaticEdge(e["node_a"], e["node_b"], EdgeType(e["edge_type"]), e["mark"]) for e in payload["edges"])
    return StaticGraph(tuple(payload["node_names"]), edges_s)


def edges_frame(graph: TimeSeriesGraph | StaticGraph) -> pd.DataFrame:
    return pd.DataFrame([e.to_dict() for e in graph.edges])


def result_to_dict(result: DiscoveryResult) -> dict[str, Any]:
    return {
        "method": result.method,
        "runtime_seconds": result.runtime_seconds,
        "n_episodes": result.n_episodes,
        "total_samples": result.total_samples,
        "config": result.config,
        "metadata": result.metadata,
        "graph": graph_to_dict(result.graph),
        "unpruned_graph": None if result.unpruned_graph is None else graph_to_dict(result.unpruned_graph),
    }


def _json_default(obj: Any) -> Any:
    if hasattr(obj, "item"):
        return obj.item()
    if isinstance(obj, (set, tuple)):
        return list(obj)
    return str(obj)


def write_json(payload: Any, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=_json_default) + "\n", encoding="utf-8")
    return path


def save_result(result: DiscoveryResult, out_dir: Path) -> dict[str, Path]:
    """Write ``discovered_graph.json``, ``discovered_edges.csv`` and ``edge_test_statistics.csv``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "graph": write_json(result_to_dict(result), out_dir / "discovered_graph.json"),
        "edges": out_dir / "discovered_edges.csv",
    }
    edges_frame(result.graph).to_csv(paths["edges"], index=False)
    if result.link_tests:
        paths["tests"] = out_dir / "edge_test_statistics.csv"
        pd.DataFrame(result.link_tests).to_csv(paths["tests"], index=False)
    return paths
