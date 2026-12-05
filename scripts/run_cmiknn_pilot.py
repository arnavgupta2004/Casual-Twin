#!/usr/bin/env python
"""Optional CMIknn pilot: PCMCI+ with CMIknn versus ParCorr on the same small subset.

Data: 1 episode per scenario, steps [300, 540) -> 5 x 240 = 1,200 observed time
points (the cap). Both tests run on exactly this subset, each in its own process
with a wall-clock limit; a run that exceeds it is stopped and recorded as such.
This is a diagnostic, not a replacement for the primary ParCorr method.

    python scripts/run_cmiknn_pilot.py --time-limit 1500
"""

from __future__ import annotations

import argparse
import multiprocessing as mp
import os
import time
from pathlib import Path
from typing import Any

import pandas as pd
from causaltwin.discovery.config import PCMCIPlusConfig, PreprocessingConfig
from causaltwin.estimation.serialization import run_environment, write_csv, write_json
from causaltwin.evaluation.benchmark import THREAD_ENV, ExperimentCell, run_cell
from causaltwin.evaluation.sensitivity import ALL_SCENARIOS

REPO_ROOT = Path(__file__).resolve().parents[1]


def _worker(cell: ExperimentCell, queue: Any) -> None:
    out = run_cell(cell)
    edges = []
    if out.get("graph") is not None:
        edges = [{"source": e.source, "target": e.target, "lag": e.lag, "mark": e.mark} for e in out["graph"].edges]
    queue.put({"row": out["row"], "edges": edges})


def run_with_limit(cell: ExperimentCell, limit: float) -> dict[str, Any]:
    ctx = mp.get_context("spawn")
    queue = ctx.Queue()
    proc = ctx.Process(target=_worker, args=(cell, queue))
    t0 = time.perf_counter()
    proc.start()
    proc.join(limit)
    if proc.is_alive():
        proc.terminate()
        proc.join()
        return {"row": {**cell.describe(), "status": "timeout",
                        "error": f"exceeded the {limit:.0f} s limit", "cell_wall_time_s": round(time.perf_counter() - t0, 1)},
                "edges": []}
    return queue.get() if not queue.empty() else {"row": {**cell.describe(), "status": "failed",
                                                          "error": f"exit code {proc.exitcode}"}, "edges": []}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--window", type=int, nargs=2, default=[300, 540])
    p.add_argument("--pc-alpha", type=float, default=0.005, help="Phase 2 selected alpha")
    p.add_argument("--sig-samples", type=int, default=100)
    p.add_argument("--shuffle-neighbors", type=int, default=5)
    p.add_argument("--knn", type=float, default=0.1)
    p.add_argument("--null-fit", default="normal", help="'normal' or 'none' (empirical shuffle p-values)")
    p.add_argument("--time-limit", type=float, default=1500.0, help="seconds per run")
    p.add_argument("--out-dir", type=Path, default=REPO_ROOT / "data" / "generated" / "causal_evidence" / "cmiknn_pilot")
    a = p.parse_args()
    for var in THREAD_ENV:
        os.environ.setdefault(var, "1")
    pre = PreprocessingConfig(window=tuple(a.window))
    base = PCMCIPlusConfig(test="parcorr", pc_alpha=a.pc_alpha, seed=a.seed, cmiknn_sig_samples=a.sig_samples,
                           cmiknn_shuffle_neighbors=a.shuffle_neighbors, cmiknn_knn=a.knn,
                           cmiknn_null_fit=None if a.null_fit == "none" else a.null_fit)
    cells = [ExperimentCell("cmiknn_pilot", "parcorr", ALL_SCENARIOS, 1, a.seed, pcmci=base, preprocessing=pre),
             ExperimentCell("cmiknn_pilot", "cmiknn", ALL_SCENARIOS, 1, a.seed,
                            pcmci=PCMCIPlusConfig(**{**base.__dict__, "test": "cmiknn"}), preprocessing=pre)]
    rows, edges = [], []
    for c in cells:
        print(f"running {c.label} (limit {a.time_limit:.0f} s)", flush=True)
        r = run_with_limit(c, a.time_limit)
        rows.append({"test": c.label, **r["row"]})
        edges += [{"test": c.label, **e} for e in r["edges"]]
        print(f"  -> {r['row'].get('status')} in {r['row'].get('cell_wall_time_s')} s", flush=True)
    write_csv(pd.DataFrame(rows), a.out_dir / "cmiknn_vs_parcorr.csv")
    write_csv(pd.DataFrame(edges), a.out_dir / "cmiknn_vs_parcorr_edges.csv")
    write_json({"arguments": vars(a), "samples": 5 * (a.window[1] - a.window[0]),
                "cmiknn": {"knn": a.knn, "shuffle_neighbors": a.shuffle_neighbors, "sig_samples": a.sig_samples,
                           "significance": "shuffle_test", "transform": "ranks", "workers": 1,
                           "null_fit": a.null_fit, "sig_blocklength": 10},
                "environment": run_environment()}, a.out_dir / "cmiknn_pilot_metadata.json")


if __name__ == "__main__":
    main()
