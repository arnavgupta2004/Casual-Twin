"""Benchmark harness: generate data -> discover (observed only) -> evaluate.

Each experiment *cell* is a small, picklable spec. Cells run in separate
processes (one process per cell, so peak memory is measured per cell). The
discovery call inside a cell receives only the telemetry table produced for
that cell; the reference graph is loaded afterwards, for scoring.
"""

from __future__ import annotations

import os
import resource
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field, replace
from multiprocessing import get_context
from typing import Any

import pandas as pd

from causaltwin.discovery.config import PCMCIPlusConfig, PreprocessingConfig, StaticBaselineConfig
from causaltwin.discovery.data_adapter import prepare_episodes
from causaltwin.discovery.result_schemas import StaticGraph, TimeSeriesGraph

THREAD_ENV = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS",
              "NUMBA_NUM_THREADS")


@dataclass(frozen=True)
class ExperimentCell:
    """One discovery run inside a benchmark."""

    experiment: str
    label: str
    scenarios: tuple[str, ...]
    episodes_per_scenario: int
    seed: int
    method: str = "pcmci-plus"
    pcmci: PCMCIPlusConfig = field(default_factory=PCMCIPlusConfig)
    preprocessing: PreprocessingConfig = field(default_factory=PreprocessingConfig)
    static: StaticBaselineConfig | None = None
    noise_factor: float = 1.0
    view: str = "observed"
    episode_indices: tuple[int, ...] | None = None
    n_steps: int = 720
    keep_details: bool = False

    def describe(self) -> dict[str, Any]:
        d = {
            "experiment": self.experiment,
            "label": self.label,
            "scenarios": "+".join(self.scenarios) if len(self.scenarios) < 5 else "POOLED",
            "episodes_per_scenario": self.episodes_per_scenario,
            "seed": self.seed,
            "method": self.method if self.method != "pcmci-plus" else f"pcmci-plus/{self.pcmci.test}",
            "pc_alpha": self.pcmci.pc_alpha if self.method == "pcmci-plus" else None,
            "fdr_method": self.pcmci.fdr_method if self.method == "pcmci-plus" else None,
            "noise_factor": self.noise_factor,
            "view": self.view,
            "window": None if self.preprocessing.window is None else f"{self.preprocessing.window[0]}-{self.preprocessing.window[1]}",
            "transform": self.preprocessing.transform,
        }
        if self.static is not None:
            d["static_alpha"] = self.static.alpha if self.static.method == "pc" else None
            d["temporal_tiers"] = self.static.temporal_tiers if self.static.method == "pc" else False
            d["transition_step"] = self.static.transition_step
        return d


def _peak_rss_mb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / 1e6 if sys.platform == "darwin" else peak / 1e3  # bytes on macOS, KiB on Linux


def run_cell(cell: ExperimentCell) -> dict[str, Any]:
    """Generate the cell's data, run discovery on it, then evaluate. Never raises."""
    from causaltwin.discovery.base import discover
    from causaltwin.evaluation.graph_metrics import (
        evaluate_time_series,
        evaluate_two_slice,
        flatten_time_series_metrics,
    )
    from causaltwin.evaluation.ground_truth import induced_reference
    from causaltwin.evaluation.sensitivity import generate_telemetry

    row: dict[str, Any] = cell.describe()
    t0 = time.perf_counter()
    try:
        frame = generate_telemetry(cell.scenarios, cell.episodes_per_scenario, cell.seed, cell.n_steps,
                                   cell.noise_factor, cell.view)  # type: ignore[arg-type]
        data = prepare_episodes(frame, expected_steps=cell.n_steps, provenance={
            "source": "causaltwin.evaluation.sensitivity.generate_telemetry",
            "view": cell.view, "noise_factor": cell.noise_factor, "seed": cell.seed,
            "episodes_per_scenario": cell.episodes_per_scenario, "scenarios": list(cell.scenarios)})
        del frame
        if cell.episode_indices is not None:
            data = data.subset(cell.episode_indices, provenance_note=f"{len(cell.episode_indices)} resampled episodes")
        result = discover(data, cell.method, pcmci=cell.pcmci, preprocessing=cell.preprocessing, static=cell.static)

        # --- discovery finished; only now is the reference graph loaded ---
        ref = induced_reference()
        row.update(n_episodes=result.n_episodes, total_samples=result.total_samples,
                   discovery_runtime_s=round(result.runtime_seconds, 3))
        out: dict[str, Any] = {"row": row, "graph": result.graph}
        if isinstance(result.graph, TimeSeriesGraph):
            ev = evaluate_time_series(result.graph, ref)
            row.update(flatten_time_series_metrics(ev))
            row.update({f"n_{k}": v for k, v in result.graph.counts().items()})
            if result.unpruned_graph is not None:
                ev_raw = evaluate_time_series(result.unpruned_graph, ref)
                row.update({f"unpruned_{k}": v for k, v in flatten_time_series_metrics(ev_raw).items()
                            if k in ("shd", "c_tp", "c_fp", "c_precision", "c_recall", "c_f1",
                                     "l1_tp", "l1_fp", "l1_precision", "l1_recall", "l1_f1")})
            if cell.keep_details:
                out["evaluation"] = ev
                out["unpruned_evaluation"] = None if result.unpruned_graph is None else evaluate_time_series(result.unpruned_graph, ref)
                out["result"] = result
        else:
            assert isinstance(result.graph, StaticGraph)
            ev2 = evaluate_two_slice(result.graph, ref)
            row["shd"] = ev2["shd"]
            for block in ("previous_slice", "current_slice", "cross_slice", "all"):
                for k, v in ev2[block].items():
                    row[f"{block}_{k}"] = v
            if cell.keep_details:
                out["evaluation"] = ev2
                out["result"] = result
        row["status"] = "ok"
    except Exception as exc:  # recorded, never hidden
        row["status"] = "failed"
        row["error"] = f"{type(exc).__name__}: {exc}"
        row["traceback"] = traceback.format_exc(limit=5)
        out = {"row": row, "graph": None}
    row["cell_wall_time_s"] = round(time.perf_counter() - t0, 3)
    row["peak_rss_mb"] = round(_peak_rss_mb(), 1)
    return out


def run_cells(cells: list[ExperimentCell], n_workers: int = 1, log: Any = print) -> list[dict[str, Any]]:
    """Run cells, in parallel processes when ``n_workers > 1``; results keep input order."""
    if n_workers <= 1:
        outs = []
        for i, c in enumerate(cells):
            outs.append(run_cell(c))
            log(f"[{i + 1}/{len(cells)}] {c.experiment}:{c.label} -> {outs[-1]['row']['status']}")
        return outs
    for var in THREAD_ENV:
        os.environ.setdefault(var, "1")
    ctx = get_context("spawn")
    results: list[dict[str, Any] | None] = [None] * len(cells)
    with ProcessPoolExecutor(max_workers=n_workers, mp_context=ctx, max_tasks_per_child=1) as pool:
        futures = {pool.submit(run_cell, c): i for i, c in enumerate(cells)}
        done = 0
        from concurrent.futures import as_completed

        for fut in as_completed(futures):
            i = futures[fut]
            results[i] = fut.result()
            done += 1
            r = results[i]["row"]  # type: ignore[index]
            log(f"[{done}/{len(cells)}] {cells[i].experiment}:{cells[i].label} -> {r['status']} "
                f"({r.get('cell_wall_time_s')} s, {r.get('peak_rss_mb')} MB)"
                + (f" {r.get('error')}" if r["status"] != "ok" else ""))
    return [r for r in results if r is not None]


def rows_frame(outcomes: list[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame([o["row"] for o in outcomes])


def cell_with(cell: ExperimentCell, **changes: Any) -> ExperimentCell:
    return replace(cell, **changes)


def cell_to_dict(cell: ExperimentCell) -> dict[str, Any]:
    d = asdict(cell)
    d["episode_indices"] = None if cell.episode_indices is None else len(cell.episode_indices)
    return d
