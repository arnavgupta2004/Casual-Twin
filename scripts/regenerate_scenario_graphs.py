#!/usr/bin/env python
"""Re-create the five per-scenario PCMCI+ graphs of the Phase 2 benchmark.

The Phase 2 benchmark scored its five ``scenario`` cells but saved only their
metric rows, not their edge lists. Phase 3 needs the edge lists for per-scenario
edge voting. This script re-runs exactly those five cells (same configuration,
seed, alpha and episodes; discovery is deterministic) and checks that every
re-run reproduces the stored Phase 2 metrics before saving its graph. It does
not re-run the rest of the 90-cell benchmark.

    python scripts/regenerate_scenario_graphs.py
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import pandas as pd
from causaltwin.discovery.config import PCMCIPlusConfig
from causaltwin.discovery.serialization import graph_to_dict, write_json
from causaltwin.evaluation.benchmark import ExperimentCell, run_cells
from causaltwin.evaluation.sensitivity import ALL_SCENARIOS
from causaltwin.utils.logging import configure_logging

REPO_ROOT = Path(__file__).resolve().parents[1]
PHASE2 = REPO_ROOT / "docs" / "discovery_artifacts" / "benchmark_seed42_e50"
CHECK_COLUMNS = ("shd", "c_tp", "c_fp", "c_fn", "l1_tp", "l1_fp", "l1_fn", "c_oriented_correct", "c_unresolved")
logger = logging.getLogger("causaltwin.scripts.regenerate_scenario_graphs")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--phase2-dir", type=Path, default=PHASE2)
    p.add_argument("--out-dir", type=Path, default=PHASE2 / "scenario_graphs")
    p.add_argument("--workers", type=int, default=5)
    args = p.parse_args()
    configure_logging("INFO", json_output=False)

    meta = json.loads((args.phase2_dir / "run_metadata.json").read_text())
    alpha = float(meta["pc_alpha"]["selected_pc_alpha"])
    stored = pd.read_csv(args.phase2_dir / "scenario_comparison.csv").set_index("label")
    seed = int(meta["arguments"]["seed"])
    eps = int(meta["arguments"]["episodes_per_scenario"])
    cfg = PCMCIPlusConfig(test="parcorr", tau_min=0, tau_max=1, pc_alpha=alpha,
                          fdr_method=meta["arguments"]["fdr_method"], seed=seed)
    cells = [ExperimentCell("scenario", s, (s,), eps, seed, pcmci=cfg) for s in ALL_SCENARIOS]
    logger.info("re-running %d per-scenario cells (alpha=%s, seed=%d, %d episodes)", len(cells), alpha, seed, eps)
    outcomes = run_cells(cells, args.workers, log=logger.info)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    report = {}
    for cell, out in zip(cells, outcomes, strict=True):
        row = out["row"]
        if row.get("status") != "ok":
            raise SystemExit(f"{cell.label} failed: {row.get('error')}")
        mismatches = {c: (row[c], stored.loc[cell.label, c]) for c in CHECK_COLUMNS
                      if float(row[c]) != float(stored.loc[cell.label, c])}
        report[cell.label] = {"reproduces_phase2_metrics": not mismatches, "mismatches": mismatches,
                              "discovery_runtime_s": row.get("discovery_runtime_s")}
        doc = {"scenario": cell.label, "seed": seed, "episodes": eps, "pc_alpha": alpha,
               "fdr_method": cfg.fdr_method, "reproduces_phase2_metrics": not mismatches,
               "graph": graph_to_dict(out["graph"])}
        write_json(doc, args.out_dir / f"{cell.label}.json")
        logger.info("%s: reproduces Phase 2 metrics = %s", cell.label, not mismatches)
    write_json(report, args.out_dir / "reproduction_check.json")


if __name__ == "__main__":
    main()
